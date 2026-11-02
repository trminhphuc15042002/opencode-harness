#!/usr/bin/env python3
"""Two-hourly backup for the Hermes side of opencode-harness.

    python E:/config_harmess/hermes/sync_backup.py run          # both jobs (what cron calls)
    python E:/config_harmess/hermes/sync_backup.py harness      # only the opencode-harness snapshot
    python E:/config_harmess/hermes/sync_backup.py state        # only the hermes-state backup
    python E:/config_harmess/hermes/sync_backup.py after-merge  # after you merged hermes/auto-sync on GitHub

1. harness  -> github.com/trminhphuc15042002/opencode-harness, branch `hermes/auto-sync`
   Snapshot of every UNCOMMITTED change under skills/ and hermes/ in E:/config_harmess
   (what Hermes created/improved + your own local edits), as ONE commit on top of the
   LATEST origin/main (local edits are 3-way merged onto it; on a real overlap the local
   version wins and the commit message lists the file). Force-pushed each run, so the PR
   never conflicts with main even when E:/config_harmess is behind.
   Never touches E:/config_harmess itself (works in a separate worktree) and never main.

2. state    -> github.com/trminhphuc15042002/hermes-state, branch `main`
   memories, SOUL.md, config.yaml and cron job definitions of the default profile plus every
   profile (config.yaml, SOUL.md, memories/, forge-permissions.json). Never .env, auth.json,
   databases, sessions or logs; config values whose key looks secret are redacted.
   Also: agentmemory KV store (OpenCode) and the Hindsight bank (Hermes memory) as hindsight/.

Silent when nothing changed (cron watchdog pattern); prints one line per push or error.
"""

from __future__ import annotations

import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent                 # E:/config_harmess
HERMES_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes"
WORK = HERMES_ROOT / "forge-harness"
AUTOSYNC_WT = WORK / "harness-autosync"
STATE_REPO = WORK / "hermes-state"
STATE_REMOTE = "https://github.com/trminhphuc15042002/hermes-state.git"
HINDSIGHT_CACHE = WORK / "hindsight-export"          # last export of the Hindsight bank (unzipped)
PG0_INSTANCES = Path.home() / ".pg0" / "instances"
AGENTMEMORY_DATA = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "agentmemory"
BRANCH = "hermes/auto-sync"
PATHS = ["skills", "hermes"]

SECRET_KEY = re.compile(r"(?i)^(\s*-?\s*[\w.-]*(api[_-]?key|token|secret|password|passwd|bearer|"
                        r"authorization|client[_-]?secret|private[_-]?key)[\w.-]*\s*:\s*)(.+)$")


TOKEN_PATTERNS = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
    r"glpat-[A-Za-z0-9_-]{15,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,})")


def scan_for_secrets(root: Path) -> list[str]:
    hits = []
    for f in root.rglob("*"):
        if ".git" in f.parts or not f.is_file():
            continue
        try:
            if TOKEN_PATTERNS.search(f.read_text(encoding="utf-8", errors="ignore")):
                hits.append(str(f.relative_to(root)))
        except OSError:
            pass
    return hits


def git(*args: str, cwd: Path | str | None = None, check: bool = True) -> str:
    cp = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True,
                        text=True, encoding="utf-8", errors="replace")
    if check and cp.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {cp.stderr.strip() or cp.stdout.strip()}")
    return cp.stdout


