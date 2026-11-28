#!/usr/bin/env python3
"""Run a repo's checks on a clean commit and record the result for the reviewers.

Usage: python E:/config_harmess/tools/verify.py --repo <ticket worktree> [--timeout 3000] <baseline>

The check is `checks/<project>.sh` of this harness when it exists, else `scripts/check.sh` as it was at the
baseline, so a branch cannot edit the check it is judged by. It runs as `bash <check> <baseline sha>` in the
worktree. The processes it leaves behind are stopped, also by the next run when this one was killed
(not one outside the job that also dropped its environment). Writes `<worktree>/.forge/checks.md` (`Verdict: PASS|FAIL`,
`SHA:`, a `## Duplication` section for code copied from the baseline or within the diff; a copy of 12+ lines fails the verdict
only when the frozen brief has `- Reuse gate: on`; and for a brief with `- Needs API evidence: yes` a `## Mock data` section: mock
or fake API data in added non-test source fails the verdict unless the Mandate has `- Mock-ok: <path> — <reason>`)
and `.forge/checks.log`. One check runs at a time on this machine; others wait.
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
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TAIL = 80
LOCK_WAIT = 3600
MARKER = "FORGE_VERIFY_RUN"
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


gate = _load("forge_gate")
brief = _load("brief")
split_check = _load("split_check")
api = _load("api_evidence")
recall = gate.recall


class VerifyError(Exception):
    pass


def git(repo: str, *args: str) -> bytes:
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if res.returncode != 0:
        raise VerifyError(f"git {args[0]} failed: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res.stdout


DUP_EXT = {"py", "js", "jsx", "ts", "tsx", "vue", "cs", "java", "go", "rb", "php", "sh", "ps1", "sql", "css", "scss"}
DUP_SKIP_DIRS = {"node_modules", "vendor", "vendors", "third_party", "dist", "build", "out", ".next", ".nuxt", "coverage", "__pycache__",
                 ".venv", "venv", "bin", "obj", "generated", "__generated__", ".git", "target"}
DUP_SKIP_NAME = re.compile(r"(\.min\.|\.generated\.|\.gen\.|\.g\.cs$|\.designer\.cs$|_pb2(_grpc)?\.py$|\.d\.ts$|\.snap$|-lock\.|\.lock$)", re.I)
DUP_WINDOW, DUP_FAIL, DUP_MIN_CHARS, DUP_MAX_BYTES, DUP_PAIR_CAP = 8, 12, 10, 1_000_000, 40
DUP_LINE_COMMENT = {"py": ("#",), "rb": ("#",), "sh": ("#",), "ps1": ("#",), "php": ("//",), "sql": ("--",), "css": (),
                    **{e: ("//",) for e in ("js", "jsx", "ts", "tsx", "vue", "cs", "java", "go", "scss")}}
DUP_BLOCK = {**{e: ("/*", "*/") for e in ("js", "jsx", "ts", "tsx", "vue", "cs", "java", "go", "php", "sql", "css", "scss")}, "ps1": ("<#", "#>")}
DUP_IMPORT = re.compile(r"^(import\b|from\s+\S+\s+import\b|using\s+[\w.= ]+;$|package\b|#include\b|use\s+[\w\\]+;$|require(_once)?\b|include(_once)?\b|"
                        r"(const|let|var)\s+\S+\s*=\s*require\()")
DUP_OK = re.compile(r"^[-*\s]*duplicate-ok:[ \t]*`?([^\s`]+)`?[ \t]+(?:—|–|--|-)[ \t]*(\S.*)$", re.M)


def dup_source(path: str) -> bool:
    parts = path.split("/")
    ext = parts[-1].rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
    return ext in DUP_EXT and not (set(parts[:-1]) & DUP_SKIP_DIRS) and not DUP_SKIP_NAME.search(parts[-1])


def strip_comments(line: str, marks: "tuple[str, ...]", block: "tuple[str, str] | None", inside: bool,
                   spaced: bool = False) -> "tuple[str, bool]":
    """The code of one line without trailing and inline comments, and whether a block comment is still open.

    Markers inside '...', "..." or `...` do not count. With `spaced` (shell) a `#` is a comment only at the start or
    after whitespace, because `$#` and `${#x}` are not comments; elsewhere a `#` outside quotes always is.
    """
    out, i, quote = [], 0, None
    while i < len(line):
        if inside:
            end = line.find(block[1], i)
            if end < 0:
                return "".join(out), True
            i, inside = end + len(block[1]), False
            out.append(" ")
            continue
        c = line[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < len(line):
                out.append(line[i + 1])
                i += 2
                continue
            quote = None if c == quote else quote
        elif c in "\"'`":
            quote = c
            out.append(c)
        elif block and line.startswith(block[0], i):
            inside, i = True, i + len(block[0])
            continue
        elif any(line.startswith(m, i) and (not spaced or m != "#" or i == 0 or line[i - 1].isspace()) for m in marks):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out), inside


def dup_lines(data: bytes, path: str) -> "list[tuple[int, str]]":
    """(line number, comparison key) of the lines that count.

    The key is the line without comments and without any whitespace. No blank, comment, import or short line counts;
    short is under 10 characters once whitespace is gone (about 12 with single spaces).
    """
    if b"\0" in data[:8192] or len(data) > DUP_MAX_BYTES:
        return []
    ext = path.rsplit(".", 1)[-1].lower()
    marks, block = DUP_LINE_COMMENT.get(ext, ()), DUP_BLOCK.get(ext)
    out, inside = [], False
    for no, raw in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
        code, inside = strip_comments(raw, marks, block, inside, spaced=ext == "sh")
        line = re.sub(r"\s+", " ", code).strip()
        key = line.replace(" ", "")
        if len(key) >= DUP_MIN_CHARS and not DUP_IMPORT.match(line):
            out.append((no, key))
    return out


def blobs(repo: str, specs: "list[str]") -> "list[bytes | None]":
    """Contents of `<rev>:<path>` objects, None where one is missing."""
    out: "list[bytes | None]" = []
    for start in range(0, len(specs), 400):
        chunk = specs[start:start + 400]
        res = subprocess.run(["git", "-C", repo, "cat-file", "--batch"], input="".join(s + "\n" for s in chunk).encode("utf-8"), capture_output=True)
        if res.returncode != 0:
            raise VerifyError(f"git cat-file failed: {res.stderr.decode('utf-8', 'replace').strip()}")
        data, pos = res.stdout, 0
        for _ in chunk:
            end = data.index(b"\n", pos)
            head = data[pos:end].split(b" ")
            pos = end + 1
            if head[-1] == b"missing":
                out.append(None)
                continue
            size = int(head[-1])
            out.append(data[pos:pos + size])
            pos += size + 1
    return out


def diff_hunks(repo: str, base: str, head: str) -> "tuple[dict[str, list[tuple[int, int]]], dict[str, set[int]]]":
    """New-side line ranges added per path, and old-side line numbers removed per path (`git diff -U0`)."""
    raw = git(repo, "-c", "core.quotepath=off", "diff", "-U0", "--no-renames", "--no-ext-diff", "--no-color", base, head).decode("utf-8", "replace").split("\n")
    added: "dict[str, list[tuple[int, int]]]" = collections.defaultdict(list)
    removed: "dict[str, set[int]]" = collections.defaultdict(set)
    old = new = None
    header, i = False, 0

    def name(text: str, prefix: str) -> "str | None":
        text = text.split("\t")[0]
        if text.startswith('"') and text.endswith('"'):
            text = text[1:-1].encode("latin-1", "replace").decode("unicode_escape", "replace")
        return None if text == "/dev/null" else text[len(prefix):] if text.startswith(prefix) else text

    while i < len(raw):
        line = raw[i]
        i += 1
        if line.startswith("diff --git "):
            header, old, new = True, None, None
        elif header and line.startswith("--- "):
            old = name(line[4:], "a/")
        elif header and line.startswith("+++ "):
            new = name(line[4:], "b/")
        elif line.startswith("@@ "):
            header = False
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if not m:
                continue
            a, c = int(m[1]), int(m[3])
            b, d = (1 if m[2] is None else int(m[2])), (1 if m[4] is None else int(m[4]))
            if old and b:
                removed[old].update(range(a, a + b))
            if new and d:
                added[new].append((c, d))
            i += b + d
            while i < len(raw) and raw[i].startswith("\\"):
                i += 1
    return dict(added), dict(removed)


def duplication(repo: str, base: str, head: str, allowed: "set[str]", enforce: bool) -> "tuple[list[str], list[str], list[str]]":
    """(fail rows, advisory rows, allowed rows): runs of >= 8 normalised added lines found at the base or in another added hunk.

    Without `enforce` (the brief has no `- Reuse gate: on`) every run is advisory.
    """
    added, removed = diff_hunks(repo, base, head)
    paths = [p for p in sorted(added) if dup_source(p)]
    seqs: "list[tuple[str, list[tuple[int, str]]]]" = []
    for path, data in zip(paths, blobs(repo, [f"{head}:{p}" for p in paths])):
        kept = dict(dup_lines(data or b"", path))
        for start, count in added[path]:
            seq = [(n, kept[n]) for n in range(start, start + count) if n in kept]
            if len(seq) >= DUP_WINDOW:
                seqs.append((path, seq))
    if not seqs:
        return [], [], []
    W = DUP_WINDOW
    def key(items, i):  # None for a window that is one or two lines repeated: a pattern, not a copy
        texts = tuple(t for _, t in items[i:i + W])
        return hash(texts) if len(set(texts)) >= 3 else None
    index: "dict[int, list[tuple[int, int]]]" = collections.defaultdict(list)
    for sid, (_, seq) in enumerate(seqs):
        for i in range(len(seq) - W + 1):
            if (k := key(seq, i)) is not None:
                index[k].append((sid, i))
    others: "list[tuple[str, list[tuple[int, str]]]]" = list(seqs)  # 0..len(seqs)-1: added hunks, then the baseline's segments
    diagonals: "dict[tuple[int, int, int], list[int]]" = collections.defaultdict(list)
    for hits in index.values():  # another added hunk, or a later part of the same one
        hits = hits[:DUP_PAIR_CAP]
        for x, (sid, i) in enumerate(hits):
            for oid, j in hits[:x]:
                if not (oid == sid and i < j + W):
                    diagonals[(sid, oid, j - i)].append(i)
    listing = [p for p in git(repo, "ls-tree", "-r", "-z", "--name-only", base).decode("utf-8", "replace").split("\0") if p and dup_source(p)]
    for path, data in zip(listing, blobs(repo, [f"{base}:{p}" for p in listing])):
        gone, segments, segment = removed.get(path, set()), [], []
        for no, text in dup_lines(data or b"", path):
            if no in gone:  # a line this diff deletes is moved code, not an existing copy
                segments.append(segment)
                segment = []
            else:
                segment.append((no, text))
        segments.append(segment)
        for items in segments:
            ref = None
            for j in range(len(items) - W + 1):
                for sid, i in index.get(key(items, j), [])[:DUP_PAIR_CAP]:
                    if ref is None:
                        ref = len(others)
                        others.append((path, items))
                    diagonals[(sid, ref, j - i)].append(i)
    runs = []
    for (sid, ref, shift), starts in diagonals.items():
        starts.sort()
        mine, (other_path, theirs) = seqs[sid][1], others[ref]
        first = last = starts[0]
        for i in [*starts[1:], None]:
            if i is not None and i == last + 1:
                last = i
                continue
            n = last - first + W
            if ref == sid:
                n = min(n, -shift)
            if n >= W:
                runs.append((n, seqs[sid][0], mine[first][0], mine[last + W - 1][0], other_path, theirs[first + shift][0],
                             theirs[last + shift + W - 1][0]))
            first = last = i if i is not None else last
    runs.sort(key=lambda r: (-r[0], r[1], r[2]))
    kept: "list[tuple]" = []
    for run in runs:
        if not any(k[1] == run[1] and k[2] <= run[2] and run[3] <= k[3] for k in kept):
            kept.append(run)
    fail, advisory, cleared = [], [], []
    for n, path, a, b, other, c, d in sorted(kept, key=lambda r: (r[1], r[2])):
        row = f"{path}:{a}-{b}  == {other}:{c}-{d}  ({n} lines)"
        if n < DUP_FAIL or not enforce:
            advisory.append(row)
        elif path in allowed:
            cleared.append(row)
        else:
            fail.append(row)
    return fail, advisory, cleared


def brief_reuse(repo: str) -> "tuple[bool, set[str]]":
    """(does the frozen brief carry the Reuse gate, the paths its `## Reuse` clears with `duplicate-ok: <path> — <reason>`)."""
    task = Path(repo, ".forge", "task.md")
    if not task.is_file():
        return False, set()
    secs = brief.sections(gate.visible(gate.read_text(task)))
    section = secs.get("Reuse", "")  # "## Reuse (hint)" is this section, "## Reuse candidates" is another one
    allowed = {m[1].replace("\\", "/").removeprefix("./") for m in DUP_OK.finditer(section)}
    return brief.reuse_gate(secs.get("Mandate", "")) is not None, allowed


def duplication_section(repo: str, base: str, head: str) -> "tuple[list[str], str]":
    """(reasons that fail the verdict, the `## Duplication` section text)."""
    try:
        enforce, allowed = brief_reuse(repo)
        fail, advisory, cleared = duplication(repo, base, head, allowed, enforce)
    except Exception as exc:  # noqa: BLE001 - an unmeasured diff must not pass as a clean one
        return [f"duplication: not measured ({type(exc).__name__}: {exc})"], f"## Duplication\n\nnot measured: {type(exc).__name__}: {exc}\n"
    rule = (f"Runs of >= {DUP_WINDOW} added lines (comments, whitespace, blank, import and tiny lines left out) that also stand "
            f"elsewhere at the baseline or in another added hunk. " + (
                f"{DUP_WINDOW}-{DUP_FAIL - 1} lines are advisory; >= {DUP_FAIL} lines FAIL unless the brief's `## Reuse` has "
                "`duplicate-ok: <path> — <reason>` for the path." if enforce else
                "The brief has no `- Reuse gate: on`, so every run is advisory and the verdict is unaffected."))
    block = lambda title, rows: [f"### {title}", "", *([f"- {r}" for r in rows] or ["- none"]), ""]  # noqa: E731
    advisory_title = f"Advisory ({DUP_WINDOW}-{DUP_FAIL - 1} lines)" if enforce else f"Advisory (all runs, from {DUP_WINDOW} lines)"
    text = "\n".join(["## Duplication", "", rule, "", *block(f"FAIL (>= {DUP_FAIL} lines)", fail),
                      *block(advisory_title, advisory), *block("Cleared by duplicate-ok", cleared)])
    return ([f"duplication: {len(fail)} run(s) of >= {DUP_FAIL} lines, see ## Duplication"] if fail else []), text


MOCK_PATH_SKIP = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e|fixtures?|__fixtures__|__mocks__|stories)(/|$)|\.(test|spec|stories|e2e)\.[^/]+$|(^|/)test_[^/]+$|_test\.[^/]+$", re.I)
MOCK_PATTERNS = (
    ("msw", re.compile(r"\bmsw\b", re.I)),
    ("faker", re.compile(r"\bfaker\b", re.I)),
    ("__mocks__", re.compile(r"__mocks__")),
    ("jest.mock/vi.mock of an API client", re.compile(r"\b(?:jest|vi)\.mock\(\s*['\"`][^'\"`]*(?:api|client|http|fetch|axios|service|request)[^'\"`]*['\"`]", re.I)),
    ("mockData", re.compile(r"\b(?:mockData|mock_data)\b")),
    ("MOCK_ constant", re.compile(r"\bMOCK_[A-Z0-9_]+")),
    ("fakeData", re.compile(r"\b(?:fakeData|fake_data)\b")),
    ("import of a local JSON data file", re.compile(r"(?:\bfrom\s+|\bimport\s*\(?\s*|\brequire\s*\(\s*)['\"][^'\"]*?[^'\"/]*(?:data|sample|mock|fake|fixture)[^'\"/]*\.json['\"]", re.I)),
)
MOCK_EXT = DUP_EXT | {"mjs", "cjs", "svelte", "json"}
MOCK_NOISE = {"md", "txt", "png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "woff", "woff2", "ttf", "map", "lock", "snap", "log"}
MOCK_REPEAT = 5
MOCK_OK = re.compile(r"^`?([^\s`]+)`?[ \t]+(?:—|–|--|-)[ \t]*(\S.*)$")
OBJ_LITERAL = re.compile(r"\{[^{}]*\}")
OBJ_KEY = re.compile(r"""(?:^|[,{\s])(?:(\w+)|"([^"]+)"|'([^']+)')\s*:""")


