#!/usr/bin/env python3
"""Dispatch one bounded Grok worker with an explicit requested reasoning effort."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
import uuid
from typing import Callable, Sequence

from ticket_session import TicketSessionError, ensure_local_forge_ignore

MODEL = "grok-4.5"
PROVIDER = "xai-oauth"
ALLOWED_EFFORTS = frozenset({"low", "medium", "high"})
Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]


class DispatchError(ValueError):
    """A preflight failure that must not invoke a worker."""


@dataclass(frozen=True)
class DispatchResult:
    succeeded: bool
    exit_code: int
    stdout: str
    evidence_path: Path


def validate_effort(effort: str) -> str:
    if effort not in ALLOWED_EFFORTS:
        raise DispatchError("effort must be exactly one of: low, medium, high")
    return effort


def build_argv(prompt: str, effort: str) -> list[str]:
    validate_effort(effort)
    return [
        "hermes", "--model", MODEL, "--provider", PROVIDER,
        "--reasoning", effort, "--ignore-user-config", "--oneshot", prompt,
    ]


def _git(worktree: Path, *args: str) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=worktree, text=True).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise DispatchError("ticket worktree git preflight failed") from exc


def _git_path(worktree: Path, *args: str) -> Path:
    value = Path(_git(worktree, *args))
    return value.resolve() if value.is_absolute() else (worktree / value).resolve()


def validate_ticket_worktree(ticket: str, worktree: Path) -> tuple[Path, str]:
    resolved = worktree.resolve()
    if not resolved.is_dir():
        raise DispatchError("worktree does not exist")
    top_level = _git_path(resolved, "rev-parse", "--show-toplevel")
    if top_level != resolved:
        raise DispatchError("worktree must be the git top level")
    git_dir = _git_path(resolved, "rev-parse", "--absolute-git-dir")
    common_dir = _git_path(resolved, "rev-parse", "--git-common-dir")
    if git_dir == common_dir:
        raise DispatchError("worktree must be a linked git worktree, not a base checkout")
    registered = False
    for line in _git(resolved, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree ") and Path(line.removeprefix("worktree ")).resolve() == resolved:
            registered = True
            break
    if not registered:
        raise DispatchError("worktree is not registered as a linked git worktree")
    branch = _git(resolved, "branch", "--show-current")
    if not branch.startswith(f"ticket/{ticket.lower()}-"):
        raise DispatchError("worktree branch does not match ticket")
    return resolved, branch


def default_runner(argv: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(list(argv), cwd=cwd, shell=False, text=True, capture_output=True, check=False)


def _redacted_argv(effort: str) -> list[str]:
    return build_argv("<redacted>", effort)


def _write_evidence(worktree: Path, ticket: str, branch: str, effort: str, exit_code: int) -> Path:
    evidence_dir = worktree / ".forge" / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    path = evidence_dir / f"grok-dispatch-{uuid.uuid4().hex}.json"
    payload = {
        "schema_version": 1,
        "ticket": ticket,
        "worktree": str(worktree),
        "branch": branch,
        "model": MODEL,
        "provider": PROVIDER,
        "reasoning": effort,
        "argv": _redacted_argv(effort),
        "exit_code": exit_code,
        "status": "succeeded" if exit_code == 0 else "runner_failed",
    }
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


def dispatch(ticket: str, worktree: Path, effort: str, prompt: str, *, runner: Runner = default_runner) -> DispatchResult:
    validate_effort(effort)
    resolved, branch = validate_ticket_worktree(ticket, Path(worktree))
    try:
        ensure_local_forge_ignore(resolved)
    except TicketSessionError as exc:
        raise DispatchError("could not guarantee local .forge ignore") from exc
    completed = runner(build_argv(prompt, effort), resolved)
    exit_code = int(completed.returncode)
    evidence_path = _write_evidence(resolved, ticket, branch, effort, exit_code)
    return DispatchResult(exit_code == 0, exit_code, completed.stdout or "", evidence_path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch one explicit-effort Grok worker in a ticket worktree.")
    parser.add_argument("--ticket", required=True)
    parser.add_argument("--worktree", required=True, type=Path)
    parser.add_argument("--effort", required=True, choices=sorted(ALLOWED_EFFORTS))
    parser.add_argument("--prompt", required=True)
    args = parser.parse_args(argv)
    try:
        result = dispatch(args.ticket, args.worktree, args.effort, args.prompt)
    except DispatchError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    print(f"EVIDENCE={result.evidence_path}")
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
