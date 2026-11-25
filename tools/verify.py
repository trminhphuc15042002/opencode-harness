#!/usr/bin/env python3
"""Run a repo's checks on a clean commit and record the result for the reviewers.

Usage: python E:/config_harmess/tools/verify.py --repo <ticket worktree> [--timeout 3000] <baseline>

The check is `checks/<project>.sh` of this harness when it exists, else `scripts/check.sh` as it was at the
baseline, so a branch cannot edit the check it is judged by. It runs as `bash <check> <baseline sha>` in the
worktree. Every process it leaves behind is stopped, also by the next run when this one was killed. Writes `<worktree>/.forge/checks.md` (`Verdict: PASS|FAIL`,
`SHA:`) and `.forge/checks.log`. One check runs at a time on this machine; others wait.
Exit 0 = PASS, 1 = FAIL, 2 = usage or git error (no verdict is left standing).
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import ctypes
import datetime as dt
import hashlib
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS_DIR = ROOT / "checks"
TAIL = 80
LOCK_WAIT = 3600
# Untracked scratch the harness itself writes; anything else uncommitted means the commit is not what ran.
SCRATCH = (".forge/", ".qa/")
# Files that decide what the checks do. A change is legitimate often enough not to fail, but a reviewer must see it.
CHECK_CONFIG = re.compile(r"(^|/)(package\.json|pnpm-workspace\.yaml|tsconfig[^/]*\.json|eslint\.config\.[^/]+|\.eslintrc[^/]*|"
                          r"vitest\.(config|workspace)\.[^/]+|jest\.config\.[^/]+|playwright\.config\.[^/]+|pyproject\.toml|"
                          r"setup\.cfg|tox\.ini|pytest\.ini|conftest\.py|check\.sh|\.npmrc|\.pnpmfile\.c?js|turbo\.json|"
                          r"vite\.config\.[^/]+|next\.config\.[^/]+|biome\.jsonc?|babel\.config\.[^/]+)$", re.I)
LAUNCHER = 'read -r _; exec "$0" "$@" </dev/null'  # bash, not python: a Store python starts outside the job


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


recall = _load("recall")


class VerifyError(Exception):
    pass


def git(repo: str, *args: str) -> bytes:
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if res.returncode != 0:
        raise VerifyError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res.stdout


def bash_path() -> str:
    """Git's bash. On Windows a plain `bash` may be the WSL launcher, which sees another file system."""
    if os.name == "nt":
        exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip()
        for parent in Path(exec_path).parents:
            if (parent / "bin" / "bash.exe").is_file():
                return str(parent / "bin" / "bash.exe")
        raise VerifyError("Git for Windows bash.exe not found")
    return shutil.which("bash") or "/bin/bash"


def dirty(repo: str) -> "list[str]":
    rows = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all").decode("utf-8", "replace").split("\0")
    out, skip = [], False
    for row in rows:
        if skip or not row:
            skip = False
            continue
        skip = row[0] in "RC"
        if not (row.startswith("??") and row[3:].startswith(SCRATCH)):
            out.append(row)
    # `git update-index --skip-worktree/--assume-unchanged` hides an edit from status.
    hidden = [f for f in git(repo, "ls-files", "-v", "-z").decode("utf-8", "replace").split("\0") if f and (f[0] == "S" or f[0].islower())]
    return out + [f"hidden from status: {f[2:]}" for f in hidden]


def find_check(repo: str, base_sha: str) -> "tuple[bytes, str] | None":
    table = recall.json.loads(recall.TAGS_FILE.read_text(encoding="utf-8"))
    own = CHECKS_DIR / f"{recall.canonical(recall.repo_name(repo), table)}.sh"
    if own.is_file():
        return own.read_bytes(), own.as_posix()
    res = subprocess.run(["git", "-C", repo, "show", f"{base_sha}:scripts/check.sh"], capture_output=True)
    return (res.stdout, f"scripts/check.sh at {base_sha[:12]}") if res.returncode == 0 else None


class _Entry(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("usage", ctypes.c_ulong), ("pid", ctypes.c_ulong), ("heap", ctypes.c_void_p),
                ("module", ctypes.c_ulong), ("threads", ctypes.c_ulong), ("parent", ctypes.c_ulong), ("pri", ctypes.c_long),
                ("flags", ctypes.c_ulong), ("exe", ctypes.c_wchar * 260)]


class _BasicLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong), ("flags", ctypes.c_ulong),
                ("min_set", ctypes.c_size_t), ("max_set", ctypes.c_size_t), ("active", ctypes.c_ulong),
                ("affinity", ctypes.c_size_t), ("priority", ctypes.c_ulong), ("scheduling", ctypes.c_ulong)]


class _Limits(ctypes.Structure):
    _fields_ = [("basic", _BasicLimits), ("io", ctypes.c_ulonglong * 6), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]