# --------------------------------------------------------------------------- 1. harness
def pending_paths() -> tuple[list[str], list[str]]:
    """(changed-or-new files, deleted files) under PATHS, relative to the harness, ignoring .gitignore'd."""
    out = git("status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *PATHS, cwd=HARNESS)
    changed, deleted = [], []
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if not e:
            continue
        code, path = e[:2], e[3:]
        if code[0] in "RC":            # rename/copy: next entry is the source path
            src = entries[i]
            i += 1
            deleted.append(src)
        (deleted if "D" in code else changed).append(path)
    return changed, deleted


def auto_adopt_merge() -> None:
    """Cron-side `after-merge`: when E:/config_harmess is on main and origin/main moved ahead
    (you merged hermes/auto-sync on GitHub), drop the now-identical local files and fast-forward.
    Safe by construction: only byte-identical files are touched and the merge is --ff-only;
    anything else (other branch checked out, diverged history, real local edits) is left alone."""
    if git("branch", "--show-current", cwd=HARNESS, check=False).strip() != "main":
        return
    git("fetch", "-q", "origin", cwd=HARNESS, check=False)
    behind = git("rev-list", "--count", "HEAD..origin/main", cwd=HARNESS, check=False).strip()
    ahead = git("rev-list", "--count", "origin/main..HEAD", cwd=HARNESS, check=False).strip()
    if behind in ("", "0") or ahead not in ("", "0"):
        return
    try:
        after_merge()
    except RuntimeError as exc:
        print(f"harness: auto after-merge skipped — {exc}")


def harness() -> None:
    auto_adopt_merge()
    changed, deleted = pending_paths()
    head = git("rev-parse", "HEAD", cwd=HARNESS).strip()
    git("fetch", "-q", "origin", cwd=HARNESS, check=False)
    remote_tip = git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{BRANCH}", cwd=HARNESS, check=False).strip()
    if not changed and not deleted:
        if remote_tip:  # nothing pending any more (merged / committed): drop the stale snapshot branch
            git("push", "-q", "origin", "--delete", BRANCH, cwd=HARNESS, check=False)
            print(f"harness: nothing pending — removed origin/{BRANCH}")
        return

    if not (AUTOSYNC_WT / ".git").exists():
        WORK.mkdir(parents=True, exist_ok=True)
        git("worktree", "prune", cwd=HARNESS, check=False)
        git("worktree", "add", "-q", "--detach", str(AUTOSYNC_WT), head, cwd=HARNESS)
    wt = AUTOSYNC_WT
    # Build the snapshot on the LATEST origin/main, not on the (possibly stale) local HEAD:
    # a PR based on an old commit conflicts as soon as main moved on the same file.
    base = git("rev-parse", "-q", "--verify", "origin/main", cwd=HARNESS, check=False).strip() or head
    git("checkout", "-q", "-B", BRANCH, base, cwd=wt)
    git("reset", "-q", "--hard", base, cwd=wt)
    git("clean", "-q", "-fd", cwd=wt)
    local_wins: list[str] = []
    for rel in changed:
        src, dst = HARNESS / rel, wt / rel
        if not src.is_file():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        merged, clean = _three_way(rel, head, base, src)
        if merged is None:
            shutil.copy2(src, dst)
        else:
            dst.write_bytes(merged)
        if not clean:
            local_wins.append(rel)
    for rel in deleted:
        if base != head and _blob(base, rel) != _blob(head, rel):
            local_wins.append(rel)
        (wt / rel).unlink(missing_ok=True)
    leaks = [rel for rel in changed if (wt / rel).is_file()
             and TOKEN_PATTERNS.search((wt / rel).read_text(encoding="utf-8", errors="ignore"))]
    if leaks:
        raise RuntimeError("refusing to push, secret-looking strings in: " + ", ".join(leaks[:10]))
    git("add", "-A", "--", *PATHS, cwd=wt)
    if not git("status", "--porcelain", cwd=wt).strip():
        if remote_tip:  # main already contains every local edit: no PR needed
            git("push", "-q", "origin", "--delete", BRANCH, cwd=HARNESS, check=False)
            print(f"harness: local edits already in origin/main — removed origin/{BRANCH}")
        return
    n = len(changed) + len(deleted)
    msg = f"auto-sync: {n} pending file(s) under skills/ hermes/ (base {base[:7]})"
    if local_wins:
        msg += ("\n\nLocal version kept over a conflicting origin/main edit (review these):\n"
                + "\n".join(f"- {r}" for r in local_wins))
    git("-c", "user.name=Hermes Agent", "-c", "user.email=hermes@localhost", "commit", "-q",
        "-m", msg, cwd=wt)
    new_tree = git("rev-parse", "HEAD^{tree}", cwd=wt).strip()
    if remote_tip and git("rev-parse", f"{remote_tip}^{{tree}}", cwd=HARNESS, check=False).strip() == new_tree:
        return  # identical snapshot already on GitHub
    git("push", "-q", "--force", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=wt)
    print(f"harness: pushed {n} pending file(s) to {BRANCH} — review: "
          f"https://github.com/trminhphuc15042002/opencode-harness/compare/main...{BRANCH}")


def _blob(rev: str, rel: str) -> bytes | None:
    cp = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=HARNESS, capture_output=True)
    return cp.stdout.replace(b"\r\n", b"\n") if cp.returncode == 0 else None