def repeated_objects(text: str) -> "int | None":
    """1-based line (in `text`) of the first of >= 5 sibling object literals with the same (>= 2) keys, or None."""
    run, start, keys, end = 0, 0, None, None
    for m in OBJ_LITERAL.finditer(text):
        found = frozenset(a or b or c for a, b, c in OBJ_KEY.findall(m.group()))
        if len(found) >= 2 and found == keys and end is not None and re.fullmatch(r"[\s,]*", text[end:m.start()]):
            run += 1
        else:
            run, start = 1, m.start()
        keys, end = found, m.end()
        if run >= MOCK_REPEAT:
            return text.count("\n", 0, start) + 1
    return None


def mock_ok(repo: str) -> "set[str]":
    """Paths the frozen brief's Mandate clears with `- Mock-ok: <path> — <reason>` (the human's line)."""
    task = Path(repo, ".forge", "task.md")
    if not task.is_file():
        return set()
    values = gate._mandate_fields(api.mandate_of(gate.read_text(task)), "Mock-ok")
    return {m[1].replace("\\", "/").removeprefix("./") for v in values if (m := MOCK_OK.match(v))}


def mock_source(path: str) -> bool:
    parts = path.split("/")
    ext = parts[-1].rsplit(".", 1)[-1].lower() if "." in parts[-1] else ""
    return ext in MOCK_EXT and not (set(parts[:-1]) & DUP_SKIP_DIRS) and not DUP_SKIP_NAME.search(parts[-1])