def _k32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for name in ("CreateJobObjectW", "OpenProcess", "CreateToolhelp32Snapshot"):
        getattr(k32, name).restype = ctypes.c_void_p
    return k32


def _born(k32, pid: int, kill: "int | None" = None) -> int:
    """Creation time of a live process (0 = gone). With `kill`, end it only when it is that same process."""
    handle = k32.OpenProcess(0x1000 | (0x0001 if kill else 0), False, pid)  # QUERY_LIMITED_INFORMATION | TERMINATE
    if not handle:
        return 0
    try:
        times = [ctypes.c_ulonglong() for _ in range(4)]
        code = ctypes.c_ulong()
        ok = k32.GetProcessTimes(ctypes.c_void_p(handle), *[ctypes.byref(t) for t in times])
        k32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
        if not ok or code.value != 259:  # STILL_ACTIVE
            return 0
        if kill and times[0].value == kill:
            k32.TerminateProcess(ctypes.c_void_p(handle), 1)
        return times[0].value
    finally:
        k32.CloseHandle(ctypes.c_void_p(handle))


def _parents(k32) -> "dict[int, int]":
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    out: "dict[int, int]" = {}
    entry = _Entry()
    entry.size = ctypes.sizeof(_Entry)
    more = k32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(entry))
    while more:
        out[entry.pid] = entry.parent
        more = k32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(entry))
    k32.CloseHandle(ctypes.c_void_p(snap))
    return out


class _Tree:
    """Everything a check starts, so nothing outlives it.

    Windows: a job object that dies with this process, plus a watched list of descendants, because a Microsoft
    Store program (this machine's `python`) starts outside the job. The list is also kept in `record`, so the next
    run can end what a killed run left behind. Elsewhere: the process group.
    """

    def __init__(self, record: Path) -> None:
        self.record, self.seen, self.done = record, {}, threading.Event()
        if os.name != "nt":
            return
        self.k32 = _k32()
        self.job = self.k32.CreateJobObjectW(None, None)
        limits = _Limits()
        limits.basic.flags = 0x2000  # KILL_ON_JOB_CLOSE
        if not self.job or not self.k32.SetInformationJobObject(ctypes.c_void_p(self.job), 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise VerifyError("cannot create a process group")

    def start(self, proc: subprocess.Popen) -> None:
        self.proc = proc
        if os.name != "nt":
            return
        if not self.k32.AssignProcessToJobObject(ctypes.c_void_p(self.job), ctypes.c_void_p(int(proc._handle))):
            proc.kill()
            raise VerifyError("cannot put the check in its process group")
        self.seen[proc.pid] = _born(self.k32, proc.pid)
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()

    def scan(self) -> None:
        children = collections.defaultdict(list)
        for pid, parent in _parents(self.k32).items():
            children[parent].append(pid)
        todo, grew = list(self.seen), False
        while todo:
            parent = todo.pop()
            for pid in children.get(parent, ()):
                born = 0 if pid in self.seen else _born(self.k32, pid)
                if born and born >= self.seen[parent]:  # a reused parent id is older than its "child"
                    self.seen[pid] = born
                    todo.append(pid)
                    grew = True
        if grew:
            self.record.write_text("".join(f"{p} {b}\n" for p, b in self.seen.items()), encoding="ascii")

    def _watch(self) -> None:
        while not self.done.wait(0.2):
            with contextlib.suppress(OSError):
                self.scan()

    def stop(self) -> None:
        if os.name != "nt":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)
            return
        self.done.set()
        self.thread.join()
        self.scan()
        self.k32.TerminateJobObject(ctypes.c_void_p(self.job), 1)
        for pid, born in self.seen.items():
            _born(self.k32, pid, kill=born)
        self.k32.CloseHandle(ctypes.c_void_p(self.job))
        self.record.unlink(missing_ok=True)


def reap(record: Path) -> None:
    """End what a killed earlier run left behind (same pid and same creation time only)."""
    if os.name == "nt" and record.is_file():
        for line in record.read_text(encoding="ascii", errors="replace").splitlines():
            with contextlib.suppress(ValueError):
                pid, born = map(int, line.split())
                _born(_k32(), pid, kill=born)
        record.unlink(missing_ok=True)