def _three_way(rel: str, head: str, base: str, local: Path) -> tuple[bytes | None, bool]:
    """Merge the local edit (HEAD -> working file) into origin/main's version of `rel`.
    Returns (content, clean); content None = just copy the local file. On a real overlap the
    local file wins (clean=False) so the PR never conflicts; the commit message lists it."""
    if base == head:
        return None, True
    ancestor, theirs = _blob(head, rel), _blob(base, rel)
    ours = local.read_bytes().replace(b"\r\n", b"\n")
    if theirs is None or theirs == ancestor or theirs == ours:
        return None, True                      # main did not touch it (or already has it)
    if ancestor is None:
        return None, False                     # new locally AND on main, differently
    tmp = WORK / "merge-tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    files = []
    for name, data in (("ours", ours), ("base", ancestor), ("theirs", theirs)):
        f = tmp / name
        f.write_bytes(data)
        files.append(str(f))
    cp = subprocess.run(["git", "merge-file", "-p", *files], capture_output=True)
    if cp.returncode == 0:
        return cp.stdout, True
    if cp.returncode < 0 or cp.returncode > 127:   # merge-file itself failed: fall back to local file
        return None, False
    # Overlap: keep main's non-overlapping hunks, take the local side only where both edited.
    # (--ours always exits 0, so the plain run above is what detects the conflict.)
    cp = subprocess.run(["git", "merge-file", "-p", "--ours", *files], capture_output=True)
    return (cp.stdout if cp.returncode == 0 else None), False


def _rebase_local_edits() -> bool:
    """stash -> ff-only origin/main -> stash pop (3-way). On any failure restore the exact
    pre-call state (HEAD + edits) and return False, so nothing is ever lost."""
    old_head = git("rev-parse", "HEAD", cwd=HARNESS).strip()
    if not git("status", "--porcelain", "--untracked-files=no", cwd=HARNESS).strip():
        return False
    git("stash", "push", "-q", cwd=HARNESS)
    try:
        git("merge", "--ff-only", "origin/main", cwd=HARNESS)
        git("stash", "pop", "-q", cwd=HARNESS)
        return True
    except RuntimeError:
        git("reset", "-q", "--hard", old_head, cwd=HARNESS, check=False)
        git("stash", "pop", "-q", cwd=HARNESS, check=False)
        return False


def after_merge() -> None:
    """After merging hermes/auto-sync on GitHub: drop local pending files that main now contains
    byte-for-byte, then fast-forward E:/config_harmess. Files that still differ stay as local edits."""
    git("fetch", "-q", "origin", cwd=HARNESS)
    changed, deleted = pending_paths()
    dropped = 0
    parked: list[tuple[Path, Path]] = []          # untracked files moved aside until the merge succeeds
    park_dir = WORK / f"after-merge-park-{int(time.time())}"
    for rel in changed:
        blob = subprocess.run(["git", "show", f"origin/main:{rel}"], cwd=HARNESS, capture_output=True)
        local = (HARNESS / rel)
        if blob.returncode == 0 and local.is_file() and \
                local.read_bytes().replace(b"\r\n", b"\n") == blob.stdout.replace(b"\r\n", b"\n"):
            tracked = git("ls-files", "--error-unmatch", rel, cwd=HARNESS, check=False).strip()
            if tracked:
                git("checkout", "-q", "HEAD", "--", rel, cwd=HARNESS)
            else:
                dst = park_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(local), str(dst))
                parked.append((local, dst))
            dropped += 1
    print(f"after-merge: {dropped} file(s) now identical to origin/main were reset; merging main ...")
    try:
        print(git("merge", "--ff-only", "origin/main", cwd=HARNESS).strip() or "fast-forwarded")
    except RuntimeError:
        # Local edits overlap files main changed: a stale HEAD would make the next auto-sync PR
        # conflict. Re-apply the edits on top of main with a 3-way stash pop; undo if it conflicts.
        # Parked untracked files (identical to main) stay parked so they don't block the ff.
        if not _rebase_local_edits():
            for local, dst in parked:          # still refused: put everything back exactly as it was
                if not local.exists():
                    local.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(dst), str(local))
            raise
        print("after-merge: local edits re-applied on top of origin/main (3-way)")
    finally:
        shutil.rmtree(park_dir, ignore_errors=True)
    print("Remaining local changes:\n" + (git("status", "--short", "--", *PATHS, cwd=HARNESS) or "  none"))


