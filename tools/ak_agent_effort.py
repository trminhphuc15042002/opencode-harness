#!/usr/bin/env python3
"""Keep a reasoning effort on the AgentKit agents in ~/.claude/agents without blocking kit updates.

AgentKit can pin an agent's model for Claude Code (`ak agents model set`) and re-applies it after every
update, but it has no effort setting for Claude Code. An `effort:` line written into an agent file makes
AgentKit treat the whole file as user-modified, and `ak update --global` then skips it, so the agent
stops receiving new prompt content. This tool adds and removes exactly that one line, byte for byte, so
the file returns to the content AgentKit recorded.

    python tools/ak_agent_effort.py check      # model and effort of each agent
    python tools/ak_agent_effort.py strip      # remove the effort lines (files become clean for AgentKit)
    python tools/ak_agent_effort.py apply      # write the effort lines from EFFORT
    python tools/ak_agent_effort.py update     # strip, `ak update --global ... --yes`, apply (apply runs even if the update fails)
    python tools/ak_agent_effort.py update --dry-run   # strip, preview the update, apply

Options: --agents-dir DIR (default ~/.claude/agents), --ak PATH (default `ak` on PATH).
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

# The effort each AgentKit agent runs at in Claude Code (approved table; models are pinned with `ak agents model set`).
EFFORT = {
    "planner": "medium", "code-reviewer": "medium", "debugger": "medium", "brainstormer": "medium",
    "ui-ux-designer": "medium", "fullstack-developer": "high", "researcher": "medium", "code-simplifier": "low",
    "docs-manager": "high", "project-manager": "low", "journal-writer": "low", "tester": "medium",
    "explore": "high", "git-manager": "low", "advisor": "medium", "kongming": "medium",
}
_FM = re.compile(rb"\A---\r?\n(.*?\r?\n)---", re.S)  # group keeps the newline before the closing ---
_EFFORT_LINE = re.compile(rb"\neffort: [a-z]+(?=\r?\n)")
_MODEL_LINE = re.compile(rb"^model:[^\n]*", re.M)  # ends just before "\n" (a CRLF file keeps its "\r" in the match)


def strip_bytes(data: bytes) -> bytes:
    """Remove the one effort line inside the frontmatter (the inverse of apply_bytes)."""
    m = _FM.match(data)
    if not m:
        return data
    fm = _EFFORT_LINE.sub(b"", m.group(1), count=1)
    return data[: m.start(1)] + fm + data[m.end(1):]


def apply_bytes(data: bytes, effort: str) -> bytes:
    """Insert "\\neffort: <x>" just before the newline that ends the model line.

    strip_bytes removes exactly those bytes, so strip(apply(x)) == x for LF and CRLF files alike."""
    data = strip_bytes(data)
    m = _FM.match(data)
    if not m:
        raise ValueError("no frontmatter")
    fm = m.group(1)
    mm = _MODEL_LINE.search(fm)
    if not mm:
        raise ValueError("no model line")
    new_fm = fm[: mm.end()] + b"\neffort: " + effort.encode() + fm[mm.end():]
    return data[: m.start(1)] + new_fm + data[m.end(1):]


def _files(agents_dir: Path) -> list[tuple[str, Path]]:
    return [(name, agents_dir / f"{name}.md") for name in EFFORT if (agents_dir / f"{name}.md").is_file()]


def strip(agents_dir: Path) -> int:
    for name, p in _files(agents_dir):
        data = p.read_bytes()
        new = strip_bytes(data)
        if new != data:
            p.write_bytes(new)
            print(f"stripped {name}")
    return 0


def apply(agents_dir: Path) -> int:
    for name, p in _files(agents_dir):
        data = p.read_bytes()
        new = apply_bytes(data, EFFORT[name])
        if new != data:
            p.write_bytes(new)
            print(f"effort {EFFORT[name]:6} {name}")
    return 0


def check(agents_dir: Path) -> int:
    bad = 0
    for name, p in _files(agents_dir):
        fm = _FM.match(p.read_bytes())
        text = fm.group(1).decode("utf-8", "replace") if fm else ""
        model = re.search(r"^model:\s*(\S+)", text, re.M)
        effort = re.search(r"^effort:\s*(\S+)", text, re.M)
        ok = effort and effort.group(1) == EFFORT[name]
        bad += not ok
        print(f"{name:20} model={model.group(1) if model else '-':8} effort={effort.group(1) if effort else '-':7}{'' if ok else '  <- differs from EFFORT'}")
    return 1 if bad else 0


def update(agents_dir: Path, ak: str, dry_run: bool) -> int:
    strip(agents_dir)
    cmd = [ak, "update", "--global", "--kits", "engineer", "--target", "claude-code", "--channel", "stable"]
    cmd += ["--dry-run"] if dry_run else ["--yes"]
    print("$", " ".join(cmd))
    try:
        code = subprocess.run(cmd).returncode
    finally:
        apply(agents_dir)
    print(f"ak update exit {code}; effort lines re-applied")
    return code


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=("check", "strip", "apply", "update"))
    ap.add_argument("--agents-dir", type=Path, default=Path.home() / ".claude" / "agents")
    ap.add_argument("--ak", default=shutil.which("ak") or str(Path.home() / "bin" / "ak.exe"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.action == "update":
        return update(a.agents_dir, a.ak, a.dry_run)
    return {"check": check, "strip": strip, "apply": apply}[a.action](a.agents_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
