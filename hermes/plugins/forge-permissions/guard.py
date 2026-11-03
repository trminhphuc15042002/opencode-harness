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

import os
import re
from typing import Any, Callable

EDIT_TOOLS = ("write_file", "patch")
_V4A_FILE = re.compile(r"^\*\*\*\s*(?:Update|Add|Delete)\s+File:\s*(.+?)\s*$", re.M)
_V4A_MOVE = re.compile(r"^\*\*\*\s*Move\s+File:\s*(.+?)\s*->\s*(.+?)\s*$", re.M)


class Target:
    """A resolved path an edit/shell call touches, and the git repo root containing it."""

    def __init__(self, raw: str, path: str, root: str) -> None:
        self.raw = raw
        self.path = path
        self.root = root

    @property
    def rel(self) -> str:
        return relpath(self.path, self.root)


class Context:
    def __init__(self, tool_name: str, args: dict, task_id: str) -> None:
        self.tool_name = tool_name
        self.args = args
        self.task_id = task_id
        self.targets: list[Target] = []


# Extension point (S2b file rules, S2c terminal rules): callables Context -> None | (rule, message).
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


def edit_targets(tool_name: str, args: dict) -> list[str]:
    """Raw paths an edit call would touch (patch V4A mode: parsed from the patch text)."""
    path = args.get("path")
    if isinstance(path, str) and path.strip():
        return [path]
    if tool_name == "patch" and isinstance(args.get("patch"), str):
        text = args["patch"]
        found = _V4A_FILE.findall(text)
        for src, dst in _V4A_MOVE.findall(text):
            found.extend([src, dst])
        return found
    return []


def check(tool_name: str, args: Any, task_id: str, *, resolver: "Callable | None" = None,
          root_fn: "Callable | None" = None) -> "tuple[str, str] | None":
    args = args if isinstance(args, dict) else {}
    ctx = Context(tool_name=tool_name, args=args, task_id=task_id or "")
    if tool_name in EDIT_TOOLS:
        raws = edit_targets(tool_name, args)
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
        for raw in raws:
            resolved = resolve_target(raw, task_id, resolver)
            if resolved is None:
                return ("unresolved", f"{raw}: path cannot be resolved against the task working directory")
            root = find_repo_root(resolved)
            if root is None:
                return ("unresolved", f"{resolved}: path is not inside a git repository")
            ctx.targets.append(Target(raw=raw, path=resolved, root=root))

    for rule in RULES:
        hit = rule(ctx)
        if hit is not None:
            return hit
    return None
