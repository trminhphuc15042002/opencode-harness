"""Forge guard: repo-aware checks for edit/shell tool calls (stdlib only, pure functions).

Loaded by ``__init__.py`` via importlib, so it must not import Hermes at module top.
Relative paths are resolved against the TASK's terminal cwd through Hermes' own
resolver (lazy import), never ``os.getcwd()``: the process cwd is not the worktree the
subagent works in.

``check()`` returns ``None`` (allow) or ``(rule, message)`` where ``message`` is
``"<path>: <reason>"``. New rules plug into ``RULES`` (each takes a ``Context`` and
returns ``None`` or ``(rule, message)``) and run after every target is resolved into a
git repo; ``check()`` itself does not change shape.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from typing import Any, Callable

EDIT_TOOLS = ("write_file", "patch")
_V4A_FILE = re.compile(r"^\*\*\*\s*(?:Update|Add|Delete)\s+File:\s*(.+?)\s*$", re.M)
_V4A_MOVE = re.compile(r"^\*\*\*\s*Move\s+File:\s*(.+?)\s*->\s*(.+?)\s*$", re.M)
_V4A_BEGIN = re.compile(r"^\*\*\*\s*Begin\s+Patch\s*$")
_V4A_END = re.compile(r"^\*\*\*\s*End\s+Patch\s*$")
_V4A_OPS = (
    ("update", re.compile(r"\*\*\*\s*Update\s+File:\s*(.+)")),
    ("add", re.compile(r"\*\*\*\s*Add\s+File:\s*(.+)")),
    ("delete", re.compile(r"\*\*\*\s*Delete\s+File:\s*(.+)")),
    ("move", re.compile(r"\*\*\*\s*Move\s+File:\s*(.+?)\s*->\s*(.+)")),
)


class Target:
    """A resolved path an edit/shell call touches, and the git repo root containing it.

    Edit calls also carry what the call does to the path: ``op`` is ``write`` (write_file),
    ``replace`` (patch replace), ``update`` / ``add`` / ``delete`` / ``move_from`` /
    ``move_to`` (V4A) or ``touch`` (path named, content unknown). ``added`` / ``removed`` are
    the text the call adds / takes away (``removed`` is None for write_file, whose baseline
    is the file on disk); ``write_file`` sets ``whole`` when ``added`` is the full new file.
    """

    def __init__(self, raw: str, path: str, root: str, op: str = "touch",
                 added: "str | None" = None, removed: "str | None" = None, whole: bool = False) -> None:
        self.raw = raw
        self.path = path
        self.root = root
        self.op = op
        self.added = added
        self.removed = removed
        self.whole = whole

    @property
    def rel(self) -> str:
        return relpath(self.path, self.root)


class Context:
    def __init__(self, tool_name: str, args: dict, task_id: str) -> None:
        self.tool_name = tool_name
        self.args = args
        self.task_id = task_id
        self.targets: list[Target] = []
        self.cache: dict = {}  # per-call memo (config files per repo root)


# Extension point (S2b file rules, S2c terminal rules): callables Context -> None | (rule, message).
# The file rules are appended below, after their definitions. They only ever BLOCK:
# delegate children auto-deny approvals, so there is no ask/approve outcome.
RULES: list[Callable[[Context], "tuple[str, str] | None"]] = []


def find_repo_root(path: str) -> "str | None":
    """First ancestor (or the path itself) containing ``.git`` (dir or file, so worktrees work)."""
    if not isinstance(path, str) or not path:
        return None
    cur = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


def relpath(path: str, root: str) -> str:
    try:
        return os.path.relpath(path, root).replace("\\", "/")
    except ValueError:
        return path.replace("\\", "/")


def _default_resolver(path: str, task_id: str):
    from tools.file_tools_paths import _resolve_path_for_task  # lazy: Hermes-only

    return _resolve_path_for_task(path, task_id)


def _default_root_fn(task_id: str):
    from tools.file_tools_paths import _authoritative_workspace_root  # lazy: Hermes-only

    return _authoritative_workspace_root(task_id)


def resolve_target(path: Any, task_id: str, resolver: "Callable | None" = None) -> "str | None":
    """Absolute normalized path, or None when it cannot be resolved. Never uses os.getcwd()."""
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        return None
    if os.path.isabs(path):
        return os.path.normpath(path)
    try:
        resolved = (resolver or _default_resolver)(path, task_id or "default")
    except Exception:
        return None
    if resolved is None:
        return None
    resolved = str(resolved)
    if not resolved or not os.path.isabs(resolved):
        return None
    return os.path.normpath(resolved)


def resolve_workdir(args: dict, task_id: str, root_fn: "Callable | None" = None,
                    resolver: "Callable | None" = None) -> "str | None":
    """Terminal working dir: explicit ``workdir`` (relative -> task cwd) else the task's workspace root."""
    workdir = args.get("workdir") if isinstance(args, dict) else None
    if workdir not in (None, ""):
        return resolve_target(workdir, task_id, resolver)
    try:
        root = (root_fn or _default_root_fn)(task_id or "default")
    except Exception:
        return None
    if not isinstance(root, str) or not root or not os.path.isabs(root):
        return None
    return os.path.normpath(root)