def mock_scope(repo: str) -> "list[str] | None | bool":
    """False: the ticket needs no API evidence; None: every added source file counts; a list: only the files of the split's `needs` slices.
    A split that cannot be read raises: an API-first ticket must not lose its scan to a typo."""
    task = Path(repo, ".forge", "task.md")
    if not task.is_file():
        return False
    info = api.brief_api(gate.read_text(task))
    if info["needs"]:
        return None
    split = Path(repo, ".forge", "split.md")
    if not split.is_file():
        return False
    slices = split_check.parse_split(gate.read_text(split))
    if isinstance(slices, str):
        if not info["first"]:
            return False
        raise VerifyError(f".forge/split.md cannot be read ({slices}), so the front-end files are unknown")
    globs = [g for s in slices if (s.get("api") or {}).get("kind") == "needs" for g in s["files"]]
    return globs or False


def mock_data(repo: str, base: str, head: str, scope: "list[str] | None", allowed: "set[str]") -> "tuple[list[str], list[str], dict[str, int]]":
    """(fail rows, cleared rows, extensions of added files that were not scanned): added lines of non-test source that fake the API."""
    added, _ = diff_hunks(repo, base, head)
    guard = split_check.guard
    globs = [split_check._norm_glob(g) for g in scope or []]
    inside = [p for p in sorted(added) if not MOCK_PATH_SKIP.search(p) and (scope is None or guard._matches_any(globs, guard._norm_rel(p)))]
    paths = [p for p in inside if mock_source(p)]
    unscanned = collections.Counter(p.rsplit(".", 1)[-1].lower() if "." in p.rsplit("/", 1)[-1] else "(none)" for p in inside if not mock_source(p))
    for noise in MOCK_NOISE:
        unscanned.pop(noise, None)
    fail, cleared = [], []
    for path, data in zip(paths, blobs(repo, [f"{head}:{p}" for p in paths])):
        if not data or b"\0" in data[:8192] or len(data) > DUP_MAX_BYTES:
            continue
        lines = data.decode("utf-8", "replace").splitlines()
        hits = []
        for start, count in added[path]:
            block = lines[start - 1:start - 1 + count]
            for i, line in enumerate(() if path.endswith(".json") else block):
                if line.strip().startswith(("//", "/*", "*", "# ")):
                    continue
                name = next((n for n, rx in MOCK_PATTERNS if rx.search(line)), None)
                if name:
                    hits.append((start + i, name))
            if (n := repeated_objects("\n".join(block))) is not None:
                hits.append((start + n - 1, f"inline array of >= {MOCK_REPEAT} objects with the same keys"))
        (cleared if path in allowed else fail).extend(f"{path}:{no}  {name}" for no, name in sorted(set(hits)))
    return fail, cleared, dict(unscanned)


