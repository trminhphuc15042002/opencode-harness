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
     "mcp_known": ["codegraph", ...]}    # every harness MCP server (others pass through)

Shell dict semantics follow OpenCode: the LAST matching glob wins, ``*`` is the
fallback.
"""

from __future__ import annotations

import fnmatch
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

POLICY_FILE = "forge-permissions.json"
# skill_manage is deliberately NOT an edit tool: it only writes into skills.create_dir
# (E:/config_harmess/skills/hermes-learned), which every agent is allowed to improve.
EDIT_TOOLS = {"write_file", "patch"}
SHELL_TOOLS = {"terminal", "process", "execute_code"}

_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}


def _home() -> Path | None:
    try:
        from hermes_constants import get_hermes_home
        return Path(get_hermes_home())
    except Exception:  # pragma: no cover - defensive
        return None


def _policy() -> dict[str, Any] | None:
    home = _home()
    if home is None:
        return None
    path = home / POLICY_FILE
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    key = str(path)
    hit = _cache.get(key)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("forge-permissions: cannot read %s: %s", path, exc)
        data = None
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


def _pre_tool_call(tool_name: str = "", args: dict | None = None, **_: Any):
    policy = _policy()
    if not policy:
        return None
    agent = str(policy.get("agent") or "agent")
    args = args if isinstance(args, dict) else {}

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
    if tool_name in EDIT_TOOLS:
        return _directive(str(policy.get("edit", "allow")), agent, f"edit via {tool_name}")

    if tool_name in SHELL_TOOLS:
        rule = policy.get("shell", "allow")
        if tool_name == "terminal":
            command = str(args.get("command") or "")
            return _directive(_shell_decision(rule, command), agent, f"shell `{command[:200]}`")
        # process / execute_code have no single command to glob: they follow the "*" fallback.
        fallback = rule if isinstance(rule, str) else rule.get("*", "allow") if isinstance(rule, dict) else "allow"
        return _directive(str(fallback), agent, tool_name)
    return None


def register(ctx) -> None:
    ctx.register_hook("pre_tool_call", _pre_tool_call)