def parse_v4a(text: str) -> "list[dict]":
    """V4A operations as Hermes applies them: ``{op, path, new_path, plus, minus}`` (line lists)."""
    lines = [ln.removesuffix(chr(13)) for ln in text.split(chr(10))]
    start, end = -1, len(lines)
    for i, line in enumerate(lines):
        if _V4A_BEGIN.match(line):
            start = i
        elif _V4A_END.match(line):
            end = i
            break
    ops: list[dict] = []
    cur: "dict | None" = None
    for line in lines[start + 1:end]:
        hit = next(((kind, m) for kind, rx in _V4A_OPS if (m := rx.match(line))), None)
        if hit:
            kind, m = hit
            cur = {"op": kind, "path": m.group(1).strip(), "new_path": None, "plus": [], "minus": []}
            if kind == "move":
                cur["new_path"] = m.group(2).strip()
            ops.append(cur)
            if kind in ("delete", "move"):
                cur = None
        elif cur is not None and line and not line.startswith("@@"):
            if line[0] == "+":
                cur["plus"].append(line[1:])
            elif line[0] == "-":
                cur["minus"].append(line[1:])
    return ops


def edit_entries(tool_name: str, args: dict) -> "list[dict]":
    """Every path an edit call would touch, with what the call does to it.

    ``path`` AND the V4A headers are both collected: Hermes pre-checks ``path`` even in V4A
    mode, but only applies the headers, so a harmless ``path`` must not hide them.
    """
    entries: list[dict] = []
    path = args.get("path")
    if isinstance(path, str) and path.strip():
        entry = {"raw": path, "op": "touch", "added": None, "removed": None, "whole": False}
        if tool_name == "write_file":
            content = args.get("content")
            entry.update(op="write", added=content if isinstance(content, str) else None, whole=True)
        elif isinstance(args.get("old_string"), str) and isinstance(args.get("new_string"), str):
            entry.update(op="replace", added=args["new_string"], removed=args["old_string"])
        entries.append(entry)
    if tool_name == "patch" and isinstance(args.get("patch"), str):
        text = args["patch"]
        for op in parse_v4a(text):
            added, removed = "\n".join(op["plus"]), "\n".join(op["minus"])
            if op["op"] == "move":
                entries.append({"raw": op["path"], "op": "move_from", "added": None, "removed": None, "whole": False})
                entries.append({"raw": op["new_path"], "op": "move_to", "added": None, "removed": None, "whole": False})
            else:
                entries.append({"raw": op["path"], "op": op["op"], "added": added, "removed": removed, "whole": False})
        seen = {e["raw"] for e in entries}
        found = _V4A_FILE.findall(text)  # superset of the parsed ops (also headers after End Patch)
        for src, dst in _V4A_MOVE.findall(text):
            found.extend([src, dst])
        for raw in found:
            if raw not in seen:
                seen.add(raw)
                entries.append({"raw": raw, "op": "touch", "added": None, "removed": None, "whole": False})
    return entries


def edit_targets(tool_name: str, args: dict) -> list[str]:
    """Raw paths an edit call would touch (patch V4A mode: parsed from the patch text)."""
    return [e["raw"] for e in edit_entries(tool_name, args)]