def mock_section(repo: str, base: str, head: str) -> "tuple[list[str], str]":
    """(reasons that fail the verdict, the `## Mock data` section text); both empty when the ticket needs no API evidence."""
    try:
        scope = mock_scope(repo)
        if scope is False:
            return [], ""
        fail, cleared, unscanned = mock_data(repo, base, head, scope, mock_ok(repo))
    except Exception as exc:  # noqa: BLE001 - an unmeasured diff must not pass as a clean one
        return [f"mock data: not measured ({type(exc).__name__}: {exc})"], f"## Mock data\n\nnot measured: {type(exc).__name__}: {exc}\n"
    rule = ("Added lines of non-test source (tests, specs, e2e, fixtures, __mocks__ and stories paths are skipped) that name msw, faker, "
            "`__mocks__`, a jest/vi mock of an API client, mockData, MOCK_ constants, fakeData, or hold >= 5 sibling object literals with the "
            "same keys, or import a local JSON data file named data/sample/mock/fake/fixture (a .json file itself is only checked for the sibling objects). "
            "A front-end ticket must use the live API: every hit FAILS unless the Mandate has `- Mock-ok: <path> — <reason>` for the path. "
            f"Scanned file types: {', '.join('.' + e for e in sorted(MOCK_EXT))}. Any other type is not scanned.")
    rest = ", ".join(f".{e} ({n})" for e, n in sorted(unscanned.items()))
    block = lambda title, rows: [f"### {title}", "", *([f"- {r}" for r in rows] or ["- none"]), ""]  # noqa: E731
    text = "\n".join(["## Mock data", "", rule, "", f"Not scanned in this diff: {rest}." if rest else "Not scanned in this diff: nothing.", "",
                      *block("FAIL", fail), *block("Cleared by Mock-ok", cleared)])
    return ([f"mock data: {len(fail)} hit(s), see ## Mock data"] if fail else []), text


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
    own = gate.own_check(repo)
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


