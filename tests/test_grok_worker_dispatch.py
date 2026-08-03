import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import grok_worker_dispatch as dispatch  # noqa: E402


class GrokWorkerDispatchTests(unittest.TestCase):
    def test_build_argv_only_allows_exact_efforts(self):
        for effort in ("low", "medium", "high"):
            with self.subTest(effort=effort):
                self.assertEqual(
                    dispatch.build_argv("private prompt", effort),
                    [
                        "hermes", "--model", "grok-4.5", "--provider", "xai-oauth",
                        "--reasoning", effort, "--ignore-user-config", "--oneshot", "private prompt",
                    ],
                )
        for effort in ("", "LOW", "minimal", "none", "xhigh", "max", "unknown"):
            with self.subTest(effort=effort):
                with self.assertRaises(dispatch.DispatchError):
                    dispatch.build_argv("private prompt", effort)

    def test_invalid_effort_does_not_run_or_write_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            worktree = Path(temp)
            calls = []
            with self.assertRaises(dispatch.DispatchError):
                dispatch.dispatch("TEST-9", worktree, "LOW", "prompt", runner=lambda *a: calls.append(a))
            self.assertEqual(calls, [])
            self.assertFalse((worktree / ".forge" / "evidence").exists())

    def test_standalone_ticket_branch_is_rejected_before_runner_or_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "standalone"
            repo.mkdir()
            git(repo, "init")
            git(repo, "config", "user.email", "test@example.invalid")
            git(repo, "config", "user.name", "Test")
            (repo / "README.md").write_text("test\n", encoding="utf-8")
            git(repo, "add", "README.md")
            git(repo, "commit", "-m", "base")
            git(repo, "checkout", "-b", "ticket/test-9-standalone")
            calls = []
            with self.assertRaises(dispatch.DispatchError):
                dispatch.dispatch("TEST-9", repo, "low", "prompt", runner=lambda *a: calls.append(a))
            self.assertEqual(calls, [])
            self.assertFalse((repo / ".forge").exists())

    def test_successful_fake_dispatch_uses_ticket_worktree_and_redacts_prompt(self):
        with temporary_ticket_worktree("TEST-9") as worktree:
            calls = []
            secret = "synthetic-secret-sentinel"

            def runner(argv, cwd):
                calls.append((argv, cwd))
                return subprocess.CompletedProcess(argv, 0, stdout="WORKER_SMOKE_OK", stderr=secret)

            result = dispatch.dispatch("TEST-9", worktree, "medium", secret, runner=runner)
            self.assertTrue(result.succeeded)
            self.assertEqual(result.stdout, "WORKER_SMOKE_OK")
            self.assertEqual(len(calls), 1)
            argv, cwd = calls[0]
            self.assertEqual(cwd, worktree.resolve())
            self.assertIn("--ignore-user-config", argv)
            self.assertNotIn("-w", argv)
            self.assertNotIn("--worktree", argv)
            self.assertEqual(argv[argv.index("--reasoning") + 1], "medium")
            record = json.loads(result.evidence_path.read_text(encoding="utf-8"))
            self.assertEqual(record["reasoning"], "medium")
            self.assertEqual(record["argv"][-1], "<redacted>")
            self.assertNotIn(secret, result.evidence_path.read_text(encoding="utf-8"))
            status = git(worktree, "status", "--porcelain")
            self.assertNotIn(".forge", status)

    def test_failed_runner_records_once_without_retry_or_output(self):
        with temporary_ticket_worktree("TEST-9") as worktree:
            calls = []
            secret = "synthetic-secret-sentinel"

            def runner(argv, cwd):
                calls.append((argv, cwd))
                return subprocess.CompletedProcess(argv, 17, stdout="private output", stderr=secret)

            result = dispatch.dispatch("TEST-9", worktree, "high", "private prompt", runner=runner)
            self.assertFalse(result.succeeded)
            self.assertEqual(result.exit_code, 17)
            self.assertEqual(len(calls), 1)
            record = json.loads(result.evidence_path.read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "runner_failed")
            text = result.evidence_path.read_text(encoding="utf-8")
            self.assertNotIn(secret, text)
            self.assertNotIn("private output", text)
            self.assertNotIn("private prompt", text)


def git(cwd, *args):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


class temporary_ticket_worktree:
    def __init__(self, ticket):
        self.ticket = ticket
        self.temp = None

    def __enter__(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        repo = root / "repo"
        repo.mkdir()
        git(repo, "init")
        git(repo, "config", "user.email", "test@example.invalid")
        git(repo, "config", "user.name", "Test")
        (repo / "README.md").write_text("test\n", encoding="utf-8")
        git(repo, "add", "README.md")
        git(repo, "commit", "-m", "base")
        worktree = root / "ticket-worktree"
        git(repo, "worktree", "add", "-b", "ticket/test-9-fake-dispatch", str(worktree))
        exclude = Path(git(worktree, "rev-parse", "--git-path", "info/exclude"))
        if not exclude.is_absolute():
            exclude = worktree / exclude
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(".forge/\n", encoding="utf-8")
        return worktree

    def __exit__(self, *_):
        self.temp.cleanup()


if __name__ == "__main__":
    unittest.main()