def check(tool_name: str, args: Any, task_id: str, *, resolver: "Callable | None" = None,
          root_fn: "Callable | None" = None) -> "tuple[str, str] | None":
    args = args if isinstance(args, dict) else {}
    ctx = Context(tool_name=tool_name, args=args, task_id=task_id or "")
    if tool_name in EDIT_TOOLS:
        entries = edit_entries(tool_name, args)
        raws = [e["raw"] for e in entries]
        if not raws:
            return ("unresolved", f"{tool_name}: no target path in the call; cannot verify it is inside a git repo")
    elif tool_name == "terminal":
        workdir = resolve_workdir(args, task_id, root_fn, resolver)
        if workdir is None:
            return ("unresolved", "terminal workdir: cannot resolve the task working directory")
        raws = None
    else:
        return None  # S2c: process / execute_code rules

    if raws is None:
        root = find_repo_root(workdir)
        if root is None:
            return ("unresolved", f"{workdir}: terminal workdir is not inside a git repository")
        ctx.targets.append(Target(raw=workdir, path=workdir, root=root))
    else:
        for entry in entries:
            raw = entry["raw"]
            resolved = resolve_target(raw, task_id, resolver)
            if resolved is None:
                return ("unresolved", f"{raw}: path cannot be resolved against the task working directory")
            root = find_repo_root(resolved)
            if root is None:
                return ("unresolved", f"{resolved}: path is not inside a git repository")
            ctx.targets.append(Target(raw=raw, path=resolved, root=root, op=entry["op"],
                                      added=entry["added"], removed=entry["removed"], whole=entry["whole"]))

    for rule in RULES:
        hit = rule(ctx)
        if hit is not None:
            return hit
    return None


# ---------------------------------------------------------------------------
# File rules (S2b): write_file / patch. Block only, never approve.
# ---------------------------------------------------------------------------

GUARD_CONFIG = "forge-guard.json"
ALLOW_CONFIG = ".forge/guard-allow.json"
BUILTIN_PROTECT = (".env", ".env.*", "scripts/check.sh")  # plus NEVER_ALLOWED
ENV_TEMPLATES = (".env.example", ".env.sample", ".env.template")
NEVER_ALLOWED = (".forge/**", "forge-guard.json")  # not even guard-allow.json can unlock these
_MAX_READ = 8 * 1024 * 1024
_GLOBS: dict = {}


class _ConfigError(Exception):
    pass


def _norm_rel(rel: str) -> str:
    """Case-folded POSIX relative path; on Windows also drops trailing dots/spaces and ADS suffixes."""
    parts = []
    for comp in rel.replace(chr(92), "/").split("/"):
        if comp in ("", "."):
            continue
        comp = comp.lower()
        if os.name == "nt":
            comp = comp.split(":", 1)[0].rstrip(". ")
        parts.append(comp)
    return "/".join(parts)


def _glob_regex(pat: str):
    rx = _GLOBS.get(pat)
    if rx is None:
        out, i = [], 0
        while i < len(pat):
            ch = pat[i]
            if pat.startswith("**", i):
                i += 2
                if pat.startswith("/", i):
                    i += 1
                    out.append("(?:.*/)?")
                else:
                    out.append(".*")
                continue
            if ch == "*":
                out.append("[^/]*")
            elif ch == "?":
                out.append("[^/]")
            else:
                out.append(re.escape(ch))
            i += 1
        rx = _GLOBS[pat] = re.compile("".join(out) + r"\Z")
    return rx


def _normalize_glob(glob: str) -> str:
    glob = glob.replace(chr(92), "/").lower()
    while glob.startswith("./"):
        glob = glob[2:]
    glob = glob.lstrip("/")
    return glob + "**" if glob.endswith("/") else glob


def _matches_any(globs, rel: str) -> "str | None":
    """First glob matching the normalized repo-relative path. No ``/`` in a glob: basename match."""
    base = rel.rsplit("/", 1)[-1]
    for glob in globs:
        if "/" in glob:
            if _glob_regex(glob).match(rel):
                return glob
            if glob.endswith("/**") and _glob_regex(glob[:-3]).match(rel):
                return glob
        elif _glob_regex(glob).match(base):
            return glob
    return None


def _dup_hook(pairs):
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key {key!r}")
        out[key] = value
    return out


def _read_string_list(root: str, relname: str, key: str) -> "list[str]":
    """Entries of ``{key: [str, ...]}`` in ``<root>/<relname>``. Missing file: []. Anything odd: _ConfigError."""
    path = os.path.join(root, *relname.split("/"))
    try:
        if os.path.islink(path):
            raise _ConfigError("is a symlink")
        if os.path.getsize(path) > 1_000_000:
            raise _ConfigError("is too large")
        with open(path, "rb") as fh:
            raw = fh.read()
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as exc:
        raise _ConfigError(f"unreadable ({type(exc).__name__})")
    return _parse_string_list(raw, key)