class _Basic(ctypes.Structure):
    _fields_ = [("exit", ctypes.c_void_p), ("peb", ctypes.c_void_p), ("affinity", ctypes.c_void_p), ("priority", ctypes.c_void_p),
                ("pid", ctypes.c_void_p), ("parent", ctypes.c_void_p)]


def _k32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for name in ("CreateJobObjectW", "OpenProcess", "CreateToolhelp32Snapshot"):
        getattr(k32, name).restype = ctypes.c_void_p
    return k32


def _pids(k32) -> "list[int]":
    snap = ctypes.c_void_p(k32.CreateToolhelp32Snapshot(0x2, 0))
    out, entry = [], _Entry()
    entry.size = ctypes.sizeof(_Entry)
    more = k32.Process32FirstW(snap, ctypes.byref(entry))
    while more:
        out.append(entry.pid)
        more = k32.Process32NextW(snap, ctypes.byref(entry))
    k32.CloseHandle(snap)
    return out


def _environment(k32, handle) -> bytes:
    """The raw environment block of another 64-bit Windows process, b"" when it cannot be read."""
    ntdll = ctypes.WinDLL("ntdll")

    def read(address: int, size: int) -> bytes:
        buf, got = ctypes.create_string_buffer(size), ctypes.c_size_t()
        ok = k32.ReadProcessMemory(handle, ctypes.c_void_p(address), buf, ctypes.c_size_t(size), ctypes.byref(got))
        return buf.raw[:got.value] if ok else b""

    info = _Basic()
    if ntdll.NtQueryInformationProcess(handle, 0, ctypes.byref(info), ctypes.sizeof(info), None) != 0 or not info.peb:
        return b""
    params = int.from_bytes(read(info.peb + 0x20, 8), "little")
    if not params:
        return b""
    address, size = int.from_bytes(read(params + 0x80, 8), "little"), int.from_bytes(read(params + 0x3F0, 8), "little")
    return read(address, size) if address and 0 < size < 1 << 22 else b""


