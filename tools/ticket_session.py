#!/usr/bin/env python3
"""Durable ticket worktree + optional Hermes Project session binding (stdlib).

One repository may be a Hermes Project. One ticket/PR maps to one persistent
named Git worktree + branch. Multiple Hermes chat sessions may share that
worktree CWD. Native `hermes -w` is intentionally not used for ticket lifecycle.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Mapping, MutableMapping, Optional, Sequence

HermesRunner = Callable[[Sequence[str]], str]
GitRunner = Callable[..., str]

TICKET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")


class TicketSessionError(Exception):
    """User-facing / CLI-facing error for ticket session worktree flow."""


def _default_git(*args: str, cwd: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=str(cwd),
            text=True,
            stderr=subprocess.STDOUT,
        ).strip()
    except subprocess.CalledProcessError as exc:
        out = (exc.output or "").strip()
        raise TicketSessionError(out or str(exc)) from exc


def _default_hermes(args: Sequence[str]) -> str:
    try:
        return subprocess.check_output(
            ["hermes", *args],
            text=True,
            stderr=subprocess.STDOUT,
        ).strip()
    except FileNotFoundError as exc:
        raise TicketSessionError("hermes CLI not found on PATH") from exc
    except subprocess.CalledProcessError as exc:
        out = (exc.output or "").strip()
        raise TicketSessionError(out or f"hermes failed: {args}") from exc


def slug(title: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "task")[:64]


def ensure_local_forge_ignore(
    worktree: Path,
    *,
    git_runner: Optional[GitRunner] = None,
) -> Path:
    """Ensure `.forge/` is ignored locally before writing task metadata.

    Uses the worktree-local `info/exclude` path so application PRs are not
    forced to adopt a tracked .gitignore change.
    """
    git = git_runner or _default_git
    worktree = Path(worktree).resolve()
    exclude = Path(git("rev-parse", "--git-path", "info/exclude", cwd=worktree))
    if not exclude.is_absolute():
        # git may return a relative path from the worktree cwd
        exclude = (worktree / exclude).resolve()
    exclude.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    lines = existing.splitlines()
    marker = ".forge/"
    if marker not in lines and marker.rstrip("/") not in lines:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        with exclude.open("a", encoding="utf-8") as fh:
            fh.write(f"{prefix}# Forge local ticket/session metadata (never PR content)\n")
            fh.write(f"{marker}\n")
    return exclude


def write_task_metadata(
    worktree: Path,
    *,
    ticket: str,
    title: str,
    branch: str,
    base: str,
    git_runner: Optional[GitRunner] = None,
) -> Path:
    """Write `.forge/task.md` only after local ignore is in place."""
    ensure_local_forge_ignore(worktree, git_runner=git_runner)
    forge = Path(worktree) / ".forge"
    forge.mkdir(exist_ok=True)
    path = forge / "task.md"
    path.write_text(
        (
            f"# {ticket} — {title}\n\n"
            f"- Branch: `{branch}`\n"
            f"- Base: `{base}`\n"
            f"- Ticket URL: <add URL>\n"
        ),
        encoding="utf-8",
    )
    return path


def register_hermes_project_folder(
    *,
    project: str,
    worktree: Path,
    label: str,
    activate: bool = False,
    dry_run: bool = False,
    hermes_runner: Optional[HermesRunner] = None,
) -> MutableMapping[str, object]:
    """Register a durable ticket worktree folder on a Hermes Project.

    Activation is opt-in via ``activate=True`` only.
    """
    if not project or not str(project).strip():
        raise TicketSessionError("hermes project slug is required for registration")
    worktree = Path(worktree).resolve()
    runner = hermes_runner or _default_hermes
    meta: MutableMapping[str, object] = {
        "project": project,
        "worktree": str(worktree),
        "label": label,
        "activated": bool(activate),
        "dry_run": bool(dry_run),
        "commands": [
            ["project", "add-folder", project, str(worktree), "--label", label],
        ],
    }
    if activate:
        meta["commands"] = list(meta["commands"]) + [["project", "use", project]]  # type: ignore[operator]
    if dry_run:
        return meta
    for cmd in meta["commands"]:  # type: ignore[assignment]
        # Never pass hermes -w here — disposable session worktrees are out of scope.
        if cmd and cmd[0] == "-w":
            raise TicketSessionError("refusing native hermes -w for ticket sessions")
        runner(cmd)
    return meta


def infer_base(repo: Path, *, git_runner: Optional[GitRunner] = None, base: Optional[str] = None) -> str:
    git = git_runner or _default_git
    if base:
        return base
    try:
        ref = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD", cwd=repo)
        # origin/main -> main when possible
        if ref.startswith("origin/"):
            return ref.split("/", 1)[1]
        return ref
    except TicketSessionError:
        pass
    for candidate in ("main", "master"):
        try:
            git("rev-parse", "--verify", candidate, cwd=repo)
            return candidate
        except TicketSessionError:
            continue
    raise TicketSessionError("cannot infer base; pass --base")


def create_ticket_session_worktree(
    *,
    repo: Path,
    ticket: str,
    title: str,
    worktree_root: Path,
    base: Optional[str] = None,
    allow_dirty: bool = False,
    dry_run: bool = False,
    hermes_project: Optional[str] = None,
    activate_project: bool = False,
    hermes_runner: Optional[HermesRunner] = None,
    git_runner: Optional[GitRunner] = None,
) -> MutableMapping[str, object]:
    """Create a persistent ticket worktree and optional Hermes Project binding."""
    git = git_runner or _default_git
    repo = Path(repo).resolve()
    if not (repo / ".git").exists():
        raise TicketSessionError(f"not git repo: {repo}")
    if not TICKET_RE.fullmatch(ticket):
        raise TicketSessionError("ticket must look like APP-123")
    porcelain = git("status", "--porcelain", cwd=repo)
    if porcelain and not allow_dirty:
        raise TicketSessionError("base checkout dirty; commit/stash or use --allow-dirty")

    base_name = infer_base(repo, git_runner=git, base=base)
    branch = f"ticket/{ticket.lower()}-{slug(title)}"
    dest = Path(worktree_root) / repo.name / f"{ticket}-{slug(title)}"
    existing = git("worktree", "list", "--porcelain", cwd=repo)
    if dest.exists() or f"branch refs/heads/{branch}" in existing:
        raise TicketSessionError(f"branch/worktree exists: {branch} / {dest}")

    result: MutableMapping[str, object] = {
        "repository": str(repo),
        "base": base_name,
        "branch": branch,
        "worktree": str(dest),
        "session_cwd": str(dest.resolve()) if not dry_run else str(dest),
        "ticket": ticket,
        "title": title,
        "project": hermes_project,
        "activated": bool(activate_project and hermes_project),
        "dry_run": bool(dry_run),
        "created": False,
    }

    if dry_run:
        # Normalize planned SESSION_CWD even when path does not exist yet.
        result["session_cwd"] = str(Path(dest))
        return result

    dest.parent.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", "-b", branch, str(dest), base_name, cwd=repo)
    write_task_metadata(
        dest,
        ticket=ticket,
        title=title,
        branch=branch,
        base=base_name,
        git_runner=git,
    )
    result["session_cwd"] = str(dest.resolve())
    result["worktree"] = str(dest.resolve())
    result["created"] = True

    if hermes_project:
        reg = register_hermes_project_folder(
            project=hermes_project,
            worktree=dest,
            label=ticket,
            activate=activate_project,
            dry_run=False,
            hermes_runner=hermes_runner,
        )
        result["project"] = reg["project"]
        result["activated"] = reg["activated"]

    return result


def format_session_metadata(meta: Mapping[str, object]) -> str:
    """Stable KEY=value block for agents and humans."""
    lines = [
        f"REPOSITORY={meta.get('repository', '')}",
        f"BASE={meta.get('base', '')}",
        f"BRANCH={meta.get('branch', '')}",
        f"WORKTREE={meta.get('worktree', '')}",
        f"SESSION_CWD={meta.get('session_cwd', meta.get('worktree', ''))}",
        f"TICKET={meta.get('ticket', '')}",
        f"PROJECT={meta.get('project') or ''}",
        f"ACTIVATED={'yes' if meta.get('activated') else 'no'}",
        f"DRY_RUN={'yes' if meta.get('dry_run') else 'no'}",
        f"CREATED={'yes' if meta.get('created') else 'no'}",
    ]
    return "\n".join(lines)


def build_arg_parser():
    import argparse

    p = argparse.ArgumentParser(
        description=(
            "Create one safe ticket-specific Git worktree and optionally register "
            "it on a Hermes Project (durable session CWD; not hermes -w)."
        )
    )
    p.add_argument("--repo", required=True)
    p.add_argument("--ticket", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--base")
    p.add_argument("--root", default=r"E:\worktrees")
    p.add_argument("--allow-dirty", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--hermes-project",
        default=None,
        help="Optional Hermes Project slug/id to register the worktree folder",
    )
    p.add_argument(
        "--activate-project",
        action="store_true",
        help="After add-folder, run hermes project use <project> (explicit opt-in)",
    )
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = build_arg_parser()
    a = p.parse_args(list(argv) if argv is not None else None)
    try:
        meta = create_ticket_session_worktree(
            repo=Path(a.repo),
            ticket=a.ticket,
            title=a.title,
            worktree_root=Path(a.root),
            base=a.base,
            allow_dirty=a.allow_dirty,
            dry_run=a.dry_run,
            hermes_project=a.hermes_project,
            activate_project=a.activate_project,
        )
    except TicketSessionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(format_session_metadata(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