def _parse_string_list(raw: bytes, key: str) -> "list[str]":
    try:
        data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_dup_hook)
    except Exception as exc:
        raise _ConfigError(f"invalid JSON ({type(exc).__name__}: {exc})")
    if not isinstance(data, dict):
        raise _ConfigError("must be a JSON object")
    unknown = sorted(k for k in data if k != key)
    if unknown:
        raise _ConfigError(f"unknown key {unknown[0]!r} (only {key!r} is allowed)")
    value = data.get(key, [])
    if not isinstance(value, list):
        raise _ConfigError(f"{key!r} must be a list of strings")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise _ConfigError(f"{key!r} entries must be non-empty strings")
    return list(value)


def _config(ctx: Context, root: str, relname: str, key: str) -> "list[str]":
    memo = (root, relname)
    hit = ctx.cache.get(memo)
    if hit is None:
        try:
            hit = ("ok", _read_string_list(root, relname, key))
        except _ConfigError as exc:
            hit = ("err", str(exc))
        ctx.cache[memo] = hit
    if hit[0] == "err":
        raise _ConfigError(f"{relname}: {hit[1]}")
    return hit[1]


def _locate(t: Target) -> "tuple[str, str] | None":
    """(lexical rel, real rel) as POSIX strings, or None when the real path leaves the repo root."""
    try:
        real_root = os.path.realpath(t.root)
        real = os.path.realpath(t.path)
        rel_real = os.path.relpath(real, real_root)
    except (OSError, ValueError):
        return None
    rel_real = rel_real.replace(chr(92), "/")
    if rel_real == ".." or rel_real.startswith("../") or os.path.isabs(rel_real):
        return None
    return t.rel, rel_real


def _file_targets(ctx: Context):
    return ctx.targets if ctx.tool_name in EDIT_TOOLS else []


def _allow_set(ctx: Context, root: str) -> "set[str]":
    return {_norm_rel(e) for e in _config(ctx, root, ALLOW_CONFIG, "allow")}


def rule_protected_path(ctx: Context) -> "tuple[str, str] | None":
    return _protected_hit(ctx, _file_targets(ctx))


def _protected_hit(ctx: Context, targets) -> "tuple[str, str] | None":
    for t in targets:
        loc = _locate(t)
        if loc is None:
            return ("protected-path", f"{t.rel}: escapes repo")
        cands = {_norm_rel(loc[0]), _norm_rel(loc[1])}
        for cand in cands:
            glob = _matches_any(NEVER_ALLOWED, cand)
            if glob:
                return ("protected-path", f"{t.rel}: protected by Forge ({glob}); guard-allow.json cannot unlock it")
        try:
            allow = _allow_set(ctx, t.root)
            user = [_normalize_glob(g) for g in _config(ctx, t.root, GUARD_CONFIG, "protect")]
        except _ConfigError as exc:
            return ("forge-guard-config", str(exc))
        if _norm_rel(loc[1]) in allow:
            continue
        for cand in sorted(cands):
            base = cand.rsplit("/", 1)[-1]
            glob = None if base in ENV_TEMPLATES else _matches_any(BUILTIN_PROTECT, cand)
            glob = glob or _matches_any(user, cand)
            if glob:
                return ("protected-path", f"{t.rel}: protected path (matches {glob!r})")
    return None


