#!/usr/bin/env python3
"""Forward safe Hermes lifecycle events to the local AgentPet CLI.

This script is called by Hermes shell hooks. It must never block or alter a
Hermes run: malformed input, a missing AgentPet installation, or a subprocess
failure all result in a silent JSON no-op and a zero exit code.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Optional

AGENTPET_EXE = Path(r"E:\agentpet\agentpet.exe")
MAX_TOOL_NAME = 64

_FIXED_EVENTS = {
    "on_session_start": ("registered", "Hermes session started"),
    "pre_llm_call": ("working", "Thinking…"),
    "pre_approval_request": ("waiting", "Approval needed"),
    "post_approval_response": ("working", "Continuing…"),
    "post_llm_call": ("done", "Response complete"),
}
_TOOL_EVENTS = {"pre_tool_call", "post_tool_call"}
_SAFE_TOOL_NAME = re.compile(r"[A-Za-z0-9_-]+")


def safe_tool_name(value: object) -> str:
    """Return a short, non-sensitive display token for an arbitrary tool name."""
    match = _SAFE_TOOL_NAME.search(str(value or ""))
    return (match.group(0) if match else "tool")[:MAX_TOOL_NAME]


def map_event(payload: Mapping[str, Any]) -> Optional[tuple[str, str]]:
    """Map one official Hermes hook payload to an AgentPet state and message."""
    event = str(payload.get("hook_event_name") or "")
    if event in _FIXED_EVENTS:
        return _FIXED_EVENTS[event]
    if event in _TOOL_EVENTS:
        return "working", f"Using {safe_tool_name(payload.get('tool_name'))}"
    return None


def build_command(payload: Mapping[str, Any], executable: Path = AGENTPET_EXE) -> Optional[list[str]]:
    """Build an argument vector; never use a shell or forward raw conversation data."""
    mapped = map_event(payload)
    session_id = str(payload.get("session_id") or "").strip()
    if not mapped or not session_id:
        return None

    state, message = mapped
    project = str(payload.get("cwd") or "").strip()
    command = [
        str(executable),
        "hook",
        "--agent",
        "hermes",
        "--event",
        state,
        "--session",
        session_id,
    ]
    if project:
        command.extend(["--project", project])
    if message:
        command.extend(["--message", message])
    return command


def forward(payload: Mapping[str, Any], executable: Path = AGENTPET_EXE) -> None:
    command = build_command(payload, executable)
    if not command or not executable.is_file():
        return
    try:
        subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError, TypeError):
        payload = {}
    if isinstance(payload, dict):
        forward(payload)
    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
