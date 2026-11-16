"""Forge Permissions: port of opencode-harness `permission:` frontmatter to Hermes.

The policy file ``<HERMES_HOME>/forge-permissions.json`` is written by
``hermes/sync_to_hermes.py``. Hermes keeps one plugin manager PER PROFILE HOME,
and a profile-routed subagent runs inside its own profile scope, so this plugin
must be installed in every harness profile (the generator does that); each copy
then enforces the policy of the profile it is running as.

Policy shape::

    {"agent": "arbiter",
     "edit": "allow" | "deny" | "ask",
     "shell": "allow" | "deny" | "ask" | {"<glob>": "allow|deny|ask", ...},
     "mcp": ["codegraph", ...],          # MCP servers this agent may call
     "mcp_known": ["codegraph", ...],    # every harness MCP server (others pass through)
     "guard": true,                      # optional bool: also run guard.check() (workers)
     "base_fence": true,                 # optional bool: base-checkout fence for terminal git (guard.check_base_fence)
     "deny_tools": ["execute_code"]}     # optional list[str]: tools blocked outright

A missing policy file leaves the profile untouched. A policy file that is present but
unreadable / invalid / ambiguous (bad JSON, non-object, duplicate keys, non-bool
``guard`` or ``base_fence``) fails CLOSED: every edit and shell tool is blocked until
``sync_to_hermes.py`` rewrites it. Hermes swallows exceptions raised by hooks and then
RUNS the tool, so the hook body never lets an exception escape: it blocks instead.

Shell dict semantics follow OpenCode: the LAST matching glob wins, ``*`` is the
fallback.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

POLICY_FILE = "forge-permissions.json"
# skill_manage is deliberately NOT an edit tool: it only writes into skills.create_dir
# (E:/config_harmess/skills/hermes-learned), which every agent is allowed to improve.
EDIT_TOOLS = {"write_file", "patch"}
SHELL_TOOLS = {"terminal", "process", "execute_code", "browser_exec"}
# Hermes registers its background-process tool as ``process_manage``. It follows no shell policy
# (read-only agents poll with it), but a guarded worker's stdin text still goes through the guard.
GUARD_ONLY_TOOLS = {"process_manage"}
_FENCE_TOOLS = {"terminal", "process", "process_manage"}  # base_fence: terminal + process calls that send stdin
_PROCESS_NO_INPUT = ("list", "poll", "log", "wait", "kill", "close", "handoff")  # same as guard.py

RECOVER = "python E:/config_harmess/hermes/sync_to_hermes.py"
INVALID: Any = object()  # cached marker: forge-permissions.json present but not trustworthy

_cache: dict[str, tuple[float, Any]] = {}
_guard_module: Any = None


class _DuplicateKey(ValueError):
    pass


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey(f"duplicate key {key!r}")
        out[key] = value
    return out


def _load_guard():
    global _guard_module
    if _guard_module is None:
        path = Path(__file__).resolve().parent / "guard.py"
        spec = importlib.util.spec_from_file_location("forge_permissions_guard", path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _guard_module = module
    return _guard_module


def _home() -> Path | None:
    try:
        from hermes_constants import get_hermes_home
        return Path(get_hermes_home())
    except Exception:  # pragma: no cover - defensive
        return None


def _policy() -> Any:
    """dict policy, None (no policy file), or INVALID (present but untrustworthy)."""
    home = _home()
    if home is None:
        return None
    path = home / POLICY_FILE
    try:
        mtime = path.stat().st_mtime
    except FileNotFoundError:
        return None
    except OSError as exc:
        logger.warning("forge-permissions: cannot stat %s: %s", path, exc)
        return INVALID
    key = str(path)
    hit = _cache.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)
        if not isinstance(data, dict):
            raise ValueError("policy is not a JSON object")
        if "guard" in data and not isinstance(data["guard"], bool):
            raise ValueError("'guard' is not a boolean")
        if "base_fence" in data and not isinstance(data["base_fence"], bool):
            raise ValueError("'base_fence' is not a boolean")
        if "deny_tools" in data and not (isinstance(data["deny_tools"], list)
                                         and all(isinstance(t, str) for t in data["deny_tools"])):
            raise ValueError("'deny_tools' is not a list of strings")
    except Exception as exc:
        logger.warning("forge-permissions: invalid %s: %s", path, exc)
        data = INVALID
    _cache[key] = (mtime, data)
    return data


def _shell_decision(rule: Any, command: str) -> str:
    if isinstance(rule, str):
        return rule
    if isinstance(rule, dict):
        decision = "allow"
        cmd = " ".join((command or "").split())
        for pattern, action in rule.items():
            if fnmatch.fnmatchcase(cmd, pattern):
                decision = action
        return decision
    return "allow"


def _directive(decision: str, agent: str, what: str) -> dict[str, Any] | None:
    if decision == "deny":
        return {"action": "block",
                "message": f"[forge-permissions] {agent}: {what} is denied for this agent. "
                           "Return what you found / a blocker to the coordinator instead."}
    if decision == "ask":
        return {"action": "approve",
                "message": f"[forge-permissions] {agent} wants: {what}",
                "rule_key": f"forge-permissions:{agent}:{what[:80]}"}
    return None


def _sends_process_input(args: Any) -> bool:
    """True when a process call sends stdin text (``data`` set and the action is not poll/kill/...)."""
    if not isinstance(args, dict):
        return False
    data = args.get("data")
    if not (data.strip() if isinstance(data, str) else data):
        return False
    return str(args.get("action") or "").lower() not in _PROCESS_NO_INPUT


def _blocks_when_broken(tool_name: Any, args: Any = None) -> bool:
    if not isinstance(tool_name, str):
        return False
    if tool_name in EDIT_TOOLS or tool_name in SHELL_TOOLS:
        return True
    return tool_name in GUARD_ONLY_TOOLS and _sends_process_input(args)


def _profile_name() -> str:
    try:
        home = _home()
        return home.name if home is not None else "agent"
    except Exception:
        return "agent"


def _fence_message(agent: str, hit: Any, guard: Any) -> str:
    kind, detail = hit
    if kind == guard.BASE_FENCE_NO_WORKDIR:
        return (f"[forge-permissions] {agent}: base-checkout fence: chạy lại đúng lệnh với "
                "workdir=<đường dẫn tuyệt đối worktree của bạn>")
    if kind == guard.BASE_FENCE_RERUN:
        return (f"[forge-permissions] {agent}: base-checkout fence: chạy lại với workdir=<đường dẫn tuyệt đối "
                f"worktree của bạn> và chạy git đứng riêng ({detail})")
    return (f"[forge-permissions] {agent}: base-checkout fence: {detail}. "
            "Không thử cách vòng; trả blocker bắt đầu bằng guard: cho Forge")


def _evaluate(tool_name: str, args: Any, task_id: Any, policy: dict[str, Any]):
    agent = str(policy.get("agent") or "agent")
    args = args if isinstance(args, dict) else {}

    if tool_name in (policy.get("deny_tools") or []):
        return {"action": "block",
                "message": f"[forge-permissions] {agent}: {tool_name} is disabled for this agent; "
                           "use terminal (heredoc) or write_file."}

    if tool_name.startswith("mcp_"):
        allowed = policy.get("mcp")
        known = policy.get("mcp_known") or []
        if isinstance(allowed, list):
            server = next((s for s in sorted(known, key=len, reverse=True)
                           if tool_name.startswith(f"mcp_{s.replace('-', '_')}_")), None)
            if server is not None and server not in allowed:
                return {"action": "block",
                        "message": f"[forge-permissions] {agent}: MCP server '{server}' is not in this "
                                   f"agent's toolset ({', '.join(allowed) or 'none'})."}
        return None

    directive = None
    if tool_name in EDIT_TOOLS:
        directive = _directive(str(policy.get("edit", "allow")), agent, f"edit via {tool_name}")
    elif tool_name in SHELL_TOOLS:
        rule = policy.get("shell", "allow")
        if tool_name == "terminal":
            command = str(args.get("command") or "")
            directive = _directive(_shell_decision(rule, command), agent, f"shell `{command[:200]}`")
        else:
            # process / execute_code have no single command to glob: they follow the "*" fallback.
            fallback = rule if isinstance(rule, str) else rule.get("*", "allow") if isinstance(rule, dict) else "allow"
            directive = _directive(str(fallback), agent, tool_name)
    elif tool_name not in GUARD_ONLY_TOOLS:
        return None

    if directive is not None and directive.get("action") == "block":
        return directive
    if policy.get("base_fence") is True and tool_name in _FENCE_TOOLS and (
            tool_name == "terminal" or _sends_process_input(args)):
        guard = _load_guard()
        hit = guard.check_base_fence(tool_name, args, str(task_id or ""))
        if hit is not None:
            return {"action": "block", "message": _fence_message(agent, hit, guard)}
    if policy.get("guard") is True:
        hit = _load_guard().check(tool_name, args, str(task_id or ""))
        if hit is not None:
            rule_name, detail = hit
            return {"action": "block",
                    "message": f"[forge-permissions] {agent}: {rule_name} blocked {detail}. "
                               "If the brief requires this, return a blocker to Forge."}
    return directive


def _pre_tool_call(tool_name: str = "", args: dict | None = None, task_id: str = "", **_: Any):
    try:
        policy = _policy()
        if policy is INVALID:
            if not _blocks_when_broken(tool_name, args):
                return None
            return {"action": "block",
                    "message": f"[forge-permissions] {_profile_name()}: forge-permissions.json unreadable; "
                               f"recover: {RECOVER}"}
        if not policy:
            return None
        return _evaluate(str(tool_name), args, task_id, policy)
    except Exception as exc:  # Hermes would RUN the tool if this escaped
        if not _blocks_when_broken(tool_name, args):
            return None
        try:
            logger.warning("forge-permissions: hook failed: %s: %s", type(exc).__name__, exc)
        except Exception:
            pass
        return {"action": "block",
                "message": f"[forge-permissions] hook error ({type(exc).__name__}); edit/shell blocked "
                           f"fail-closed. recover: {RECOVER}"}


def register(ctx) -> None:
    ctx.register_hook("pre_tool_call", _pre_tool_call)