_B = "(?<![A-Za-z0-9])"
_SECRET_PATTERNS = (
    ("PEM private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("AWS access key id", re.compile(_B + r"AKIA[0-9A-Z]{16}")),
    ("GitHub token", re.compile(_B + r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(_B + r"github_pat_[A-Za-z0-9_]{22,}")),
    ("GitLab token", re.compile(_B + r"glpat-[A-Za-z0-9_-]{20,}")),
    ("Slack token", re.compile(_B + r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("OpenAI/Anthropic API key", re.compile(_B + r"s[k]-[A-Za-z0-9_-]{20,}")),
    ("Stripe live key", re.compile(_B + r"s[k]_live_[A-Za-z0-9]{16,}")),
    ("Google API key", re.compile(_B + r"AIza[0-9A-Za-z_-]{35}")),
)
_GENERIC_SECRET = re.compile(
    r"""(?i:password|passwd|secret|api[_-]?key|apikey|token)[A-Za-z_]*["']?\s*[:=]\s*["']?"""
    r"""([A-Za-z0-9_\-+/=!@#%^&*~]{16,})""")
_PLACEHOLDER_VALUE = ("example", "changeme", "xxx", "dummy", "placeholder")
_PLACEHOLDER_LINE = ("${", "<", "process.env", "os.environ")


def find_secret(text: str) -> "str | None":
    """Label of the first high-precision secret pattern found in ``text``, else None."""
    for label, rx in _SECRET_PATTERNS:
        if rx.search(text):
            return label
    for m in _GENERIC_SECRET.finditer(text):
        value = m.group(1)
        line_end = text.find(chr(10), m.end())
        tail = text[m.start():line_end if line_end >= 0 else len(text)]
        if any(p in tail for p in _PLACEHOLDER_LINE) or any(p in value.lower() for p in _PLACEHOLDER_VALUE):
            continue
        classes = (any(c.islower() for c in value) + any(c.isupper() for c in value)
                   + any(c.isdigit() for c in value) + any(not c.isalnum() for c in value))
        if classes >= 3:
            return "hard-coded credential assignment"
    return None


def rule_secrets(ctx: Context) -> "tuple[str, str] | None":
    for t in _file_targets(ctx):
        if t.added:
            label = find_secret(t.added)
            if label:
                return ("secrets", f"{t.rel}: written content contains a secret ({label}); use an env var or placeholder")
    return None


_TEST_DIRS = ("test", "tests", "__tests__", "spec")
_TEST_BASENAMES = ("test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*",
                   "*Test.cs", "*Tests.cs", "*Test.java")
_SKIP_MARKERS = (
    ("skip/only", re.compile(r"\b(?:it|test|describe)\.(?:skip|only)\(")),
    ("x-prefixed", re.compile(r"\bx(?:it|describe|test)\(")),
    ("focused", re.compile(r"\bf(?:it|describe)\(")),
    ("pytest skip", re.compile(r"@pytest\.mark\.skip")),
    ("pytest skip", re.compile(r"\bpytest\.skip\(")),
    ("unittest skip", re.compile(r"@unittest\.skip")),
    ("xUnit Skip", re.compile(r"\[(?:Fact|Theory)\b[^\]]*\bSkip\s*=")),
    ("Ignore", re.compile(r"\[Ignore\b")),
    ("Go t.Skip", re.compile(r"\bt\.Skip(?:f|Now)?\(")),
)
_ASSERTION = re.compile(r"\bassert\w*|\bexpect\s*\(|\bAssert\.\w+|\.should\b")


def is_test_path(rel: str) -> bool:
    parts = rel.replace(chr(92), "/").split("/")
    if any(p.lower() in _TEST_DIRS for p in parts[:-1]):
        return True
    return any(fnmatch.fnmatchcase(parts[-1], pat) for pat in _TEST_BASENAMES)


def weakening(old: str, new: str) -> "str | None":
    for label, rx in _SKIP_MARKERS:
        if sum(1 for _ in rx.finditer(new)) > sum(1 for _ in rx.finditer(old)):
            return f"adds a {label} marker"
    before, after = len(_ASSERTION.findall(old)), len(_ASSERTION.findall(new))
    if after < before:
        return f"assertion count drops from {before} to {after}"
    return None


def _current_text(t: Target) -> str:
    """Text on disk (missing file or directory: empty). Raises OSError / ValueError when unreadable."""
    path = os.path.realpath(t.path)
    if not os.path.isfile(path):
        return ""
    if os.path.getsize(path) > _MAX_READ:
        raise ValueError("existing file is too large to compare")
    with open(path, "rb") as fh:
        return fh.read().decode("utf-8", errors="replace")


def rule_test_weakening(ctx: Context) -> "tuple[str, str] | None":
    for t in _file_targets(ctx):
        loc = _locate(t)
        if loc is None or not (is_test_path(loc[0]) or is_test_path(loc[1])):
            continue
        try:
            allow = _allow_set(ctx, t.root)
        except _ConfigError as exc:
            return ("forge-guard-config", str(exc))
        if _norm_rel(loc[1]) in allow:
            continue
        if t.op in ("delete", "move_from"):
            return ("test-weakening", f"{t.rel}: deleting or moving a test file")
        if t.op not in ("write", "replace", "update", "add") or t.added is None:
            continue
        if t.op == "write":
            try:
                old = _current_text(t)
            except (OSError, ValueError) as exc:
                return ("test-weakening", f"{t.rel}: cannot read the current file to compare ({exc})")
        else:
            old = t.removed or ""
        reason = weakening(old, t.added)
        if reason:
            return ("test-weakening", f"{t.rel}: {reason}")
    return None


# ---------------------------------------------------------------------------
# Terminal rules (S2c): only git staging/commit-all, protected `git add`, and guard config.
# Everything else in a terminal command is out of scope on purpose (no rm/mv/redirect parsing).
# Text inside a quoted string is NOT executed by us: `echo git add -A` is allowed, but
# `bash -c "git add -A"` is looked into. Unbalanced quotes fall back to whitespace splitting.
# ---------------------------------------------------------------------------

_GIT_WRAPPERS = ("env", "command", "sudo", "time", "exec", "nohup", "builtin", "!", "{", "then", "do", "else", "if")
_SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_SEPARATORS = (";", "&&", "||", "|", "&", "(", ")", "|&", ";;")
_COMMIT_VALUE_SHORT = "mFCct"
_COMMIT_VALUE_LONG = ("--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date")
_GIT_VALUE_GLOBALS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path")
_ADD_USE = "use `git add <explicit paths>`"


def _split_segments(command: str) -> "list[list[str]]":
    import shlex

    try:
        lex = shlex.shlex(command, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        tokens = []
        for part in re.split(r"(&&|\|\||\|&|[;&|()\n])", command):
            if part in _SEPARATORS or part == "\n":
                tokens.append(";")
            else:
                tokens.extend(w.strip("\"'") for w in part.split())
    segments: "list[list[str]]" = [[]]
    for tok in tokens:
        if tok in _SEPARATORS or (tok and set(tok) <= set(";&|()")):
            segments.append([])
        else:
            segments[-1].append(tok)
    return [seg for seg in segments if seg]


def _short_has(token: str, letter: str, value_flags: str) -> bool:
    for ch in token[1:]:
        if ch == letter:
            return True
        if ch in value_flags:
            return False
    return False


def _git_args_of(seg: "list[str]") -> "tuple[list[str], str | None] | None":
    """(args after ``git`` incl. subcommand, -C chain) when the segment runs git, else None."""
    i = 0
    while i < len(seg):
        tok = seg[i]
        if _ENV_ASSIGN.match(tok) or tok in _GIT_WRAPPERS or (i > 0 and tok.startswith("-") and seg[i - 1] in ("env", "sudo")):
            i += 1
            continue
        break
    if i >= len(seg) or os.path.basename(seg[i].replace(chr(92), "/")).lower() not in ("git", "git.exe"):
        return None
    rest = seg[i + 1:]
    chain = None
    j = 0
    while j < len(rest) and rest[j].startswith("-"):
        opt = rest[j]
        if opt == "-C" and j + 1 < len(rest):
            chain = rest[j + 1] if chain is None else os.path.join(chain, rest[j + 1])
            j += 2
        elif opt in _GIT_VALUE_GLOBALS:
            j += 2
        else:
            j += 1
    return rest[j:], chain


def _commit_all(args: "list[str]") -> bool:
    skip = False
    for tok in args[1:]:
        if skip:
            skip = False
            continue
        if tok == "--":
            return False
        if tok == "--all":
            return True
        if tok.startswith("--"):
            skip = tok in _COMMIT_VALUE_LONG
        elif tok.startswith("-") and len(tok) > 1:
            if _short_has(tok, "a", _COMMIT_VALUE_SHORT):
                return True
            skip = tok[-1] in _COMMIT_VALUE_SHORT
    return False


def _terminal_git(ctx: Context, seg: "list[str]", cwd: str, depth: int = 0) -> "tuple[str, str] | None":
    if depth < 2 and seg and os.path.basename(seg[0]).lower() in _SHELLS:
        for k, tok in enumerate(seg[:-1]):
            if tok.startswith("-") and not tok.startswith("--") and "c" in tok:
                for inner in _split_segments(seg[k + 1]):
                    hit = _terminal_git(ctx, inner, cwd, depth + 1)
                    if hit:
                        return hit
                break
    parsed = _git_args_of(seg)
    if parsed is None or not parsed[0]:
        return None
    args, chain = parsed
    sub = args[0]
    here = os.path.normpath(os.path.join(cwd, chain)) if chain else cwd
    if sub == "commit" and _commit_all(args):
        return ("git-add-all", "git commit -a/--all stages every tracked change; stage with `git add <explicit paths>` and run `git commit`")
    if sub not in ("add", "stage"):
        return None
    paths, opts_done = [], False
    for tok in args[1:]:
        if not opts_done and tok == "--":
            opts_done = True
        elif not opts_done and tok.startswith("--"):
            if tok == "--all":
                return ("git-add-all", f"git add --all stages everything; {_ADD_USE}")
        elif not opts_done and tok.startswith("-") and len(tok) > 1:
            if "A" in tok[1:]:
                return ("git-add-all", f"git add -A stages everything; {_ADD_USE}")
        else:
            paths.append(tok)
    for tok in paths:
        if os.path.normpath(tok.replace(chr(92), "/")) == "." or tok in (":/", ":(top)"):
            return ("git-add-all", f"git add {tok} stages everything; {_ADD_USE}")
    for tok in paths:
        if tok.startswith(":") and len(tok) > 1 and tok != ":/":
            continue
        ab = os.path.normpath(tok if os.path.isabs(tok) else os.path.join(here, tok))
        root = find_repo_root(os.path.dirname(ab) if re.search(r"[*?\[]", os.path.basename(ab)) else ab)
        if root is None:
            continue
        rel = relpath(ab, root)
        base = rel.rsplit("/", 1)[-1].lower()
        if re.search(r"[*?\[]", base) and base.startswith(".env") and not base.startswith(ENV_TEMPLATES):
            return ("protected-path", f"{tok}: git add of a protected path (.env files); {_ADD_USE} on other files")
        hit = _protected_hit(ctx, [Target(raw=tok, path=ab, root=root)])
        if hit and hit[0] == "protected-path":
            return ("protected-path", f"git add {hit[1]}")
        if hit:
            return hit
    return None


def rule_terminal(ctx: Context) -> "tuple[str, str] | None":
    if ctx.tool_name != "terminal" or not ctx.targets:
        return None
    command = ctx.args.get("command")
    if not isinstance(command, str):
        return None
    low = command.lower()
    for name in ("guard-allow", GUARD_CONFIG):
        if name in low:
            return ("guard-config", f"commands mentioning {name} are blocked; Forge guard config is not editable from the shell")
    cwd = ctx.targets[0].path
    for seg in _split_segments(command):
        if os.path.basename(seg[0]) == "cd" and len(seg) >= 2 and not seg[1].startswith(("-", "~", "$")):
            cwd = os.path.normpath(seg[1] if os.path.isabs(seg[1]) else os.path.join(cwd, seg[1]))
            continue
        hit = _terminal_git(ctx, seg, cwd)
        if hit:
            return hit
    return None


RULES.extend([rule_protected_path, rule_secrets, rule_test_weakening, rule_terminal])


# ---------------------------------------------------------------------------
# Diff-scan CLI (S3): python guard.py --repo <abs> [--allow <rel>]... <baseline> <head>
# The arbiter runs the same three file rules over a reviewed commit range. --allow comes
# from the brief; .forge/guard-allow.json is deliberately NOT read here.
# ---------------------------------------------------------------------------


class _CliError(Exception):
    pass


def _git(repo: str, *args: str) -> bytes:
    import subprocess

    cmd = ["git", "-C", repo, "-c", "core.quotepath=false", "-c", "diff.relative=false", *args]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False)
    except OSError as exc:
        raise _CliError(f"cannot run git: {exc}")
    if proc.returncode != 0:
        raise _CliError(f"git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


def _unquote_diff_path(raw: str) -> str:
    raw = raw.rstrip("\t")
    if len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
        raw = re.sub(r"\\(.)", lambda m: {"t": "\t", "n": "\n"}.get(m.group(1), m.group(1)), raw[1:-1])
    return raw


def _parse_diff(text: str) -> "dict[str, dict]":
    """path -> {"added": [(lineno, text)], "removed": [text]} from ``git diff -U0``."""
    files: "dict[str, dict]" = {}
    cur = None
    old_path = None
    lineno = 0
    for line in text.split("\n"):
        if line.startswith("diff --git "):
            cur = None
            old_path = None
        elif cur is None and line.startswith("--- "):
            old_path = _unquote_diff_path(line[4:])
        elif cur is None and line.startswith("+++ "):
            new = _unquote_diff_path(line[4:])
            if new == "/dev/null":
                new = old_path or ""
            if new.startswith(("a/", "b/")):
                new = new[2:]
            cur = files.setdefault(new, {"added": [], "removed": []})
        elif line.startswith("@@") and cur is not None:
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line)
            lineno = int(m.group(1)) if m else 0
        elif cur is not None and line.startswith("+"):
            cur["added"].append((lineno, line[1:].removesuffix(chr(13))))
            lineno += 1
        elif cur is not None and line.startswith("-"):
            cur["removed"].append(line[1:].removesuffix(chr(13)))
    return files


def _name_status(raw: bytes) -> "list[tuple[str, str, str]]":
    parts = raw.decode("utf-8", "replace").split("\0")
    out, i = [], 0
    while i < len(parts) and parts[i]:
        status = parts[i][0]
        if status in "RC" and i + 2 < len(parts) + 1:
            out.append((status, parts[i + 1], parts[i + 2]))
            i += 3
        else:
            out.append((status, parts[i + 1], parts[i + 1]))
            i += 2
    return out


def _marker_line(added: "list[tuple[int, str]]") -> int:
    for lineno, text in added:
        if any(rx.search(text) for _, rx in _SKIP_MARKERS):
            return lineno
    return 0


def scan_diff(repo: str, baseline: str, head: str, allow=()) -> "list[tuple[str, str, int, str]]":
    """Findings ``(rule, path, line, message)`` for baseline..head. Raises _CliError on git trouble."""
    if not os.path.isdir(repo):
        raise _CliError(f"{repo}: not a directory")
    _git(repo, "rev-parse", "--is-inside-work-tree")
    shas = {}
    for ref in (baseline, head):
        if ref.startswith("-"):
            raise _CliError(f"{ref}: invalid revision")
        shas[ref] = _git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}").decode().strip()
    base_sha, head_sha = shas[baseline], shas[head]
    status = _name_status(_git(repo, "diff", "--name-status", "-M", "-z", "--no-ext-diff", base_sha, head_sha))
    diff = _parse_diff(_git(repo, "diff", "-U0", "-M", "--no-color", "--no-ext-diff", "--no-textconv",
                            "--src-prefix=a/", "--dst-prefix=b/", base_sha, head_sha).decode("utf-8", "replace"))
    allowed = {_norm_rel(a) for a in allow}
    findings: "list[tuple[str, str, int, str]]" = []
    user: "list[str]" = []
    if _git(repo, "ls-tree", head_sha, "--", GUARD_CONFIG).strip():
        try:
            user = [_normalize_glob(g) for g in _parse_string_list(_git(repo, "show", f"{head_sha}:{GUARD_CONFIG}"), "protect")]
        except _ConfigError as exc:
            findings.append(("forge-guard-config", GUARD_CONFIG, 0, f"{GUARD_CONFIG}: {exc}"))
    for st, old, new in status:
        for path in dict.fromkeys((old, new)):
            norm = _norm_rel(path)
            glob = _matches_any(NEVER_ALLOWED, norm)
            if glob:
                findings.append(("protected-path", path, 0, f"protected by Forge ({glob}); cannot be allowed"))
            elif norm not in allowed:
                base = norm.rsplit("/", 1)[-1]
                glob = None if base in ENV_TEMPLATES else _matches_any(BUILTIN_PROTECT, norm)
                glob = glob or _matches_any(user, norm)
                if glob:
                    findings.append(("protected-path", path, 0, f"protected path changed (matches {glob!r}); not allowed by the brief"))
        data = diff.get(new, {"added": [], "removed": []})
        for lineno, text in data["added"]:
            label = find_secret(text)
            if label:
                findings.append(("secrets", new, lineno, f"added line contains a secret ({label}); value not shown"))
        if not (is_test_path(old) or is_test_path(new)):
            continue
        if _norm_rel(old) in allowed and _norm_rel(new) in allowed:
            continue
        if st == "D":
            findings.append(("test-weakening", new, 0, "test file deleted"))
        elif st == "R" and is_test_path(old) and not is_test_path(new):
            findings.append(("test-weakening", old, 0, f"test file moved out of test paths to {new}"))
        else:
            added = [t for _, t in data["added"]]
            reason = weakening("\n".join(data["removed"]), "\n".join(added))
            if reason:
                findings.append(("test-weakening", new, _marker_line(data["added"]), reason))
    return findings


def main(argv: "list[str] | None" = None) -> int:
    import argparse
    import sys

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="guard.py", description="Scan baseline..head for Forge guard violations.")
    parser.add_argument("--repo", required=True, help="absolute path of the repository / worktree")
    parser.add_argument("--allow", action="append", default=[], metavar="RELPATH",
                        help="path the brief allows (skips protected-path and test-weakening; repeatable)")
    parser.add_argument("baseline")
    parser.add_argument("head")
    ns = parser.parse_args(argv)
    try:
        findings = scan_diff(ns.repo, ns.baseline, ns.head, ns.allow)
    except _CliError as exc:
        print(f"guard: {exc}", file=sys.stderr)
        return 2
    for rule, path, line, message in findings:
        print(f"{rule} {path}:{line} {message}")
    if findings:
        return 1
    print("GUARD_PASS")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
