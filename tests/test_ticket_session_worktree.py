#!/usr/bin/env python3
"""TDD tests: durable ticket worktree + optional Hermes Project registration."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List, Sequence

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from ticket_session import (  # noqa: E402
    TicketSessionError,
    create_ticket_session_worktree,
    ensure_local_forge_ignore,
    format_session_metadata,
    register_hermes_project_folder,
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


class FakeHermes:
    """Records hermes invocations; never touches real Hermes state."""

    def __init__(self) -> None:
        self.calls: List[List[str]] = []

    def __call__(self, args: Sequence[str]) -> str:
        cmd = list(args)
        self.calls.append(cmd)
        if cmd[:2] == ["project", "add-folder"]:
            return "ok-add-folder"
        if cmd[:2] == ["project", "use"]:
            return "ok-use"
        if cmd and cmd[0] == "-w":
            raise AssertionError("native hermes -w must not be used for ticket sessions")
        return "ok"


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


class RegisterHermesProjectTests(unittest.TestCase):
    def test_register_calls_add_folder_with_label(self) -> None:
        fake = FakeHermes()
        wt = Path(tempfile.mkdtemp()) / "wt"
        wt.mkdir()
        meta = register_hermes_project_folder(
            project="config-harmess",
            worktree=wt,
            label="HARNESS-1",
            activate=False,
            dry_run=False,
            hermes_runner=fake,
        )
        self.assertEqual(
            fake.calls,
            [["project", "add-folder", "config-harmess", str(wt.resolve()), "--label", "HARNESS-1"]],
        )
        self.assertEqual(meta["project"], "config-harmess")
        self.assertEqual(meta["activated"], False)

    def test_activate_only_with_explicit_flag(self) -> None:
        fake = FakeHermes()
        wt = Path(tempfile.mkdtemp()) / "wt"
        wt.mkdir()
        register_hermes_project_folder(
            project="p1",
            worktree=wt,
            label="T-1",
            activate=True,
            dry_run=False,
            hermes_runner=fake,
        )
        self.assertEqual(fake.calls[0][:2], ["project", "add-folder"])
        self.assertEqual(fake.calls[1], ["project", "use", "p1"])

    def test_without_activate_flag_does_not_call_use(self) -> None:
        fake = FakeHermes()
        wt = Path(tempfile.mkdtemp()) / "wt"
        wt.mkdir()
        register_hermes_project_folder(
            project="p1",
            worktree=wt,
            label="T-1",
            activate=False,
            dry_run=False,
            hermes_runner=fake,
        )
        self.assertEqual(len(fake.calls), 1)
        self.assertNotIn("use", fake.calls[0])

    def test_dry_run_register_does_not_call_hermes(self) -> None:
        fake = FakeHermes()
        wt = Path(tempfile.mkdtemp()) / "wt"
        wt.mkdir()
        meta = register_hermes_project_folder(
            project="p1",
            worktree=wt,
            label="T-1",
            activate=True,
            dry_run=True,
            hermes_runner=fake,
        )
        self.assertEqual(fake.calls, [])
        self.assertTrue(meta["dry_run"])


class CreateTicketSessionWorktreeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.repo = self.base / "demo-app"
        self.root = self.base / "worktrees"
        _init_repo(self.repo)
        self.fake = FakeHermes()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_dry_run_prints_metadata_and_does_not_mutate(self) -> None:
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-9",
            title="Session adapter",
            worktree_root=self.root,
            dry_run=True,
            hermes_project="demo",
            activate_project=True,
            hermes_runner=self.fake,
        )
        self.assertTrue(result["dry_run"])
        self.assertFalse(Path(result["worktree"]).exists())
        self.assertEqual(self.fake.calls, [])
        text = format_session_metadata(result)
        self.assertIn("SESSION_CWD=", text)
        self.assertIn("BRANCH=", text)
        self.assertIn("PROJECT=demo", text)
        self.assertIn("WORKTREE=", text)

    def test_create_registers_project_and_ignores_forge(self) -> None:
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-10",
            title="Bind hermes project",
            worktree_root=self.root,
            dry_run=False,
            hermes_project="demo-app",
            activate_project=False,
            hermes_runner=self.fake,
        )
        wt = Path(result["worktree"])
        self.assertTrue(wt.is_dir())
        self.assertTrue((wt / ".forge" / "task.md").is_file())
        status = _run(["git", "status", "--porcelain"], wt)
        self.assertNotIn(".forge", status)
        self.assertEqual(result["session_cwd"], str(wt.resolve()))
        self.assertEqual(result["branch"], "ticket/app-10-bind-hermes-project")
        self.assertEqual(result["project"], "demo-app")
        self.assertEqual(
            self.fake.calls,
            [
                [
                    "project",
                    "add-folder",
                    "demo-app",
                    str(wt.resolve()),
                    "--label",
                    "APP-10",
                ]
            ],
        )
        # Never use disposable hermes -w for ticket lifecycle.
        for call in self.fake.calls:
            self.assertNotIn("-w", call)

    def test_without_hermes_project_skips_registration(self) -> None:
        result = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-11",
            title="No project bind",
            worktree_root=self.root,
            dry_run=False,
            hermes_project=None,
            activate_project=False,
            hermes_runner=self.fake,
        )
        self.assertIsNone(result["project"])
        self.assertEqual(self.fake.calls, [])
        self.assertTrue(Path(result["worktree"]).is_dir())

    def test_one_worktree_backs_multiple_sessions_same_cwd(self) -> None:
        """Multiple Hermes sessions share the durable ticket worktree CWD."""
        first = create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-12",
            title="Shared cwd",
            worktree_root=self.root,
            dry_run=False,
            hermes_project=None,
            hermes_runner=self.fake,
        )
        # Second "session" is metadata-only: same worktree path, no new worktree.
        second_meta = {
            "session_cwd": first["session_cwd"],
            "branch": first["branch"],
            "project": first["project"],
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
            hermes_runner=self.fake,
        )
        with self.assertRaises(TicketSessionError):
            create_ticket_session_worktree(
                repo=self.repo,
                ticket="APP-13",
                title="Dup",
                worktree_root=self.root,
                dry_run=False,
                hermes_runner=self.fake,
            )

    def test_activate_flag_calls_project_use_after_add(self) -> None:
        create_ticket_session_worktree(
            repo=self.repo,
            ticket="APP-14",
            title="Activate",
            worktree_root=self.root,
            dry_run=False,
            hermes_project="demo",
            activate_project=True,
            hermes_runner=self.fake,
        )
        self.assertEqual(self.fake.calls[0][0:2], ["project", "add-folder"])
        self.assertEqual(self.fake.calls[1], ["project", "use", "demo"])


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
                "--hermes-project",
                "cli-proj",
            ],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("SESSION_CWD=", proc.stdout)
        self.assertIn("BRANCH=", proc.stdout)
        self.assertIn("PROJECT=cli-proj", proc.stdout)
        # dry-run must not create the worktree root tree
        if self.root.exists():
            self.assertEqual(list(self.root.rglob("*")), [])


if __name__ == "__main__":
    unittest.main()