def end_marked(marker: str) -> int:
    """End every process whose environment carries this run's marker; returns how many."""
    k32, needle, ended = _k32(), f"{MARKER}={marker}\0".encode("utf-16-le"), 0
    for pid in _pids(k32):
        if pid in (0, 4, os.getpid()):
            continue
        handle = k32.OpenProcess(0x0400 | 0x0010 | 0x0001, False, pid)  # QUERY_INFORMATION | VM_READ | TERMINATE
        if not handle:
            continue
        handle = ctypes.c_void_p(handle)
        try:
            if needle in _environment(k32, handle):
                ended += bool(k32.TerminateProcess(handle, 1))
        finally:
            k32.CloseHandle(handle)
    return ended


class _Tree:
    """Everything a check starts, so nothing outlives it.

    Windows: a job object that dies with this process, plus a marker in the environment, because a Microsoft Store
    program (this machine's `python`) starts outside the job. The marker is kept in `record`, so the next run can end
    what a killed run left behind. Elsewhere: the process group.
    """

    def __init__(self, record: Path) -> None:
        self.record, self.marker = record, uuid.uuid4().hex
        self.env = {**os.environ, MARKER: self.marker}
        if os.name != "nt":
            return
        self.k32 = _k32()
        self.job = ctypes.c_void_p(self.k32.CreateJobObjectW(None, None))
        limits = _Limits()
        limits.basic.flags = 0x2000  # KILL_ON_JOB_CLOSE
        if not self.job or not self.k32.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise VerifyError("cannot create a process group")
        record.write_text(self.marker, encoding="ascii")

    def start(self, proc: subprocess.Popen) -> None:
        self.proc = proc
        if os.name == "nt" and not self.k32.AssignProcessToJobObject(self.job, ctypes.c_void_p(int(proc._handle))):
            proc.kill()
            raise VerifyError("cannot put the check in its process group")

    def stop(self) -> None:
        if os.name != "nt":
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGKILL)
            return
        self.k32.TerminateJobObject(self.job, 1)
        end_run(self.marker)  # from memory: the record may have been cleaned with the rest of the temp folder
        self.k32.CloseHandle(self.job)
        self.record.unlink(missing_ok=True)