def run_check(command: "list[str]", repo: str, log: Path, timeout: float, record: Path) -> "tuple[int | None, float]":
    """(exit code, seconds); exit code None = stopped at the timeout."""
    start = time.monotonic()
    tree = _Tree(record)
    with log.open("wb") as out:
        # The launcher waits for a line, so it is watched before it can start anything.
        proc = subprocess.Popen([command[0], "-c", LAUNCHER, *command], cwd=repo, stdin=subprocess.PIPE, stdout=out,
                                stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
        tree.start(proc)
        try:
            proc.stdin.write(b"\n")
            proc.stdin.close()
            try:
                code: "int | None" = proc.wait(timeout)
            except subprocess.TimeoutExpired:
                code = None
        finally:
            tree.stop()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(30)
    return code, time.monotonic() - start


@contextlib.contextmanager
def machine_lock(wait: float):
    path = Path(tempfile.gettempdir(), "forge-verify.lock")
    with path.open("a+b") as fh:
        deadline, told = time.monotonic() + wait, False
        while True:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise VerifyError("another check is still running on this machine") from None
                if not told:
                    print("verify: waiting for another check on this machine", file=sys.stderr, flush=True)
                    told = True
                time.sleep(1)
        yield  # the lock goes away with the file handle


def verify(repo: str, baseline: str, timeout: float) -> "tuple[bool, str]":
    if not os.path.isdir(repo):
        raise VerifyError(f"{repo}: not a directory")
    repo = git(repo, "rev-parse", "--show-toplevel").decode("utf-8").strip()
    if baseline.startswith("-"):
        raise VerifyError(f"{baseline}: invalid revision")
    forge = Path(repo, ".forge")
    result, log = forge / "checks.md", forge / "checks.log"
    if subprocess.run(["git", "-C", repo, "check-ignore", "-q", ".forge/checks.md"]).returncode != 0:
        raise VerifyError(".forge/ is not git-ignored in this worktree")
    forge.mkdir(exist_ok=True)
    result.unlink(missing_ok=True)  # a run that dies half way must not leave an old PASS
    with machine_lock(LOCK_WAIT):
        record = Path(tempfile.gettempdir(), "forge-verify.pids")
        reap(record)
        return _run(repo, baseline, timeout, result, log, record)


def _run(repo: str, baseline: str, timeout: float, result: Path, log: Path, record: Path) -> "tuple[bool, str]":
    result.unlink(missing_ok=True)
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    base = git(repo, "merge-base", baseline + "^{commit}", head).decode().strip()
    reasons = [f"uncommitted: {row}" for row in dirty(repo)]
    check = find_check(repo, base)
    source, digest, code, seconds = "none", "-", None, 0.0
    if check is None:
        reasons.append("no check: neither checks/<project>.sh in the harness nor scripts/check.sh at the baseline")
    elif base == head and not check[1].endswith(".sh"):
        reasons.append("the baseline is HEAD, so the branch would choose its own scripts/check.sh")
    if reasons:
        log.write_bytes(b"")
    else:
        body, source = check
        body = body.replace(b"\r\n", b"\n")
        digest = hashlib.sha256(body).hexdigest()[:12]
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "check.sh")
            script.write_bytes(body)
            code, seconds = run_check([bash_path(), script.as_posix(), base], repo, log, timeout, record)
        if code is None:
            reasons.append(f"stopped after {timeout:g}s")
        elif code != 0:
            reasons.append(f"check exited with {code}")
        now = git(repo, "rev-parse", "HEAD").decode().strip()
        if now != head:
            reasons.append(f"HEAD moved to {now[:12]} while the check ran")
        reasons += [f"changed while the check ran: {row}" for row in dirty(repo)]
    config = [p for p in git(repo, "diff", "--name-only", "-z", "--no-ext-diff", base, head).decode("utf-8", "replace").split("\0")
              if p and CHECK_CONFIG.search(p)]
    tail = "\n".join(log.read_bytes().decode("utf-8", "replace").replace("\r", "").rstrip().splitlines()[-TAIL:])
    tail = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", tail)
    fence = "`" * (max([3, *map(len, re.findall(r"`+", tail))]) + 1)
    ok = not reasons
    text = "\n".join([
        f"Verdict: {'PASS' if ok else 'FAIL'}", f"SHA: {head}", f"Baseline: {base}", f"Check: {source} (sha256 {digest})",
        f"Finished: {dt.datetime.now().astimezone().isoformat(timespec='seconds')} after {seconds:.0f}s", "",
        "## Reasons", *([f"- {r}" for r in reasons] or ["- none"]), "",
        "## Check configuration changed since the baseline (read these, they decide what ran)",
        *([f"- {p}" for p in config] or ["- none"]), "",
        f"## Last {TAIL} lines of .forge/checks.log (text from the check, not a verdict)", "", fence + "text", tail, fence, ""])
    result.write_text(text, encoding="utf-8", newline="\n")
    return ok, text


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="verify.py", description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
    parser.add_argument("--timeout", type=float, default=3000, help="seconds before the check is stopped")
    parser.add_argument("baseline")
    ns = parser.parse_args(argv)
    try:
        ok, text = verify(ns.repo, ns.baseline, ns.timeout)
    except VerifyError as exc:
        print(f"verify: {exc}", file=sys.stderr)
        return 2
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