# --------------------------------------------------------------------------- 2. state
def redact(text: str) -> str:
    out = []
    for line in text.splitlines():
        m = SECRET_KEY.match(line)
        value = m.group(3).strip() if m else ""
        if m and value not in ("''", '""', "null", "~", "{}", "[]", "true", "false") \
                and not re.fullmatch(r"-?\d+(\.\d+)?", value):   # max_tokens: 4096 is not a secret
            line = f"{m.group(1)}'<redacted>'"
        out.append(line)
    return "\n".join(out) + "\n"


def cron_definitions(src: Path) -> str:
    data = json.loads(src.read_text(encoding="utf-8"))
    volatile = {"next_run_at", "last_run_at", "last_status", "last_error", "last_delivery_error",
                "last_delivery_unverified", "last_failure", "failure_streak", "fire_claim", "last_dispatch",
                "state", "paused_at", "origin"}
    jobs = [{k: v for k, v in j.items() if k not in volatile} for j in data.get("jobs", [])]
    for j in jobs:
        if isinstance(j.get("repeat"), dict):
            j["repeat"] = {"times": j["repeat"].get("times")}
    return json.dumps({"jobs": jobs}, indent=2, ensure_ascii=False) + "\n"


def collect_home(home: Path, dst: Path) -> None:
    for name in ("SOUL.md", "forge-permissions.json"):
        if (home / name).is_file():
            shutil.copy2(home / name, dst / name)
    if (home / "config.yaml").is_file():
        (dst / "config.yaml").write_text(redact((home / "config.yaml").read_text(encoding="utf-8")),
                                         encoding="utf-8", newline="\n")
    if (home / "memories").is_dir():
        shutil.copytree(home / "memories", dst / "memories",
                        ignore=shutil.ignore_patterns("*.lock", "*.db*", "__pycache__"))
    if (home / "cron" / "jobs.json").is_file():
        (dst / "cron").mkdir(parents=True, exist_ok=True)
        (dst / "cron" / "jobs.json").write_text(cron_definitions(home / "cron" / "jobs.json"), encoding="utf-8")
    if (home / "scripts").is_dir():   # cron job scripts (restore.py puts them back)
        shutil.copytree(home / "scripts", dst / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.log"))


def backup_agentmemory(repo: Path) -> None:
    """agentmemory keeps every project memory (shared by OpenCode + Hermes) in two file-based
    KV dirs. Snapshot them so a new machine inherits the project memory too. Never ~/.agentmemory/.env."""
    src = AGENTMEMORY_DATA
    if not src.is_dir():
        return
    dst = repo / "agentmemory"
    for name in ("state_store.db", "stream_store"):
        if (src / name).is_dir():
            shutil.copytree(src / name, dst / name, ignore=shutil.ignore_patterns("*.lock", "*.tmp"))
    if (src / "iii-config.yaml").is_file():
        shutil.copy2(src / "iii-config.yaml", dst / "iii-config.yaml")


def _pg0_mtime() -> float:
    """Newest mtime inside the embedded Hindsight PostgreSQL instance(s) (0 when none)."""
    newest = 0.0
    for inst in PG0_INSTANCES.glob("hindsight-embed-*"):
        for f in inst.rglob("*"):
            try:
                newest = max(newest, f.stat().st_mtime)
            except OSError:
                pass
    return newest


def backup_hindsight(repo: Path) -> None:
    """Hindsight bank (Hermes long-term memory) as an unzipped transfer archive under hindsight/.
    Re-exported only when the embedded database changed since the last export, so a quiet
    machine does not wake the daemon every 2h. Embeddings are not in the archive (re-made on import)."""
    stamp = HINDSIGHT_CACHE.with_suffix(".mtime")
    current = _pg0_mtime()
    if current:
        last = float(stamp.read_text()) if stamp.exists() else 0.0
        if current > last or not HINDSIGHT_CACHE.is_dir():
            cp = subprocess.run([sys.executable, str(HARNESS / "hermes" / "hindsight_setup.py"), "export",
                                 "--out", str(HINDSIGHT_CACHE)], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=900)
            if cp.returncode == 0:
                stamp.write_text(repr(_pg0_mtime()))
            else:
                print("state: hindsight export failed: " + (cp.stderr or cp.stdout).strip()[-300:])
    if HINDSIGHT_CACHE.is_dir():
        shutil.copytree(HINDSIGHT_CACHE, repo / "hindsight")
        # auto-retained turns can quote tool output; never let a token in a memory block the push
        for f in (repo / "hindsight").rglob("*.json"):
            text = f.read_text(encoding="utf-8", errors="replace")
            clean = TOKEN_PATTERNS.sub("[REDACTED]", text)
            if clean != text:
                f.write_text(clean, encoding="utf-8")


def state() -> None:
    repo = STATE_REPO
    if not (repo / ".git").exists():
        WORK.mkdir(parents=True, exist_ok=True)
        if repo.exists():
            shutil.rmtree(repo)
        git("clone", "-q", STATE_REMOTE, str(repo))
        git("checkout", "-q", "-B", "main", cwd=repo)
    git("config", "core.autocrlf", "false", cwd=repo)
    for child in repo.iterdir():
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    (repo / "default").mkdir()
    collect_home(HERMES_ROOT, repo / "default")
    for prof in sorted((HERMES_ROOT / "profiles").iterdir()) if (HERMES_ROOT / "profiles").is_dir() else []:
        if prof.is_dir() and not prof.name.startswith(".") and (prof / "config.yaml").exists():
            d = repo / "profiles" / prof.name
            d.mkdir(parents=True)
            collect_home(prof, d)
    backup_agentmemory(repo)
    backup_hindsight(repo)
    # third-party skill trees that are NOT in opencode-harness (superpowers comes from OpenCode's
    # node_modules, ~/.agents/skills from `npx skills add`) — a new machine needs them too
    for src, name in ((WORK / "superpowers-skills", "superpowers"), (Path.home() / ".agents" / "skills", "agents-skills")):
        if src.is_dir():
            shutil.copytree(src, repo / "external-skills" / name,
                            ignore=shutil.ignore_patterns("node_modules", "__pycache__", ".git", "*.pyc"))
    mcp_snapshot = HARNESS / "hermes" / "mcp-servers.json"
    if mcp_snapshot.is_file():
        shutil.copy2(mcp_snapshot, repo / "mcp-servers.json")
    (repo / "README.md").write_text(
        "# hermes-state\n\nAutomatic backup of Hermes Agent state (every 2h, `E:/config_harmess/hermes/sync_backup.py`).\n"
        "Restore on a new machine: `python E:/config_harmess/hermes/restore.py`.\n\n"
        "- `default/` and `profiles/<name>/`: config.yaml (secret-looking values redacted), SOUL.md, memories/, "
        "cron job definitions + scripts, forge-permissions.json\n"
        "- `agentmemory/`: OpenCode project memory (agentmemory KV store)\n"
        "- `hindsight/`: Hermes long-term memory — the Hindsight bank as an unzipped transfer archive "
        "(restore.py imports it; embeddings are regenerated)\n"
        "- `mcp-servers.json`: MCP server definitions used by the Forge profiles\n"
        "- Never contains .env, auth.json, Hermes databases, sessions or logs.\n"
        "- Skills + agents live in opencode-harness (`skills/`, `agents/`).\n",
        encoding="utf-8")
    git("add", "-A", cwd=repo)
    if not git("status", "--porcelain", cwd=repo).strip():
        return
    leaks = scan_for_secrets(repo)
    if leaks:
        git("reset", "-q", cwd=repo)
        raise RuntimeError("refusing to push, secret-looking strings in: " + ", ".join(leaks[:10]))
    n = len(git("status", "--porcelain", cwd=repo).splitlines())
    git("-c", "user.name=Hermes Agent", "-c", "user.email=hermes@localhost", "commit", "-q",
        "-m", f"state: {n} file(s) changed", cwd=repo)
    git("push", "-q", "-u", "origin", "main", cwd=repo)
    print(f"state: pushed {n} changed file(s) to hermes-state")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    jobs = {"run": [harness, state], "harness": [harness], "state": [state], "after-merge": [after_merge]}
    if cmd not in jobs:
        print(__doc__)
        return 2
    rc = 0
    for job in jobs[cmd]:
        try:
            job()
        except Exception as exc:  # report and keep the other job running
            print(f"{job.__name__}: FAILED — {exc}")
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