def end_run(marker: str) -> None:
    quiet = 0
    for _ in range(50):  # a process may be starting another one right now: stop after three empty rounds
        quiet = 0 if end_marked(marker) else quiet + 1
        if quiet == 3:
            return
        time.sleep(0.1)


def reap(record: Path) -> None:
    """End what an earlier run that was killed left behind."""
    if os.name == "nt" and record.is_file():
        marker = record.read_text(encoding="ascii", errors="replace").strip()
        if re.fullmatch(r"[0-9a-f]{32}", marker):
            end_run(marker)
        record.unlink(missing_ok=True)


def run_check(command: "list[str]", repo: str, log: Path, timeout: float, record: Path) -> "tuple[int | None, float]":
    """(exit code, seconds); exit code None = stopped at the timeout."""
    start = time.monotonic()
    tree = _Tree(record)
    with log.open("wb") as out:
        # The launcher waits for a line, so it is in the job before it can start anything.
        proc = subprocess.Popen([command[0], "-c", LAUNCHER, *command], cwd=repo, env=tree.env, stdin=subprocess.PIPE, stdout=out,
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
    elif not check[1].endswith(".sh"):
        task = Path(repo, ".forge", "task.md")
        line = gate.parse_task(gate.read_text(task)).get("base", "") if task.is_file() else ""
        if base == head or not gate._known_baseline(repo, base, line):
            reasons.append("the baseline is inside the branch, so the branch would choose its own scripts/check.sh")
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
    config = [p for p in git(repo, "diff", "--name-only", "--no-renames", "-z", "--no-ext-diff", base, head).decode("utf-8", "replace").split("\0")
              if p and CHECK_CONFIG.search(p)]
    dup_reasons, dup_text = duplication_section(repo, base, head)
    reasons += dup_reasons
    mock_reasons, mock_text = mock_section(repo, base, head)
    reasons += mock_reasons
    tail = "\n".join(log.read_bytes().decode("utf-8", "replace").replace("\r", "").rstrip().splitlines()[-TAIL:])
    tail = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", tail)
    fence = "`" * (max([3, *map(len, re.findall(r"`+", tail))]) + 1)
    ok = not reasons
    text = "\n".join([
        f"Verdict: {'PASS' if ok else 'FAIL'}", f"SHA: {head}", f"Baseline: {base}", f"Check: {source} (sha256 {digest})",
        f"Finished: {dt.datetime.now().astimezone().isoformat(timespec='seconds')} after {seconds:.0f}s", "",
        "## Reasons", *([f"- {r}" for r in reasons] or ["- none"]), "", dup_text, *([mock_text] if mock_text else []),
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
