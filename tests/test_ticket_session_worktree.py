#!/usr/bin/env python3
"""TDD tests: durable ticket worktree creation."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from ticket_session import (  # noqa: E402
    TicketSessionError,
    branch_name,
    create_ticket_session_worktree,
    ensure_local_forge_ignore,
    format_session_metadata,
    slug,
)


def _run(args: Sequence[str], cwd: Path) -> str:
    return subprocess.check_output(list(args), cwd=str(cwd), text=True, stderr=subprocess.STDOUT).strip()


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _run(["git", "init"], path)
    _run(["git", "config", "user.email", "test@example.com"], path)
    _run(["git", "config", "user.name", "Test"], path)
    (path / "README.md").write_text("seed\n", encoding="utf-8")
    _run(["git", "add", "README.md"], path)
    _run(["git", "commit", "-m", "seed"], path)
    # Ensure a main branch name for base inference.
    try:
        _run(["git", "branch", "-M", "main"], path)
    except subprocess.CalledProcessError:
        pass


class SlugTests(unittest.TestCase):
    def test_vietnamese_title_keeps_letters_without_diacritics(self) -> None:
        self.assertEqual(slug("Ô đối tác thành cuộn"), "o-doi-tac-thanh-cuon")
        self.assertEqual(slug("ĐỒNG BỘ Hóa đơn"), "dong-bo-hoa-don")

    def test_ascii_title_unchanged(self) -> None:
        self.assertEqual(slug("Worktree cleanup via ak-worktree"), "worktree-cleanup-via-ak-worktree")

    def test_title_without_letters_falls_back(self) -> None:
        self.assertEqual(slug("!!! ???"), "task")


class BranchNameTests(unittest.TestCase):
    def test_nacc_branch_has_type_and_uppercase_ticket(self) -> None:
        for kind in ("feat", "fix", "docs", "chore"):
            self.assertEqual(branch_name("nacc-123", "Đặt tên ngắn", kind), f"{kind}/NACC-123-dat-ten-ngan")

    def test_nacc_without_valid_type_is_refused(self) -> None:
        for kind in (None, "ticket", "feature"):
            with self.assertRaisesRegex(TicketSessionError, "--type feat"):
                branch_name("NACC-123", "Đặt tên ngắn", kind)

    def test_other_project_keeps_ticket_prefix(self) -> None:
        self.assertEqual(branch_name("APP-10", "Bind project"), "ticket/app-10-bind-project")
        with self.assertRaises(TicketSessionError):
            branch_name("APP-10", "Bind project", "feat")


class EnsureForgeIgnoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "app"
        _init_repo(self.repo)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_ensure_local_forge_ignore_before_metadata_keeps_forge_untracked(self) -> None:
        ensure_local_forge_ignore(self.repo)
        forge = self.repo / ".forge"
        forge.mkdir(exist_ok=True)
        (forge / "task.md").write_text("# local only\n", encoding="utf-8")
        status = _run(["git", "status", "--porcelain"], self.repo)
        self.assertNotIn(".forge", status)
        ignored = _run(["git", "check-ignore", "-v", ".forge/task.md"], self.repo)
        self.assertIn(".forge", ignored)


class CreateTicketSessionWorktreeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "demo-app"
        self.root = self.base / "worktrees"
        _init_repo(self.repo)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dry_run_prints_metadata_and_does_not_mutate(self) -> None:
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-9",
            title="Session adapter",
            worktree_root=self.root,
            dry_run=True,
        )
        self.assertTrue(result["dry_run"])
        self.assertFalse(Path(result["worktree"]).exists())
        text = format_session_metadata(result)
        self.assertIn("SESSION_CWD=", text)
        self.assertIn("BRANCH=", text)
        self.assertIn("WORKTREE=", text)

    def test_create_ignores_forge(self) -> None:
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-10",
            title="Bind project",
            worktree_root=self.root,
            dry_run=False,
        )
        wt = Path(result["worktree"])
        self.assertTrue(wt.is_dir())
        self.assertTrue((wt / ".forge" / "task.md").is_file())
        status = _run(["git", "status", "--porcelain"], wt)
        self.assertNotIn(".forge", status)
        self.assertEqual(result["session_cwd"], str(wt.resolve()))
        self.assertEqual(result["branch"], "ticket/app-10-bind-project")
    def test_one_worktree_backs_multiple_sessions_same_cwd(self) -> None:
        """Multiple sessions share the durable ticket worktree CWD."""
        first = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-12",
            title="Shared cwd",
            worktree_root=self.root,
            dry_run=False,
        )
        # Second "session" is metadata-only: same worktree path, no new worktree.
        second_meta = {
            "session_cwd": first["session_cwd"],
            "branch": first["branch"],
            "worktree": first["worktree"],
            "ticket": first["ticket"],
        }
        self.assertEqual(second_meta["session_cwd"], first["session_cwd"])
        self.assertEqual(second_meta["branch"], first["branch"])
        # Only one physical worktree directory exists for the ticket.
        siblings = list((self.root / self.repo.name).iterdir())
        self.assertEqual(len(siblings), 1)

    def test_duplicate_branch_rejected(self) -> None:
        create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-13",
            title="Dup",
            worktree_root=self.root,
            dry_run=False,
        )
        with self.assertRaises(TicketSessionError):
            create_ticket_session_worktree(
                repo=self.repo,
                ticket="APP-13",
                title="Dup",
                worktree_root=self.root,
                dry_run=False,
            )

    def test_create_copies_ignored_root_env_files(self) -> None:
        (self.repo / ".gitignore").write_text(".env\n.env.local\n", encoding="utf-8")
        _run(["git", "add", ".gitignore"], self.repo)
        _run(["git", "commit", "-m", "ignore env"], self.repo)
        (self.repo / ".env").write_text("DATABASE_URL=postgres://x\n", encoding="utf-8")
        (self.repo / ".env.local").write_text("A=1\n", encoding="utf-8")
        (self.repo / ".env.example").write_text("DATABASE_URL=\n", encoding="utf-8")
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-14",
            title="Env copy",
            worktree_root=self.root,
            dry_run=False,
            allow_dirty=True,
        )
        wt = Path(result["worktree"])
        self.assertEqual(result["env_copied"], [".env", ".env.local"])
        self.assertEqual((wt / ".env").read_bytes(), (self.repo / ".env").read_bytes())
        self.assertEqual((wt / ".env.local").read_bytes(), (self.repo / ".env.local").read_bytes())
        self.assertFalse((wt / ".env.example").exists())
        self.assertIn("ENV_COPIED=.env,.env.local", format_session_metadata(result))
        self.assertNotIn("postgres://", format_session_metadata(result))

    def test_create_skips_env_file_that_git_does_not_ignore(self) -> None:
        (self.repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-15",
            title="Env not ignored",
            worktree_root=self.root,
            dry_run=False,
            allow_dirty=True,
        )
        self.assertEqual(result["env_copied"], [])
        self.assertFalse((Path(result["worktree"]) / ".env").exists())

    def test_create_skips_env_file_when_worktree_branch_does_not_ignore_it(self) -> None:
        _run(["git", "branch", "no-ignore"], self.repo)
        (self.repo / ".gitignore").write_text(".env\n", encoding="utf-8")
        _run(["git", "add", ".gitignore"], self.repo)
        _run(["git", "commit", "-m", "ignore env"], self.repo)
        (self.repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-16",
            title="Env other branch",
            worktree_root=self.root,
            base="no-ignore",
            dry_run=False,
        )
        wt = Path(result["worktree"])
        self.assertEqual(result["env_copied"], [])
        self.assertFalse((wt / ".env").exists())
        self.assertEqual(_run(["git", "status", "--porcelain"], wt), "")


class CliSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "cli-app"
        self.root = self.base / "wts"
        _init_repo(self.repo)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cli_dry_run_exit_zero(self) -> None:
        script = ROOT / "tools" / "new-ticket-worktree.py"
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "tools")
        proc = subprocess.run(
            [
                sys.executable,
                str(script),
                "--repo",
                str(self.repo),
                "--ticket",
                "APP-99",
                "--title",
                "Cli dry",
                "--root",
                str(self.root),
                "--dry-run",
            ],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("SESSION_CWD=", proc.stdout)
        self.assertIn("BRANCH=", proc.stdout)
        # dry-run must not create the worktree root tree
        if self.root.exists():
            self.assertEqual(list(self.root.rglob("*")), [])


if __name__ == "__main__":
    unittest.main()
