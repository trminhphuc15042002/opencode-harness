#!/usr/bin/env python3
"""Durable ticket worktree creation (stdlib).

One ticket/PR maps to one persistent named Git worktree + branch.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Callable, Mapping, MutableMapping, Optional, Sequence

GitRunner = Callable[..., str]

TICKET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")

# Ticket prefix -> branch types, for projects whose branches are `<type>/<TICKET>-<slug>`
# (NACC: nexora-accounting, docs/conventions.md). Other projects keep `ticket/<ticket>-<slug>`.
BRANCH_TYPES = {"NACC": ("feat", "fix", "docs", "chore")}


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


def copy_ignored_env_files(repo: Path, dest: Path, *, git_runner: Optional[GitRunner] = None) -> list[str]:
    """Copy root `.env` / `.env.*` files from the base checkout that git ignores in the new worktree.

    A new worktree has no untracked files, so the app cannot build or run there
    until its env file is present. Only ignored files are copied (a file git
    would track must not be duplicated silently), `.env.example` is skipped, an
    existing file in the worktree is never overwritten, and contents are never
    printed: only the names are returned.
    """
    git = git_runner or _default_git
    copied: list[str] = []
    for src in sorted(Path(repo).iterdir()):
        name = src.name
        if not src.is_file() or name == ".env.example" or not (name == ".env" or name.startswith(".env.")):
            continue
        # Ask the new worktree: its branch's .gitignore decides whether the copy could be staged there.
        try:
            git("check-ignore", "-q", name, cwd=dest)
        except TicketSessionError:
            continue
        target = Path(dest) / name
        if target.exists():
            continue
        shutil.copy2(src, target)
        copied.append(name)
    return copied


def slug(title: str) -> str:
    # Drop diacritics first so Vietnamese titles keep their letters ("đối" -> "doi").
    ascii_title = unicodedata.normalize("NFKD", title.lower().replace("đ", "d"))
    ascii_title = "".join(ch for ch in ascii_title if not unicodedata.combining(ch))
    return (re.sub(r"[^a-z0-9]+", "-", ascii_title).strip("-") or "task")[:64]


def branch_name(ticket: str, title: str, branch_type: Optional[str] = None) -> str:
    prefix = ticket.split("-", 1)[0].upper()
    types = BRANCH_TYPES.get(prefix)
    if types is None:
        if branch_type:
            raise TicketSessionError(f"--type is not used for {prefix} tickets")
        return f"ticket/{ticket.lower()}-{slug(title)}"
    if branch_type not in types:
        raise TicketSessionError(
            f"{prefix} branches are named <type>/{ticket.upper()}-<slug>; pass --type {'|'.join(types)}"
        )
    return f"{branch_type}/{ticket.upper()}-{slug(title)}"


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
    git_runner: Optional[GitRunner] = None,
    branch_type: Optional[str] = None,
) -> MutableMapping[str, object]:
    """Create a persistent ticket worktree."""
    git = git_runner or _default_git
    repo = Path(repo).resolve()
    if not (repo / ".git").exists():
        raise TicketSessionError(f"not git repo: {repo}")
    if not TICKET_RE.fullmatch(ticket):
        raise TicketSessionError("ticket must look like APP-123")
    branch = branch_name(ticket, title, branch_type)
    porcelain = git("status", "--porcelain", cwd=repo)
    if porcelain and not allow_dirty:
        raise TicketSessionError("base checkout dirty; commit/stash or use --allow-dirty")

    base_name = infer_base(repo, git_runner=git, base=base)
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
        "dry_run": bool(dry_run),
        "created": False,
        "env_copied": [],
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
    result["env_copied"] = copy_ignored_env_files(repo, dest, git_runner=git)
    result["session_cwd"] = str(dest.resolve())
    result["worktree"] = str(dest.resolve())
    result["created"] = True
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
        f"DRY_RUN={'yes' if meta.get('dry_run') else 'no'}",
        f"CREATED={'yes' if meta.get('created') else 'no'}",
        f"ENV_COPIED={','.join(meta.get('env_copied') or [])}",
    ]
    return "\n".join(lines)


def build_arg_parser():
    import argparse

    p = argparse.ArgumentParser(
        description=(
            "Create one safe, durable ticket-specific Git worktree."
        )
    )
    p.add_argument("--repo", required=True)
    p.add_argument("--ticket", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--type", help="branch type, required for NACC tickets: feat, fix, docs or chore")
    p.add_argument("--base")
    p.add_argument("--root", default=r"E:\worktrees")
    p.add_argument("--allow-dirty", action="store_true")
    p.add_argument("--dry-run", action="store_true")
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
            branch_type=a.type,
        )
    except TicketSessionError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(format_session_metadata(meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
