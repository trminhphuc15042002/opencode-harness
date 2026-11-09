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
# Hermes registers the background-process tool as ``process_manage``; ``process`` is the older name.
PROCESS_TOOLS = ("process_manage", "process")
_PROCESS_NO_INPUT = ("list", "poll", "log", "wait", "kill", "close", "handoff")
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


def _process_input(args: dict) -> "str | None":
    """Stdin text a ``process`` call sends (write / submit / send), else None."""
    data = args.get("data")
    if not isinstance(data, str) or not data.strip():
        return None
    if str(args.get("action") or "").lower() in _PROCESS_NO_INPUT:
        return None
    return data


def check(tool_name: str, args: Any, task_id: str, *, resolver: "Callable | None" = None,
          root_fn: "Callable | None" = None) -> "tuple[str, str] | None":
    args = args if isinstance(args, dict) else {}
    ctx = Context(tool_name=tool_name, args=args, task_id=task_id or "")
    if tool_name in EDIT_TOOLS:
        entries = edit_entries(tool_name, args)
        raws = [e["raw"] for e in entries]
        if not raws:
            return ("unresolved", f"{tool_name}: no target path in the call; cannot verify it is inside a git repo")
    elif tool_name == "terminal" or (tool_name in PROCESS_TOOLS and _process_input(args) is not None):
        workdir = resolve_workdir({} if tool_name != "terminal" else args, task_id, root_fn, resolver)
        if workdir is None:
            return ("unresolved", f"{tool_name} workdir: cannot resolve the task working directory")
        raws = None
    else:
        return None  # process without input / execute_code: out of scope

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
BUILTIN_PROTECT = (".env", ".env.*", "scripts/check.sh", ".gitattributes")  # plus NEVER_ALLOWED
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
    ("AWS access key id", re.compile(_B + r"A(?:KIA|SIA)[0-9A-Z]{16}")),
    ("GitHub token", re.compile(_B + r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("GitHub fine-grained token", re.compile(_B + r"github_pat_[A-Za-z0-9_]{22,}")),
    ("GitLab token", re.compile(_B + r"glpat-[A-Za-z0-9_-]{20,}")),
    ("Slack token", re.compile(_B + r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("OpenAI/Anthropic API key", re.compile(_B + r"s[k]-[A-Za-z0-9_-]{20,}")),
    ("Stripe live key", re.compile(_B + r"[rs][k]_live_[A-Za-z0-9]{16,}")),
    ("Google API key", re.compile(_B + r"AIza[0-9A-Za-z_-]{35}")),
    ("Hugging Face token", re.compile(_B + r"hf_[A-Za-z0-9]{30,}")),
    ("npm token", re.compile(_B + r"npm_[A-Za-z0-9]{36}")),
    ("Hermes personal access token", re.compile(_B + r"hpat_[A-Za-z0-9_-]{20,}")),
    ("JSON web token", re.compile(_B + r"eyJ[A-Za-z0-9_-]{7,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
)
_GENERIC_SECRET = re.compile(
    r"""(?i:(password|passwd|secret|api[_-]?key|apikey|token))([A-Za-z_]*)["']?\s*[:=]\s*(["']?)"""
    r"""([A-Za-z0-9_\-+/=!@#%^&*~]{16,})""")
_PLACEHOLDER_VALUE = ("example", "changeme", "xxx", "dummy", "placeholder")
_PLACEHOLDER_MARKS = ("${", "<", "process.env", "os.environ")
_IDENTIFIER = re.compile(r"[A-Za-z0-9_]+")
_CAMEL_WORDS = re.compile(r"[A-Za-z][a-z]{2,}(?:[A-Z][a-z]{2,})+[0-9]{0,4}")
_ENCODED_SECRET = re.compile(r"[A-Za-z0-9+/=]{32,}")
_KEY_SUFFIXES = ("", "_key", "key")


def _char_classes(value: str) -> int:
    return (any(c.islower() for c in value) + any(c.isupper() for c in value)
            + any(c.isdigit() for c in value) + any(not c.isalnum() for c in value))


def _generic_secret(text: str, m: "re.Match") -> bool:
    word, suffix, quote, value = m.group(1).lower(), m.group(2), m.group(3), m.group(4)
    around = text[max(m.start(4) - len(quote), 0):m.end(4) + 1]  # the value, its quotes and the next char only
    if any(p in around for p in _PLACEHOLDER_MARKS) or any(p in value.lower() for p in _PLACEHOLDER_VALUE):
        return False
    follow = text[m.end(4):m.end(4) + 2]
    if not quote and _IDENTIFIER.fullmatch(value) and (follow[:1] == "(" or re.match(r"\.[A-Za-z_]", follow)):
        return False  # a call or member access, not a literal
    if _CAMEL_WORDS.fullmatch(value) and (suffix or not quote):
        return False  # an identifier or a name (tokenStorageKey = "AuthTokenStorageKey1"), not a literal secret
    if _char_classes(value) >= 3:
        return True
    return (word not in ("password", "passwd") and suffix.lower() in _KEY_SUFFIXES
            and _ENCODED_SECRET.fullmatch(value) is not None and _char_classes(value) >= 2
            and any(c.isdigit() for c in value))


def find_secret(text: str) -> "str | None":
    """Label of the first high-precision secret pattern found in ``text``, else None."""
    for label, rx in _SECRET_PATTERNS:
        if rx.search(text):
            return label
    for m in _GENERIC_SECRET.finditer(text):
        if _generic_secret(text, m):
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
# Terminal rules (S2c): only git staging/commit-all, protected `git add`, and guard config
# (also applied to the stdin text of `process` write/submit).
# Everything else in a terminal command is out of scope on purpose (no rm/mv/redirect parsing).
# Coarse token scan, no shell emulation: EVERY token of a segment is checked, so wrappers (`sudo -u x`,
# `env -u X`, `timeout 5`, `nice`, ...) never matter. A token whose basename is `git` starts a git command;
# a shell / `eval` token is followed into its `-c` text (`env -S` text is re-split); words after
# `echo` are scanned too (`echo git add -A` is over-blocked on purpose). A single quoted token
# (`git commit -m "git add -A later"`, `echo 'git add -A'`) is data and is allowed.
# Unbalanced quotes fall back to whitespace splitting.
#
# Heredoc bodies are never dropped: they are only cut out of the line they belong to (so their quotes
# cannot unbalance it) and every body line, delimiter line included, is scanned as a command line of
# its own. `<<` inside `(( ))` / `$(( ))` is arithmetic, not a heredoc; a heredoc detected by mistake
# (`$'EOF'`) only ever adds scanned lines. Quoted words are never separators or redirections.
#
# The shell cwd is NOT simulated: staging paths are resolved against the call's workdir only, and
# `git -C <path>` against that workdir (outside the repo or unresolvable -> `unresolved`). Instead a
# call that has a `cd` / `pushd` / `popd` word anywhere (heredoc bodies, comments, function / brace / if
# bodies, behind `builtin` / `command` / `VAR=1`; quoted text such as a `-m "fix cd script"` message
# is not a word) AND a git staging / commit command is blocked (rule `cd-with-git`); inside
# `bash -c` / `eval` text the check ignores quoting, so a quoted `cd` there blocks too.
#
# Accepted limits (the mandatory diff-scan at review is the backstop): command substitution inside
# double quotes or backticks (`x="$(git add -A)"`, ``echo `git add -A` ``); `eval $'git add -A'`; stdin
# split across several process_manage writes; `$(echo git)` / `$g` as the command name; `xargs git add`;
# `python - <<EOF` shelling out; plumbing that stages without `git add` (read-tree, apply --cached,
# hash-object, plain `update-index <path>`); brace / variable expansion of policy file names;
# policy-name glob false positives (`ls forge-*`, `rm f*.json` are blocked); a heredoc body that
# literally contains a blocked command (`cat <<EOF > notes.txt` with a `git add -A` line) is blocked;
# a heredoc commit message containing the word cd, and `git commit -m x # comment` with cd in the comment,
# are over-blocked (fail safe; accepted). Directory redirects with add/stage are blocked (`unresolved`): a
# `-C` / `--chdir` before git in a segment with `env`, any GIT_WORK_TREE / GIT_DIR / GIT_INDEX_FILE /
# GIT_COMMON_DIR word (assignment, env argument, export) in a call that stages, and `git --work-tree/--git-dir`.
# Shell text nested deeper than two levels, or `-c` without text, is `unresolved` when the segment mentions git.
# ---------------------------------------------------------------------------

_SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
_ENV_SPLIT = re.compile(r"^(?:-[^-]*S|--split-string=?)")
_ENV_CHDIR = re.compile(r"^(?:-[A-Za-z]*C|--chdir)")
_GIT_DIR_ENV = re.compile(r"^(?:GIT_WORK_TREE|GIT_DIR|GIT_INDEX_FILE|GIT_COMMON_DIR)(?:=|$)")
_DIR_REDIRECT = ("unresolved", "directory redirect (env -C/--chdir, GIT_WORK_TREE/GIT_DIR/GIT_INDEX_FILE/GIT_COMMON_DIR) with git add: "
                 "cannot tell which tree this stages from; set the terminal workdir instead and don't redirect git dirs")
_COMMIT_VALUE_SHORT = "mFCct"
_COMMIT_VALUE_LONG = ("--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author", "--date",
                      "--cleanup", "--fixup", "--squash", "--trailer")
_GIT_VALUE_GLOBALS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env")
_ADD_ALL_LONG = ("--all", "--update", "--no-ignore-removal")
_PATHSPEC_FILE = "--pathspec-from-file"
_ADD_USE = "use `git add <explicit paths>`"
_POLICY_NAMES = ("guard-allow", GUARD_CONFIG, "forge-permissions")
_POLICY_FILES = ("forge-permissions.json", GUARD_CONFIG, "guard-allow.json")
_POLICY_GLOB_LITERALS = 6  # a glob token needs this many literal chars to count as naming a policy file (not `*.json`)
_EXPAND_TIMEOUT = 10
_HEREDOC_WORD_END = " \t\r\n;&|()<>"
_PUNCT = frozenset("();<>|&")
_FD_PREFIX = re.compile(r"^(?:\d+|\{[A-Za-z_]\w*\})$")
_GIT_CONFIG_ENV = re.compile(r"^GIT_CONFIG\w*(?:=|$)", re.I)
_CONFIG_READ_FLAGS = ("--list", "-l")
_CONFIG_INCLUDE_KEYS = ("alias.", "include.", "includeif.")
_UPDATE_INDEX_STAGE = ("--add", "--cacheinfo", "--index-info")


def _heredoc_delim(command: str, i: int) -> "tuple[str, bool] | None":
    """Heredoc operator at ``command[i:]`` (``<<``, not ``<<<``): (delimiter, strip_tabs), else None.

    Only looks ahead; the caller keeps scanning the word itself so its quotes are tracked as usual.
    """
    n = len(command)
    if not command.startswith("<<", i) or command.startswith("<<<", i):
        return None
    j = i + 2
    strip = j < n and command[j] == "-"
    j += strip
    while j < n and command[j] in " \t":
        j += 1
    word: "list[str]" = []
    while j < n and command[j] not in _HEREDOC_WORD_END:
        c = command[j]
        if c == "$" and j + 1 < n and command[j + 1] in "'\"":
            j += 1
        elif c == "\\" and j + 1 < n:
            word.append(command[j + 1])
            j += 2
        elif c == "'":
            end = command.find("'", j + 1)
            end = n if end < 0 else end
            word.append(command[j + 1:end])
            j = end + 1
        elif c == '"':
            j += 1
            while j < n and command[j] != '"':
                if command[j] == "\\" and j + 1 < n:
                    j += 1
                word.append(command[j])
                j += 1
            j += 1
        else:
            word.append(c)
            j += 1
    delim = "".join(word)
    return (delim, strip) if delim else None


def _heredoc_end(command: str, pos: int, delim: str, strip: bool) -> "int | None":
    """Index just after the first line from ``pos`` that is exactly ``delim``, else None (never found)."""
    n = len(command)
    while pos <= n:
        eol = command.find("\n", pos)
        eol = n if eol < 0 else eol
        line = command[pos:eol].rstrip("\r")
        if (line.lstrip("\t") if strip else line) == delim:
            return eol + 1
        pos = eol + 1
    return None


def _arith_end(command: str, i: int) -> int:
    """Index just after the ``))`` closing the arithmetic ``((`` at ``command[i:]``, 0 if it is a nested subshell."""
    depth = 0
    for j in range(i, len(command)):
        if command[j] == "(":
            depth += 1
        elif command[j] == ")":
            depth -= 1
            if depth == 0:
                return j + 1 if command[j - 1] == ")" and j - 1 > i else 0
    return 0


def _split_lines(command: str) -> "list[str]":
    """Split on UNQUOTED newlines (``\\n`` / ``\\r\\n``): the shell runs each line as its own command.

    Backslash-newline is a line continuation (joined); newlines inside quotes, ``$( )`` and comment
    text stay in place. A frame stack tracks ``'``, ``"``, ``$(`` and ``(`` (quotes nest inside
    ``$(`` and ``$(`` inside ``"``). Heredoc bodies are never quote-tracked: they are cut out of the line they belong
    to, up to the first line that is exactly the delimiter (``<<-`` ignores leading tabs), and every
    body line plus the delimiter line comes back as a line of its own (after the line it belongs to),
    so nothing in a body escapes scanning. A delimiter that never appears keeps the rest as normal
    lines (fail closed).
    ``<<`` inside ``((`` ... ``))`` / ``$((`` ... ``))`` is arithmetic and never starts a heredoc.
    Unbalanced quotes / ``$(`` keep the rest in one chunk, which the caller splits loosely.
    """
    lines: "list[str]" = []
    deferred: "list[str]" = []
    arith = 0
    buf: "list[str]" = []
    stack: "list[str]" = []
    pending: "list[tuple[str, bool]]" = []
    i, n = 0, len(command)
    while i < n:
        ch = command[i]
        top = stack[-1] if stack else ""
        if top == "'":
            buf.append(ch)
            if ch == "'":
                stack.pop()
        elif top == '"':
            if ch == "\\" and i + 1 < n:
                buf.append(command[i:i + 2])
                i += 2
                continue
            if command.startswith("$(", i):
                stack.append("$(")
                buf.append("$(")
                i += 2
                continue
            buf.append(ch)
            if ch == '"':
                stack.pop()
        elif ch == "\\" and i + 1 < n:
            if command.startswith("\n", i + 1):
                i += 2
                continue
            if command.startswith("\r\n", i + 1):
                i += 3
                continue
            buf.append(command[i:i + 2])
            i += 2
            continue
        elif ch in "\"'":
            stack.append(ch)
            buf.append(ch)
        elif command.startswith("$(", i):
            arith = max(arith, _arith_end(command, i + 1) if command.startswith("$((", i) else 0)
            stack.append("$(")
            buf.append("$(")
            i += 2
            continue
        elif ch == "(":
            arith = max(arith, _arith_end(command, i) if command.startswith("((", i) else 0)
            stack.append("(")
            buf.append(ch)
        elif ch == ")":
            if stack:
                stack.pop()
            buf.append(ch)
        elif ch == "#" and (not buf or buf[-1] in " \t\n;&|()"):
            end = command.find("\n", i)
            end = n if end < 0 else end
            buf.append(command[i:end])
            i = end
            continue
        elif command.startswith("<<<", i):
            buf.append("<<<")
            i += 3
            continue
        elif command.startswith("<<", i):
            found = _heredoc_delim(command, i) if i >= arith else None
            if found:
                pending.append(found)
            buf.append("<<")
            i += 2
            continue
        elif ch == "\n":
            resume = i + 1
            for delim, strip in pending:
                nxt = _heredoc_end(command, resume, delim, strip)
                if nxt is None:
                    break
                deferred.extend(command[resume:nxt].split("\n"))
                resume = nxt
            pending = []
            if "$(" in stack:
                buf.append("\n")
            else:
                lines.append("".join(buf))
                lines.extend(deferred)
                buf, deferred = [], []
            i = resume
            continue
        else:
            buf.append(ch)
        i += 1
    lines.append("".join(buf))
    lines.extend(deferred)
    return [ln.rstrip("\r") for ln in lines if ln.strip()]


def _tokenize(line: str) -> "list[tuple[str, bool]]":
    """Shell words of one line as (text, is_operator); raises ValueError on an unbalanced quote.

    Quotes and backslashes are resolved like ``shlex`` (posix); an operator is a run of UNQUOTED
    ``();<>|&`` characters, so a quoted ``';'`` / ``'>'`` stays a plain word.
    """
    out: "list[tuple[str, bool]]" = []
    i, n = 0, len(line)
    while i < n:
        if line[i] in " \t\r\n":
            i += 1
        elif line[i] in _PUNCT:
            j = i
            while j < n and line[j] in _PUNCT:
                j += 1
            out.append((line[i:j], True))
            i = j
        else:
            word: "list[str]" = []
            while i < n and line[i] not in " \t\r\n" and line[i] not in _PUNCT:
                c = line[i]
                if c == "\\":
                    if i + 1 >= n:
                        raise ValueError("No escaped character")
                    word.append(line[i + 1])
                    i += 2
                elif c == "'":
                    end = line.find("'", i + 1)
                    if end < 0:
                        raise ValueError("No closing quotation")
                    word.append(line[i + 1:end])
                    i = end + 1
                elif c == '"':
                    i += 1
                    while i < n and line[i] != '"':
                        if line[i] == "\\" and i + 1 < n and line[i + 1] in '"\\':
                            i += 1
                        word.append(line[i])
                        i += 1
                    if i >= n:
                        raise ValueError("No closing quotation")
                    i += 1
                else:
                    word.append(c)
                    i += 1
            out.append(("".join(word), False))
    return out


def _split_segments(command: str, sink: "list[str] | None" = None) -> "list[list[str]]":
    """Command segments of ``command``: words only, with separators and redirections removed.

    An unquoted punctuation token (only ``();<>|&``) with a paren is a separator (``cat <(git add -A)``
    is still scanned); one with ``<`` / ``>`` is a redirection: it and the word after it (target, fd,
    heredoc delimiter, here-string) are dropped, and a ``;`` / ``&&`` / ``||`` in the operator
    (``;>f``) also ends the segment. Quoted punctuation (``-m ';'``) is an ordinary word. A numeric or
    ``{name}`` word right before it is the fd and is dropped too. Adjacency is gone, so
    ``git add 2 >log`` drops a path named ``2`` and ``git commit -m 5 >x file`` can hide ``file``
    (accepted; contrived). ``sink`` collects every plain word, redirect targets included, for the
    policy-file name check.
    """
    segments: "list[list[str]]" = [[]]
    for line in _split_lines(command):
        try:
            tokens = _tokenize(line)
        except ValueError:
            tokens = []
            for part in re.split(r"(\n|[();<>|&]+)", line):
                if part == "\n":
                    tokens.append((";", True))
                elif part and set(part) <= _PUNCT:
                    tokens.append((part, True))
                else:
                    tokens.extend((w.strip("\"'"), False) for w in part.split())
        skip = 0
        for idx, (tok, punct) in enumerate(tokens):
            if skip:
                if not punct:
                    skip -= 1
                    if sink is not None:
                        sink.append(tok)
                    continue
                skip = 0
            if not punct:
                if sink is not None:
                    sink.append(tok)
                segments[-1].append(tok)
            elif "(" in tok or ")" in tok or ("<" not in tok and ">" not in tok):
                segments.append([])
            else:
                if ";" in tok or "&&" in tok or "||" in tok:
                    segments.append([])
                elif segments[-1] and _FD_PREFIX.match(segments[-1][-1]):
                    segments[-1].pop()
                skip = 2 if tok == "<<" and tokens[idx + 1:idx + 2] == [("-", False)] else 1
        segments.append([])  # an unquoted newline ends the command
    return [seg for seg in segments if seg]


def _short_has(token: str, letter: str, value_flags: str) -> bool:
    for ch in token[1:]:
        if ch == letter:
            return True
        if ch in value_flags:
            return False
    return False


def _word(tok: str) -> str:
    base = os.path.basename(tok.replace(chr(92), "/")).lower()
    return base[:-4] if base.endswith(".exe") else base


def _git_args_at(seg: "list[str]", i: int) -> "tuple[list[str], str | None, bool]":
    """(args after the ``git`` token ``seg[i]`` incl. subcommand, -C chain, config overridden)."""
    rest = seg[i + 1:]
    chain = None
    override = False
    j = 0
    while j < len(rest) and rest[j].startswith("-"):
        opt = rest[j]
        if opt == "-C" and j + 1 < len(rest):
            chain = rest[j + 1] if chain is None else os.path.join(chain, rest[j + 1])
            j += 2
        elif opt in _GIT_VALUE_GLOBALS:
            override = override or opt in ("-c", "--config-env")
            j += 2
        else:
            override = override or opt.startswith("--config-env")
            j += 1
    return rest[j:], chain, override


def _commit_scan(args: "list[str]") -> "tuple[bool, list[str]]":
    """(commit -a/--all given, positional pathspecs) of ``git commit`` args (``args[0]`` is the subcommand)."""
    all_flag, paths, skip, opts_done = False, [], False, False
    for tok in args[1:]:
        if skip:
            skip = False
        elif opts_done:
            paths.append(tok)
        elif tok == "--":
            opts_done = True
        elif tok.startswith("--"):
            name, eq, _ = tok.partition("=")
            if name == "--all":
                all_flag = True
            elif len(name) >= 3 and _PATHSPEC_FILE.startswith(name):
                paths.append(tok)  # pathspecs read from a file
            else:
                skip = not eq and name in _COMMIT_VALUE_LONG
        elif tok.startswith("-") and len(tok) > 1:
            for k, ch in enumerate(tok[1:], 1):
                if ch == "a":
                    all_flag = True
                elif ch in _COMMIT_VALUE_SHORT:
                    skip = k == len(tok) - 1
                    break
        else:
            paths.append(tok)
    return all_flag, paths


def _expand_pathspec(here: str, spec: str, force: bool) -> "list[str] | None":
    """Repo-relative files ``git add <spec>`` could stage from ``here`` (modified + untracked), else None."""
    import subprocess

    cmd = ["git", "-C", here, "-c", "core.fsmonitor=false", "ls-files", "-z", "--full-name", "-m", "-o"]
    if not force:  # git add -f also stages ignored files
        cmd.append("--exclude-standard")
    cmd += ["--", spec]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False, timeout=_EXPAND_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return [name for name in proc.stdout.decode("utf-8", "replace").split("\0") if name]


def _policy_token_hit(tokens: "list[str]") -> "tuple[str, str] | None":
    """guard-config hit when a word names a policy file after shell quoting is resolved (``"forge-""permissions.json"``, ``forge-perm*.json``)."""
    for tok in tokens:
        base = os.path.basename(tok.replace(chr(92), "/")).lower()
        if re.search(r"[*?\[]", base):
            if sum(1 for c in base if c not in "*?[]") < _POLICY_GLOB_LITERALS:
                continue
            name = next((f for f in _POLICY_FILES if fnmatch.fnmatchcase(f, base)), None)
        else:
            name = base if base in _POLICY_FILES else None
        if name:
            return ("guard-config", f"commands mentioning {name} are blocked; Forge guard config is not editable from the shell")
    return None


def _inner_hit(ctx: Context, text: str, cwd: str, depth: int) -> "tuple[str, str] | None":
    """Rules for command text that a shell / eval re-parses (``bash -c TEXT``, ``eval TEXT``)."""
    words: "list[str]" = []
    segs = _split_segments(text, words)
    hit = _policy_token_hit(words) or _dir_env_hit(segs)
    for inner in segs:
        hit = hit or _terminal_git(ctx, inner, cwd, depth + 1)
    return hit


def _dir_env_hit(segs: "list[list[str]]") -> "tuple[str, str] | None":
    """GIT_WORK_TREE / GIT_DIR / ... anywhere in a call that stages with add / stage."""
    if any(_GIT_DIR_ENV.match(tok) for seg in segs for tok in seg) and any(_runs_staging(seg, ("add", "stage"), ("env",)) for seg in segs):
        return _DIR_REDIRECT
    return None


def _shell_text(seg: "list[str]", k: int) -> "str | None":
    """Command text the shell / eval / env at ``seg[k]`` re-parses (``-c TEXT``, eval words, ``env -S`` string), else None."""
    word, rest, text = _word(seg[k]), seg[k + 1:], None
    if word == "env":
        n = next((n for n, tok in enumerate(rest) if _ENV_SPLIT.match(tok)), None)
        if n is not None:
            text = " ".join([_ENV_SPLIT.sub("", rest[n], 1)] + rest[n + 1:])
    elif word == "eval":
        text = " ".join(rest)
    elif word in _SHELLS:
        n = next((n for n, tok in enumerate(rest) if tok.startswith("-") and not tok.startswith("--") and "c" in tok), None)
        if n is not None:
            text = next((tok for tok in rest[n + 1:] if tok != "--"), "")
    return text


def _shell_hit(ctx: Context, seg: "list[str]", k: int, cwd: str, depth: int) -> "tuple[str, str] | None":
    """``seg[k]`` is a shell / eval / env: re-parse the text it runs (``-c TEXT``, eval words, ``env -S`` string)."""
    text = _shell_text(seg, k)
    if text is None:
        return None
    if depth >= 2 or not text.strip():
        if any("git" in tok.lower() for tok in seg):
            return ("unresolved", f"{seg[k]}: cannot read the command text it runs (nested too deep or missing); run git directly with explicit paths")
        return None
    return _inner_hit(ctx, text, cwd, depth)


def _terminal_git(ctx: Context, seg: "list[str]", cwd: str, depth: int = 0) -> "tuple[str, str] | None":
    if any(_GIT_CONFIG_ENV.match(tok) for tok in seg):
        return ("git-config-override", "GIT_CONFIG_* can define aliases that hide git add -A; run git without config overrides")
    for k in range(len(seg)):
        hit = _shell_hit(ctx, seg, k, cwd, depth)
        if hit:
            return hit
    for i, tok in enumerate(seg):
        if _word(tok) == "git":
            hit = _git_hit(ctx, seg, i, cwd)
            if hit:
                return hit
    return None


def _git_hit(ctx: Context, seg: "list[str]", i: int, cwd: str) -> "tuple[str, str] | None":
    args, chain, override = _git_args_at(seg, i)
    if args and args[0] in ("add", "stage"):
        if any(_word(tok) == "env" for tok in seg[:i]) and any(_ENV_CHDIR.match(tok) for tok in seg[:i]):
            return _DIR_REDIRECT
        if any(g.startswith(("--work-tree", "--git-dir")) for g in seg[i + 1:len(seg) - len(args)]):
            return ("unresolved", "git --work-tree/--git-dir with add: cannot tell which tree this stages from; set the terminal workdir instead")
    if override:
        return ("git-config-override", "git -c / --config-env / GIT_CONFIG_* can define aliases that hide git add -A; run git without config overrides")
    if not args:
        return None
    sub = args[0]
    here = os.path.normpath(os.path.join(cwd, chain)) if chain else cwd
    if sub == "config":
        low = [a.lower() for a in args[1:]]
        if any(a in _CONFIG_READ_FLAGS or a.startswith("--get") for a in low):
            return None
        if any(a.startswith(_CONFIG_INCLUDE_KEYS) for a in low):
            return ("git-config-override", "git config alias.* / include.* can define aliases that hide git add -A; run git without config overrides")
        return None
    if sub == "update-index":
        for tok in args[1:]:
            name = tok.split("=", 1)[0]
            if tok.startswith("--") and len(name) >= 4 and any(opt.startswith(name) for opt in _UPDATE_INDEX_STAGE):
                return ("git-update-index", f"git update-index {name} stages paths without git add's checks; use git add <paths>")
        return None
    if sub == "commit":
        all_flag, paths = _commit_scan(args)
        if all_flag:
            return ("git-add-all", "git commit -a/--all stages every tracked change; stage with `git add <explicit paths>` and run `git commit`")
        if paths:
            return ("git-commit-paths", f"git commit with pathspecs ({paths[0]}) stages them implicitly; {_ADD_USE} then run `git commit -m ...` with no paths")
        return None
    if sub not in ("add", "stage"):
        return None
    if chain is not None:
        if re.search(r"[$`*?\[]|^~", chain):
            return ("unresolved", f"git -C {chain}: cannot tell which directory this stages from; run git from the workdir with explicit paths")
        rel = relpath(here, ctx.targets[0].root)
        if rel == ".." or rel.startswith("../") or os.path.isabs(rel):
            return ("unresolved", f"git -C {chain}: outside the repo; set the terminal workdir to the repo and use explicit paths")
    paths, opts_done, force = [], False, False
    for tok in args[1:]:
        if not opts_done and tok == "--":
            opts_done = True
        elif not opts_done and tok.startswith("--"):
            name = tok.split("=", 1)[0]
            if len(name) >= 3 and any(c.startswith(name) for c in _ADD_ALL_LONG):
                return ("git-add-all", f"git add {name} stages everything; {_ADD_USE}")
            if len(name) >= 3 and _PATHSPEC_FILE.startswith(name):
                return ("git-magic-pathspec", f"git add {name} reads pathspecs from a file; {_ADD_USE}")
            force = force or (len(name) >= 3 and "--force".startswith(name))
        elif not opts_done and tok.startswith("-") and len(tok) > 1:
            if "A" in tok[1:] or "u" in tok[1:]:
                return ("git-add-all", f"git add {tok} stages everything; {_ADD_USE}")
            force = force or "f" in tok[1:]
        else:
            paths.append(tok)
    for tok in paths:
        if os.path.normpath(tok.replace(chr(92), "/")) == "." or tok in (":/", ":(top)"):
            return ("git-add-all", f"git add {tok} stages everything; {_ADD_USE}")
    for tok in paths:
        if tok.startswith(":"):
            return ("git-magic-pathspec", f"git add {tok}: magic pathspecs hide what is staged; {_ADD_USE} with plain paths")
    for tok in paths:
        ab = os.path.normpath(tok if os.path.isabs(tok) else os.path.join(here, tok))
        has_glob = re.search(r"[*?\[]", tok) is not None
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
        if has_glob or os.path.isdir(ab):
            expanded = _expand_pathspec(here, tok, force)
            top = find_repo_root(here)
            if expanded is None or top is None:
                return ("unresolved", f"git add {tok}: cannot list the files this pathspec stages (git ls-files failed); {_ADD_USE} on plain file paths")
            for name in expanded:
                hit = _protected_hit(ctx, [Target(raw=name, path=os.path.join(top, *name.split("/")), root=top)])
                if hit:
                    detail = hit[1] if hit[0] != "protected-path" else f"would stage {hit[1]}"
                    return (hit[0], f"git add {tok} {detail}; {_ADD_USE} on other files")
    return None


_CD_WORDS = ("cd", "pushd", "popd")
_STAGING_SUBS = ("add", "stage", "commit", "update-index")
_CD_WITH_GIT = ("cd-with-git", "don't combine cd/pushd/popd with git staging in one call; "
                "set the terminal workdir instead and run git in a separate call")


def _runs_shell(seg: "list[str]", extra: "tuple[str, ...]" = ()) -> bool:
    return any(_word(tok) in _SHELLS + ("eval",) + extra for tok in seg)


def _runs_staging(seg: "list[str]", subs: "tuple[str, ...]" = _STAGING_SUBS, extra: "tuple[str, ...]" = ()) -> bool:
    """Segment that runs a git staging / commit command (directly, or inside ``bash -c`` / ``eval`` text)."""
    for i, tok in enumerate(seg):
        if _word(tok) == "git":
            args = _git_args_at(seg, i)[0]
            if args and args[0] in subs:
                return True
    return _runs_shell(seg, extra) and re.search(r"\bgit\b.*\b(" + "|".join(subs) + r")\b", " ".join(seg)) is not None


def _shell_text_changes_dir(seg: "list[str]") -> bool:
    """``cd`` word in the text a shell / eval re-parses; quoting is ignored (fail closed)."""
    if not _runs_shell(seg):
        return False
    text = re.sub(r"[\\'\"]", "", " ".join(seg))
    return any(word in _CD_WORDS for word in re.split(r"[\s;&|(){}<>`$=]+", text))


def rule_terminal(ctx: Context) -> "tuple[str, str] | None":
    if (ctx.tool_name != "terminal" and ctx.tool_name not in PROCESS_TOOLS) or not ctx.targets:
        return None
    command = ctx.args.get("command") if ctx.tool_name == "terminal" else _process_input(ctx.args)
    if not isinstance(command, str):
        return None
    low = command.lower()
    for name in _POLICY_NAMES:
        if name in low:
            return ("guard-config", f"commands mentioning {name} are blocked; Forge guard config is not editable from the shell")
    cwd = ctx.targets[0].path
    words: "list[str]" = []
    segs = _split_segments(command, words)
    hit = _policy_token_hit(words) or _dir_env_hit(segs)
    if hit:
        return hit
    for seg in segs:
        hit = _terminal_git(ctx, seg, cwd)
        if hit:
            return hit
    if any(_runs_staging(seg) for seg in segs):
        if any(word.lstrip("$") in _CD_WORDS for word in words) or any(_shell_text_changes_dir(seg) for seg in segs):
            return _CD_WITH_GIT
    return None


RULES.extend([rule_protected_path, rule_secrets, rule_test_weakening, rule_terminal])


# ---------------------------------------------------------------------------
# Base-checkout fence: independent of check() / RULES (no repo requirement, no secrets, no protect-tests).
# A profile with ``base_fence`` may not change refs / history / index of the BASE checkout (a repo root
# whose ``.git`` is a directory) from a terminal call, and may never run ref-destroying git commands anywhere
# (refs, stash and config are shared by every worktree). A linked worktree (``.git`` is a file) is free to
# merge / reset / commit. The target directory is the call's explicit ``workdir`` plus any ``git -C`` chain;
# the shell cwd is never simulated: a git command that changes things without an explicit ``workdir`` is
# refused, so is one combined with cd / pushd / popd, GIT_DIR-style variables, ``env -C`` or
# ``--git-dir`` / ``--work-tree``. Read-only git (status, log, diff ...) runs anywhere, with or without a workdir.
# Commands without the word git never touch the filesystem. Same tokenizer and wrapper scan as the staging rules
# (every token whose basename is ``git`` starts a git command; sh / eval / env -S text is re-parsed two levels deep,
# deeper text that mentions git is refused). A segment run by a pure-read tool (grep, rg, echo, cat, ls ... after
# env / sudo / time wrappers) holds only arguments, so its ``git`` words are not commands. A shell that reads its
# commands from stdin (``echo ... | bash``, ``bash <<< ...``) cannot be checked, so it is refused when the call
# mentions git anywhere. Input over 64 KB or with over 2000 ``(`` that mentions git is refused without parsing.
#
# Git can be made to run an arbitrary command by configuration, so the exec surface (``-c`` / ``--config-env`` keys,
# command-running environment prefixes) is ALLOW-listed, and only where it matters: when the target is the base
# checkout, the call has no explicit workdir, or the text is process stdin. In a linked worktree those checks are
# skipped. Always refused, everywhere: GIT_DIR / GIT_WORK_TREE / GIT_COMMON_DIR / GIT_INDEX_FILE / GIT_CONFIG_*
# assigned or exported outside a one-command prefix, GIT_ALLOW_PROTOCOL, ``-c`` keys core.worktree / alias.* /
# include* / protocol.*, ``::`` remote helpers and ``--upload-pack`` / ``--exec`` / ``--receive-pack`` / ``--pager`` for
# fetch / pull / push / ls-remote / clone, ``git grep -O``, a standalone export of PAGER / EDITOR / VISUAL (and other
# command-running variables) with a non-trivial value. ``git -C`` is resolved against the physical workdir.
#
# Accepted limits (the end-of-batch snapshot of the base checkout is the backstop): python -c / script files /
# make or npm scripts / git hooks that call git, ``$(echo git)`` / ``$g``, command substitution inside double
# quotes, ANSI-C quoting (``$'\x67it'``),
# powershell / cmd text, ``gh pr checkout``, a remote whose configured URL is a local path, stdin split across
# several process writes, variables set through ``source`` / ``.`` files, ``git diff --output=<file>``,
# ``core.alternateRefsCommand`` (not reachable at the base through the -c allow-list), writes straight into ``.git``.
# ---------------------------------------------------------------------------

BASE_FENCE_NO_WORKDIR = "no-workdir"
BASE_FENCE_BLOCKED = "base-checkout"
BASE_FENCE_RERUN = "rerun"
_FENCE_MAX_CHARS = 64 * 1024
_FENCE_MAX_PARENS = 2000

_FENCE_READONLY = ("status", "diff", "log", "show", "rev-parse", "rev-list", "merge-base", "ls-files", "ls-tree",
                   "cat-file", "blame", "grep", "describe", "shortlog", "for-each-ref", "show-ref", "ls-remote",
                   "cherry", "range-diff", "name-rev", "check-ignore", "check-attr", "var", "version", "help",
                   "count-objects", "verify-commit", "whatchanged", "show-branch")
_FENCE_ANYWHERE = ("update-ref", "gc", "prune", "filter-branch", "maintenance")
_FENCE_REMOTE_CMDS = ("fetch", "pull", "push", "ls-remote", "clone")
_FENCE_REMOTE_EXEC_OPTS = ("--upload-pack", "--exec", "--receive-pack", "--pager")
_FENCE_REFLOG_READ = ("", "show", "exists", "list")
_FENCE_SYMREF_FLAGS = ("-q", "--quiet", "--short", "--no-short", "--recurse", "--no-recurse")
_FENCE_TAG_WRITE = ("asmfFued", ("--annotate", "--sign", "--message", "--force", "--file", "--local-user", "--edit",
                                  "--delete", "--create-reflog"))
_FENCE_TAG_LIST = ("ln", ("--list", "--contains", "--points-at", "--merged", "--no-merged"))
_FENCE_REMOTE_WRITE = ("add", "remove", "rm", "rename", "set-url", "set-head", "set-branches", "prune")
_FENCE_CONFIG_WRITE = ("e", ("--add", "--unset", "--unset-all", "--replace-all", "--edit", "--rename-section",
                             "--remove-section"))
_FENCE_REPLACE_WRITE = ("dfe", ("--delete", "--edit", "--graft", "--convert-graft-file", "--force"))
_FENCE_PURE_READ = ("grep", "egrep", "fgrep", "rg", "ag", "echo", "printf", "cat", "ls", "wc", "head", "tail")
_FENCE_WRAPPERS = ("env", "sudo", "time", "nohup", "command", "exec", "!")
_FENCE_SHELLS = ("bash", "sh", "zsh", "dash", "ksh", "fish", "ash")
_FENCE_SHELL_VALUE_OPTS = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
_FENCE_ASSIGN = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)
_FENCE_DECL = ("export", "declare", "typeset", "readonly", "local")
_FENCE_REDIRECT_ENV = re.compile(r"^(?:GIT_WORK_TREE|GIT_DIR|GIT_COMMON_DIR|GIT_INDEX_FILE|GIT_CONFIG\w*)$", re.I)
_FENCE_PROTOCOL_ENV = re.compile(r"^GIT_ALLOW_PROTOCOL$", re.I)
_FENCE_EXEC_ENV = re.compile(r"^(?:GIT_EXTERNAL_DIFF|GIT_PAGER|PAGER|GIT_SSH|GIT_SSH_COMMAND|GIT_ASKPASS|GIT_EDITOR|"
                             r"GIT_SEQUENCE_EDITOR|GIT_PROXY_COMMAND|GIT_EXEC_PATH|EDITOR|VISUAL)$", re.I)
_FENCE_PERSIST_HINT = re.compile(r"(?:PAGER|EDITOR|VISUAL)\s*=", re.I)
_FENCE_SAFE_EXEC_VALUES = ("", "cat", "true", "false", ":")
_FENCE_ENV_SAFE_PREFIX = ("LC_", "GIT_AUTHOR_", "GIT_COMMITTER_")
_FENCE_ENV_SAFE_NAMES = ("LANG", "NO_COLOR", "GIT_TERMINAL_PROMPT")
_FENCE_GLOBAL_FLAGS = ("-p", "-P", "--paginate", "--no-pager", "--bare", "--no-replace-objects", "--literal-pathspecs",
                       "--glob-pathspecs", "--noglob-pathspecs", "--icase-pathspecs", "--no-optional-locks",
                       "--no-advice", "--version", "--help", "-h", "--html-path", "--man-path", "--info-path")
_FENCE_GLOBAL_EQ = ("--namespace", "--exec-path", "--attr-source", "--super-prefix", "--list-cmds")
_FENCE_ALWAYS_KEYS = _CONFIG_INCLUDE_KEYS + ("core.worktree", "protocol.")
_FENCE_SAFE_KEYS = ("color.", "user.", "core.quotepath", "advice.", "commit.gpgsign", "merge.conflictstyle", "rebase.",
                    "core.autocrlf", "core.safecrlf", "i18n.", "log.", "diff.algorithm", "diff.renames",
                    "diff.colormoved")
_FENCE_BRANCH_SHORT = "vaqrli"
_FENCE_BRANCH_LONG = ("--verbose", "--all", "--remotes", "--list", "--show-current", "--contains", "--no-contains",
                      "--merged", "--no-merged", "--points-at", "--sort", "--format", "--abbrev", "--no-abbrev",
                      "--color", "--no-color", "--column", "--no-column", "--ignore-case", "--omit-empty", "--quiet")
_FENCE_BRANCH_LIST = ("--list", "--show-current", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at")
_FENCE_VALUE_OPTS = ("--depth", "--deepen", "--shallow-since", "--shallow-exclude", "-j", "--jobs", "--upload-pack",
                     "--refmap", "-o", "--server-option", "--negotiation-tip", "--filter", "--repo", "--receive-pack",
                     "--exec", "--push-option")
_FENCE_WT_ADD_OPTS = ("--detach", "-q", "--quiet", "--no-checkout", "--checkout")
_FENCE_BAD_DIR = re.compile(r"[$`*?\[]|^~")
_FENCE_MSYS_DRIVE = re.compile(r"^/(?:cygdrive/)?([A-Za-z])(?:/|$)")
_FENCE_LOCAL_REMOTE = re.compile(r"^(?:[.~/\\]|file:|[A-Za-z]:[\\/])", re.I)


def _fence_base_root(path: Any) -> "str | None":
    """Root of the BASE checkout containing ``path`` (symlinks resolved), else None."""
    if not isinstance(path, str) or not path.strip():
        return None
    root = find_repo_root(os.path.realpath(path))
    if root is None:
        return None
    git_dir = os.path.join(root, ".git")
    return root if os.path.isdir(git_dir) and not os.path.islink(git_dir) else None


def is_base_checkout(path: Any) -> bool:
    """True when ``path`` is inside a repo root whose ``.git`` is a directory (a linked worktree has a ``.git`` file)."""
    return _fence_base_root(path) is not None


def _fence_native(path: str) -> str:
    """Git Bash / Cygwin drive path (``/c/Users/x``) as a Windows path; unchanged elsewhere."""
    if os.name == "nt":
        m = _FENCE_MSYS_DRIVE.match(path)
        if m:
            return f"{m.group(1).upper()}:/" + path[m.end():]
    return path


def _fence_flags(args: "list[str]") -> "tuple[list[str], list[str]]":
    """(option tokens, positional tokens) of a git subcommand's arguments (``args[0]`` is the subcommand)."""
    flags: "list[str]" = []
    pos: "list[str]" = []
    done = False
    for tok in args[1:]:
        if not done and tok == "--":
            done = True
        elif not done and tok.startswith("-") and len(tok) > 1:
            flags.append(tok)
        else:
            pos.append(tok)
    return flags, pos


def _fence_has(flags: "list[str]", shorts: str, longs: "tuple[str, ...]" = ()) -> bool:
    """A short letter in ``shorts`` (also inside a combined ``-vD``) or an unambiguous prefix of a long option in ``longs``."""
    for tok in flags:
        if tok.startswith("--"):
            name = tok.partition("=")[0]
            if len(name) >= 3 and any(long.startswith(name) for long in longs):
                return True
        elif any(ch in shorts for ch in tok[1:]):
            return True
    return False


def _fence_remote_args(args: "list[str]") -> "tuple[list[str], list[str], str | None]":
    """(options, positionals, --repo value) of fetch / pull / push; options in ``_FENCE_VALUE_OPTS`` take the next token."""
    flags: "list[str]" = []
    pos: "list[str]" = []
    repo = None
    skip = None
    done = False
    for tok in args[1:]:
        if skip is not None:
            if skip == "--repo":
                repo = tok
            skip = None
        elif not done and tok == "--":
            done = True
        elif not done and tok.startswith("-") and len(tok) > 1:
            flags.append(tok)
            name, eq, value = tok.partition("=")
            if name == "--repo" and eq:
                repo = value
            elif not eq and tok in _FENCE_VALUE_OPTS:
                skip = tok
        else:
            pos.append(tok)
    return flags, pos, repo


def _fence_globals(region: "list[str]") -> "tuple[list[str], list[str], bool] | None":
    """(-C values, -c / --config-env keys, --git-dir / --work-tree given) of the options before the subcommand.

    None when an option is not recognised: it could swallow the subcommand name, so the call is refused.
    Consumption mirrors ``_git_args_at``.
    """
    dirs: "list[str]" = []
    keys: "list[str]" = []
    redirected = False
    i = 0
    while i < len(region):
        opt = region[i]
        name, eq, value = opt.partition("=")
        if opt in _GIT_VALUE_GLOBALS:
            val = region[i + 1] if i + 1 < len(region) else ""
            if opt == "-C":
                dirs.append(val)
            elif opt in ("-c", "--config-env"):
                keys.append(val.partition("=")[0].lower())
            elif opt in ("--git-dir", "--work-tree"):
                redirected = True
            i += 2
            continue
        if eq and name in ("--git-dir", "--work-tree"):
            redirected = True
        elif eq and name == "--config-env":
            keys.append(value.partition("=")[0].lower())
        elif opt not in _FENCE_GLOBAL_FLAGS and not (eq and name in _FENCE_GLOBAL_EQ):
            return None
        i += 1
    return dirs, keys, redirected


def _fence_config_args(args: "list[str]") -> "tuple[list[str], list[str]]":
    """(options, positionals) of ``git config`` arguments; the value of ``-f`` / ``--file`` is not a positional."""
    flags: "list[str]" = []
    pos: "list[str]" = []
    skip = False
    done = False
    for tok in args[1:]:
        if skip:
            skip = False
        elif not done and tok == "--":
            done = True
        elif not done and tok.startswith("-") and len(tok) > 1:
            name, eq, _ = tok.partition("=")
            if tok.startswith("-f") and not tok.startswith("--"):
                flags.append("-f")
                skip = tok == "-f"
            else:
                flags.append(name if eq and tok.startswith("--") else tok)
                skip = not eq and tok.startswith("--") and len(name) >= 4 and "--file".startswith(name)
        else:
            pos.append(tok)
    return flags, pos


def _fence_worktree_add(args: "list[str]") -> "tuple[str, str | None, str | None]":
    """``git worktree add``: only ``--detach <path> [<commit>]`` (plus quiet / checkout flags) is allowed."""
    opts: "list[str]" = []
    pos: "list[str]" = []
    done = False
    for tok in args[args.index("add") + 1:]:
        if not done and tok == "--":
            done = True
        elif not done and tok.startswith("-") and len(tok) > 1:
            opts.append(tok)
        else:
            pos.append(tok)
    if "--detach" not in opts or any(o not in _FENCE_WT_ADD_OPTS for o in opts) or not 1 <= len(pos) <= 2:
        return ("block", "git worktree add is only allowed as `--detach <path under .worktrees/> [<sha>]` "
                         "(no -b / -B / -f / --lock)", None)
    return ("wtadd", None, pos[0])


def _fence_sub(args: "list[str]") -> "tuple[str, str | None, str | None]":
    """(kind, detail, worktree-add path) for a git subcommand: kind is ``read``, ``mut``, ``wtadd`` or ``block``."""
    sub = args[0]
    flags, pos = _fence_flags(args)
    second = pos[0] if pos else ""
    shared = "is blocked in every checkout (refs, stash and config are shared by all worktrees)"
    if sub in _FENCE_REMOTE_CMDS:
        if any("::" in tok for tok in args[1:]):
            return ("block", f"git {sub} with a '::' remote helper URL (ext::, fd::, helper::) can run an arbitrary command", None)
        if _fence_has(flags, "u" if sub == "clone" else "", _FENCE_REMOTE_EXEC_OPTS):
            return ("block", f"git {sub} --upload-pack / --exec / --receive-pack / --pager runs an arbitrary command", None)
    if sub in _FENCE_READONLY:
        if sub == "grep" and _fence_has(flags, "O", ("--open-files-in-pager",)):
            return ("block", "git grep -O/--open-files-in-pager runs an arbitrary command", None)
        return ("read", None, None)
    if sub in _FENCE_ANYWHERE:
        return ("block", f"git {sub} {shared}", None)
    if sub == "symbolic-ref":
        if len(pos) == 1 and all(f in _FENCE_SYMREF_FLAGS for f in flags):
            return ("read", None, None)
        return ("block", f"git symbolic-ref (write form) {shared}", None)
    if sub == "branch":
        if _fence_has(flags, "dDfmMC", ("--delete", "--force", "--move")):
            return ("block", f"git branch -f/-D/-d/-m/-M {shared}", None)
        if _fence_has(flags, "u", ("--set-upstream-to", "--unset-upstream", "--edit-description")):
            return ("block", f"git branch -u/--set-upstream-to/--unset-upstream/--edit-description {shared}", None)
        valid = all((f.partition("=")[0] in _FENCE_BRANCH_LONG) if f.startswith("--")
                    else all(ch in _FENCE_BRANCH_SHORT for ch in f[1:]) for f in flags)
        listing = any(f.partition("=")[0] in _FENCE_BRANCH_LIST or (not f.startswith("--") and "l" in f[1:]) for f in flags)
        return ("read" if valid and (listing or not pos) else "mut", None, None)
    if sub == "tag":
        if _fence_has(flags, "d", ("--delete",)):
            return ("block", f"git tag -d {shared}", None)
        if _fence_has(flags, "f", ("--force",)):
            return ("block", f"git tag -f {shared}", None)
        writing, listing = _fence_has(flags, *_FENCE_TAG_WRITE), _fence_has(flags, *_FENCE_TAG_LIST)
        return ("read" if not writing and (listing or not pos) else "mut", None, None)
    if sub == "notes":
        return ("read", None, None) if second in ("", "list", "show") else ("block", f"git notes {second} {shared}", None)
    if sub == "replace":
        if _fence_has(flags, "l", ("--list",)) and not _fence_has(flags, *_FENCE_REPLACE_WRITE):
            return ("read", None, None)
        return ("block", f"git replace {shared}", None)
    if sub == "reflog":
        first = args[1] if len(args) > 1 else ""
        if first.startswith("-") or first in _FENCE_REFLOG_READ:
            return ("read", None, None)
        return ("block", f"git reflog {first} {shared}", None)
    if sub == "fast-import" and _fence_has(flags, "", ("--force",)):
        return ("block", f"git fast-import --force {shared}", None)
    if sub == "worktree":
        if second == "list":
            return ("read", None, None)
        if second == "add":
            return _fence_worktree_add(args)
        return ("block", f"git worktree {second or '<none>'} {shared}", None)
    if sub == "stash":
        if second in ("drop", "clear", "pop", "branch"):
            return ("block", f"git stash {second} {shared}", None)
        return ("read" if second in ("list", "show") else "mut", None, None)
    if sub == "config":
        flags, pos = _fence_config_args(args)
        if _fence_has(flags, *_FENCE_CONFIG_WRITE):
            return ("block", f"git config (write form) {shared}", None)
        low = [a.lower() for a in args[1:]]
        if any(a in _CONFIG_READ_FLAGS or a.startswith("--get") for a in low):
            return ("read", None, None)
        if (pos == ["list"] or (len(pos) == 2 and pos[0] == "get")
                or (len(pos) == 1 and pos[0] not in ("get", "list"))):
            return ("read", None, None)
        return ("block", f"git config (write form) {shared}", None)
    if sub == "remote":
        if second in _FENCE_REMOTE_WRITE:
            return ("block", f"git remote {second} {shared}", None)
        rest = args[1:]
        return ("read" if not rest or second in ("get-url", "show") or all(t in ("-v", "--verbose") for t in rest)
                else "mut", None, None)
    if sub in ("checkout", "switch") and _fence_has(flags, "", ("--ignore-other-worktrees",)):
        return ("block", f"git {sub} --ignore-other-worktrees {shared}", None)
    if sub in ("fetch", "pull", "push"):
        opts, rpos, repo = _fence_remote_args(args)
        remote = repo if repo is not None else (rpos[0] if rpos else None)
        if sub == "push":
            if remote is not None and _FENCE_LOCAL_REMOTE.match(remote):
                return ("block", f"git push to a local path or '.' {shared}", None)
            return ("mut", None, None)
        if any(":" in p for p in rpos[1:]):
            return ("block", f"git {sub} with a src:dst refspec {shared}", None)
        if sub == "pull":
            return ("mut", None, None)
        if _fence_has(opts, "u", ("--update-head-ok",)):
            return ("block", f"git fetch --update-head-ok {shared}", None)
        if remote is not None and _FENCE_LOCAL_REMOTE.match(remote):
            return ("block", f"git fetch from a local path or '.' {shared}", None)
        return ("read", None, None)
    return ("mut", None, None)


def _fence_invocation(seg: "list[str]", i: int) -> "tuple[str, str | None, str, str | None, list[str], list[str], bool]":
    """(kind, detail, subcommand, worktree-add path, -C values, -c keys, --git-dir / --work-tree given) of the git at ``seg[i]``.

    ``block`` is final (refused in every directory). The ``-c`` keys left in the result passed the always-refused
    list (core.worktree, alias.*, include*, protocol.*); the caller checks them against the allow-list where it matters.
    """
    args, _chain, _override = _git_args_at(seg, i)
    parsed = _fence_globals(seg[i + 1:len(seg) - len(args)])
    if parsed is None:
        return ("block", "an unrecognised git option before the subcommand could hide the real command", "", None, [], [],
                False)
    dirs, keys, redirected = parsed
    bad = next((k for k in keys if k.startswith(_FENCE_ALWAYS_KEYS)), None)
    if bad:
        return ("block", f"git -c / --config-env {bad} can redirect git or make it run an arbitrary command",
                args[0] if args else "", None, dirs, keys, redirected)
    if not args:
        return ("read", None, "", None, dirs, keys, redirected)
    kind, detail, wt = _fence_sub(args)
    return (kind, detail, args[0], wt, dirs, keys, redirected)


def _fence_key_safe(key: str) -> bool:
    return any(key.startswith(safe) if safe.endswith(".") else key == safe for safe in _FENCE_SAFE_KEYS)


def _fence_env_safe(name: str, value: str) -> bool:
    """A ``NAME=value`` prefix of a git command that cannot make git run something (checked where the target is the base)."""
    up, low = name.upper(), value.strip().lower()
    if up.startswith(_FENCE_ENV_SAFE_PREFIX) or up in _FENCE_ENV_SAFE_NAMES:
        return True
    if up in ("GIT_PAGER", "PAGER"):
        return low == "cat"
    if up in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR"):
        return low in _FENCE_SAFE_EXEC_VALUES
    return _FENCE_REDIRECT_ENV.match(name) is not None


def _fence_pure_read(seg: "list[str]") -> bool:
    """Segment run by a pure-read tool (grep, echo, cat ...): a ``git`` word in it is an argument, not a command.

    Leading wrappers (env / sudo / time / nohup / command / exec / ``!``), their options and VAR=value words are skipped.
    Tools that start other programs (find, xargs, sed, awk, sh, python, ssh, ``rg --pre``, ``ag --pager``) are never pure.
    """
    for tok in seg:
        word = _word(tok)
        if word in _FENCE_WRAPPERS or tok.startswith("-") or _FENCE_ASSIGN.match(tok):
            continue
        if word not in _FENCE_PURE_READ:
            return False
        if word == "rg":
            return not any(t.startswith(("--pre", "--hostname-bin")) for t in seg)
        if word == "ag":
            return not any(t.startswith("--pager") for t in seg)
        return True
    return False


def _fence_env_hit(segs: "list[list[str]]") -> "str | None":
    """Why an assignment / export of a git directory, git config or command-running variable is refused, else None.

    The Hermes terminal keeps its environment between calls, so a standalone ``export GIT_DIR=<base>/.git`` makes a
    later ``git reset --hard`` run against the base checkout. ``VAR=x git log`` (the variable lives for that one
    command) is fine for the directory variables; GIT_CONFIG_* and command-running variables (GIT_EXTERNAL_DIFF,
    PAGER, GIT_SSH_COMMAND ...) can make read-only git run anything, so those are refused unless the value is harmless.
    """
    for seg in segs:
        if seg and _word(seg[0]) == "set":
            for n, tok in enumerate(seg[1:], 1):
                if (tok.startswith("-") and not tok.startswith("--") and "a" in tok[1:]) or \
                        (tok == "allexport" and seg[n - 1] == "-o"):
                    return "set -a / set -o allexport would export every later variable, GIT_DIR and friends included"
        decl = False
        for idx, tok in enumerate(seg):
            if _word(tok) in _FENCE_DECL:
                decl = True
                continue
            m = _FENCE_ASSIGN.match(tok)
            name, value = (m.group(1), m.group(2)) if m else (tok, None)
            if _FENCE_PROTOCOL_ENV.match(name) and (value is not None or decl):
                return f"{name} assigned or exported here can enable ext:: / fd:: remote helpers that run commands"
            if _FENCE_REDIRECT_ENV.match(name):
                if value is None and not decl:
                    continue
                inline = any(not _FENCE_ASSIGN.match(t) and not t.startswith("-") for t in seg[idx + 1:])
                if decl or not inline or name.upper().startswith("GIT_CONFIG"):
                    return (f"{name} {'exported or ' if decl else ''}assigned here would redirect or reconfigure every "
                            "later git command (the terminal keeps its environment between calls); set the terminal "
                            "workdir instead")
            elif _FENCE_EXEC_ENV.match(name) and (value is not None or decl):
                inline = any(not _FENCE_ASSIGN.match(t) and not t.startswith("-") for t in seg[idx + 1:])
                if (decl or not inline) and (value is None or value.strip().lower() not in _FENCE_SAFE_EXEC_VALUES):
                    return (f"{name}{'=' + value if value is not None else ''} exported or assigned on its own would make "
                            "every later git command run an arbitrary command (the terminal keeps its environment "
                            "between calls)")
    return None


def _fence_shell_text(seg: "list[str]", k: int) -> "str | None":
    """``_shell_text`` that also reads ``fish -c`` / ``ash -c`` text."""
    if _word(seg[k]) in ("fish", "ash"):
        return _shell_text(["bash"] + seg[k + 1:], 0)
    return _shell_text(seg, k)


def _fence_reads_stdin(seg: "list[str]", k: int) -> bool:
    """The shell at ``seg[k]`` has no ``-c`` text and no script file argument, so it reads its commands from stdin."""
    rest = seg[k + 1:]
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--":
            return i + 1 >= len(rest)
        if tok == "-":
            return True
        if tok in _FENCE_SHELL_VALUE_OPTS:
            i += 2
        elif len(tok) > 1 and tok[0] in "-+":
            if tok[0] == "-" and not tok.startswith("--") and "s" in tok[1:]:
                return True
            i += 1
        else:
            return False
    return True


def _fence_collect(command: str, depth: int, scan: dict) -> None:
    """Segments, plain words and git invocations of ``command`` and of the shell text nested in it."""
    segs = _split_segments(command, scan["words"])
    for seg in segs:
        if _fence_pure_read(seg):
            continue
        scan["segs"].append(seg)
        scan["shell_cd"] = scan["shell_cd"] or _shell_text_changes_dir(seg)
        for k in range(len(seg)):
            text = _fence_shell_text(seg, k)
            if text is None:
                if (_word(seg[k]) in _FENCE_SHELLS and _fence_reads_stdin(seg, k)
                        and not any(_word(tok) == "git" for tok in seg[:k])):
                    scan["stdin_shell"] = True
                continue
            if depth >= 2 or not text.strip():
                scan["unreadable"] = scan["unreadable"] or any("git" in tok.lower() for tok in seg)
            else:
                _fence_collect(text, depth + 1, scan)
        for i, tok in enumerate(seg):
            if _word(tok) == "git":
                scan["git"].append((seg, i))


def _fence_under(path: str, home: str) -> bool:
    p, h = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(home))
    try:
        return p != h and os.path.commonpath([p, h]) == h
    except ValueError:
        return False


def _fence_worktree_path_ok(here: str, raw: str) -> bool:
    """``raw`` (a ``git worktree add`` path) lies under ``<repo>/.worktrees/`` of ``here``'s repo or of its parent repo."""
    if _FENCE_BAD_DIR.search(raw):
        return False
    root = find_repo_root(os.path.realpath(here))
    if root is None:
        return False
    homes = [os.path.join(root, ".worktrees")]
    if os.path.basename(os.path.dirname(root)) == ".worktrees":
        homes.append(os.path.join(os.path.dirname(os.path.dirname(root)), ".worktrees"))
    dest = os.path.normpath(os.path.join(here, _fence_native(raw)))
    return any(_fence_under(dest, home) for home in homes)


def _fence_dests(base: "str | None", dirs: "list[str]") -> "list[str] | None":
    """Physical directories a git command runs in: ``base`` plus its ``-C`` chain; None when that cannot be known."""
    if base is None:
        return None
    heres = [os.path.realpath(base)]
    for raw in dirs:
        if _FENCE_BAD_DIR.search(raw):
            return None
        step = _fence_native(raw)
        heres = list(dict.fromkeys(os.path.realpath(p) for h in heres
                                   for p in (os.path.normpath(os.path.join(h, step)), os.path.join(h, step))))
    return heres


def check_base_fence(tool_name: str, args: Any, task_id: str, *, resolver: "Callable | None" = None,
                     root_fn: "Callable | None" = None) -> "tuple[str, str] | None":
    """None (allow) or ``(kind, detail)``: kind is ``BASE_FENCE_NO_WORKDIR``, ``BASE_FENCE_RERUN`` or ``BASE_FENCE_BLOCKED``.

    ``NO_WORKDIR``: a git command that changes things has no explicit workdir. ``RERUN``: the call is unclear (cd,
    ``env -C``, GIT_DIR prefix, ``-C $var``, ``--git-dir``, over-long input); run it again with a workdir and git alone.
    ``BLOCKED``: the target is the base checkout, or the command is refused everywhere.
    Applies to ``terminal`` and to ``process`` calls that send stdin text; anything else is out of scope.
    Raises are NOT swallowed: the hook turns any exception into a block.
    """
    args = args if isinstance(args, dict) else {}
    if tool_name == "terminal":
        command = args.get("command")
    elif tool_name in PROCESS_TOOLS:
        command = _process_input(args)
    else:
        return None
    if not isinstance(command, str):
        return None
    plain = re.sub(r"[\\'\"]", "", command)
    mentions_git = "git" in plain.lower()
    if not mentions_git and _FENCE_PERSIST_HINT.search(plain) is None:
        return None
    if len(command) > _FENCE_MAX_CHARS or command.count("(") > _FENCE_MAX_PARENS:
        return (BASE_FENCE_RERUN, "command is too long or too complex to check (over 64 KB or 2000 '('): "
                                  "chia nhỏ lệnh, split it into smaller calls and run git on its own")
    scan: dict = {"words": [], "segs": [], "git": [], "unreadable": False, "shell_cd": False, "stdin_shell": False}
    _fence_collect(command, 0, scan)
    if "`" in command:
        _fence_collect(command.replace("`", " ; "), 0, scan)
    if scan["unreadable"]:
        return (BASE_FENCE_BLOCKED, "git inside shell text that is nested too deep or missing cannot be checked")
    if mentions_git and scan["stdin_shell"]:
        return (BASE_FENCE_BLOCKED, "a shell that reads its commands from stdin (pipe, here-string, heredoc) in a call "
                                    "that mentions git cannot be checked; pass the commands directly or use bash -c")
    env_why = _fence_env_hit(scan["segs"])
    if env_why:
        return (BASE_FENCE_BLOCKED, env_why)
    workdir = args.get("workdir")
    explicit = tool_name == "terminal" and isinstance(workdir, str) and bool(workdir.strip())
    base_box: "list[str | None]" = []

    def base_dir() -> "str | None":
        if not base_box:
            base_box.append(resolve_workdir(args, task_id, root_fn, resolver) if explicit else None)
        return base_box[0]

    muts = []
    for seg, i in scan["git"]:
        kind, detail, sub, wt, dirs, keys, redirected = _fence_invocation(seg, i)
        if kind == "block":
            return (BASE_FENCE_BLOCKED, detail or "")
        loose_keys = [k for k in keys if not _fence_key_safe(k)]
        loose_env = [f"{m.group(1)}={m.group(2)}" for tok in seg[:i]
                     if (m := _FENCE_ASSIGN.match(tok)) and not _fence_env_safe(m.group(1), m.group(2))]
        if loose_keys or loose_env:
            heres = _fence_dests(base_dir(), dirs)
            if heres is None or any(_fence_base_root(here) is not None for here in heres):
                what = f"-c / --config-env {loose_keys[0]}" if loose_keys else loose_env[0]
                return (BASE_FENCE_BLOCKED, f"{what} can make git run an arbitrary command, and this call has no worktree "
                                            "workdir (or targets the base checkout); only harmless keys and variables "
                                            "(color.*, user.*, LC_*, GIT_EDITOR=true ...) are accepted there")
        if kind != "read":
            muts.append((seg, i, sub, kind, wt, dirs, redirected))
    if not muts:
        return None
    if tool_name != "terminal":
        return (BASE_FENCE_BLOCKED, f"`git {muts[0][2]}` sent as process input: the directory it runs in cannot be checked")
    sub = muts[0][2]
    if scan["shell_cd"] or any(w.lstrip("$") in _CD_WORDS for w in scan["words"]):
        return (BASE_FENCE_RERUN, f"cd / pushd / popd combined with `git {sub}`: pass workdir=<worktree> and run git alone")
    if any(_GIT_DIR_ENV.match(tok) or _GIT_CONFIG_ENV.match(tok) for seg in scan["segs"] for tok in seg):
        return (BASE_FENCE_RERUN, f"GIT_DIR / GIT_WORK_TREE / GIT_COMMON_DIR / GIT_INDEX_FILE / GIT_CONFIG_* with `git {sub}`: "
                                  "cannot tell which tree it changes")
    for seg, i, sub, kind, wt, dirs, redirected in muts:
        if any(_word(tok) == "env" for tok in seg[:i]) and any(_ENV_CHDIR.match(tok) for tok in seg[:i]):
            return (BASE_FENCE_RERUN, f"env -C / --chdir with `git {sub}`: cannot tell which directory it runs in")
        if redirected:
            return (BASE_FENCE_RERUN, f"git --git-dir / --work-tree with `git {sub}`: cannot tell which tree it changes")
        bad = next((raw for raw in dirs if _FENCE_BAD_DIR.search(raw)), None)
        if bad is not None:
            return (BASE_FENCE_RERUN, f"git -C {bad}: cannot tell which directory `git {sub}` runs in")
    base = base_dir()
    if base is None:
        return (BASE_FENCE_NO_WORKDIR, "git command that changes things without an explicit workdir")
    for seg, i, sub, kind, wt, dirs, redirected in muts:
        heres = _fence_dests(base, dirs) or []
        if kind == "wtadd":
            if not all(_fence_worktree_path_ok(here, wt or "") for here in heres):
                return (BASE_FENCE_BLOCKED, "git worktree add --detach is only allowed for a path under <repo>/.worktrees/")
            continue
        for here in heres:
            root = _fence_base_root(here)
            if root is not None:
                return (BASE_FENCE_BLOCKED, f"`git {sub}` would change the base checkout {root}")
    return None


# ---------------------------------------------------------------------------
# Diff-scan CLI (S3): python guard.py --repo <abs> [--allow <rel>]... <baseline> <head>
# The arbiter runs the same three file rules over a reviewed commit range. --allow comes
# from the brief; .forge/guard-allow.json is deliberately NOT read here.
# ---------------------------------------------------------------------------


class _CliError(Exception):
    pass


def _git_prefix() -> "list[str]":
    """Global git options for every scan call; the attributes file is cut off so it cannot hide diffs."""
    return ["-c", "core.quotepath=false", "-c", "diff.relative=false", "-c", f"core.attributesFile={os.devnull}"]


def _git(repo: str, *args: str) -> bytes:
    import subprocess

    cmd = ["git", "-C", repo, *_git_prefix(), *args]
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
        elif line.startswith("Binary files ") and line.endswith(" differ"):
            m = re.match(r"Binary files (.+) and (.+) differ$", line)
            if m:
                name = _unquote_diff_path(m.group(2) if m.group(2) != "/dev/null" else m.group(1))
                name = name[2:] if name.startswith(("a/", "b/")) else name
                files.setdefault(name, {"added": [], "removed": []})["binary"] = True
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


def scan_diff(repo: str, baseline: str, head: str, allow=(), scope=()) -> "list[tuple[str, str, int, str]]":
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
    diff = _parse_diff(_git(repo, "diff", "-U0", "-M", "--no-color", "--text", "--no-ext-diff", "--no-textconv",
                            "--src-prefix=a/", "--dst-prefix=b/", base_sha, head_sha).decode("utf-8", "replace"))
    allowed = {_norm_rel(a) for a in allow}
    scope_globs = [_normalize_glob(g) for g in scope]  # glob rule: no '/' -> basename match anywhere; '**' recursive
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
            if scope_globs and not _matches_any(scope_globs, norm):
                findings.append(("out-of-scope", path, 0, "outside --scope"))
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
        if data.get("binary") and not data["added"] and not data["removed"]:
            findings.append(("binary-change", new, 0, "changed file shows no textual hunks (binary or hidden by attributes); the scan cannot read it"))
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
    parser.add_argument("--scope", action="append", default=[], metavar="GLOB",
                        help="allowed path glob (repeatable); any changed path (incl. both sides of a rename) "
                             "matching none is out-of-scope. A glob without '/' matches the basename anywhere; "
                             "'**' is recursive")
    parser.add_argument("baseline")
    parser.add_argument("head")
    ns = parser.parse_args(argv)
    try:
        findings = scan_diff(ns.repo, ns.baseline, ns.head, ns.allow, scope=ns.scope)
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
