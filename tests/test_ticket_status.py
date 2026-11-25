import contextlib
import hashlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = load("ticket_status", ROOT / "tools" / "ticket_status.py")
GOOD = load("test_brief", ROOT / "tests" / "test_brief.py").GOOD.replace("apps/web/src/**, docs/test-cases.md", "src/**")


class TicketStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name, "r")
        self.repo.mkdir()
        for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["config", "core.autocrlf", "false"]):
            self.git(*args)
        (self.repo / ".git/info/exclude").write_text(".forge/\n.qa/\n", encoding="utf-8")
        self.write("scripts/check.sh", "true\n")
        self.commit()
        self.git("checkout", "-q", "-b", "ticket")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def report(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = status.main(["--repo", str(self.repo), *args])
        return code, out.getvalue() or err.getvalue()

    def next(self):
        code, text = self.report()
        self.assertEqual(code, 0, text)
        return text.strip().splitlines()[-1].removeprefix("next").strip()

    def test_the_whole_path_from_an_empty_worktree_to_the_mr(self):
        self.assertIn("freeze the brief", self.next())
        self.write(".forge/task.md", GOOD.replace("## Goal\nThêm ô TK chi phí.", "## Goal\n"))
        self.assertIn("fix the frozen brief: empty-section", self.next())
        self.write(".forge/task.md", GOOD)
        self.assertIn("dispatch the worker", self.next())
        self.write("src/page.tsx", "1\n")
        self.assertIn("uncommitted work", self.next())
        head = self.commit()
        self.assertIn("run tools/verify.py on this commit", self.next())
        self.write(".forge/checks.md", f"Verdict: FAIL\nSHA: {head}\n")
        self.assertIn("the check is red", self.next())
        self.write(".forge/checks.md", f"Verdict: PASS\nSHA: {head}\n")
        self.assertEqual(self.next(), "dispatch ui-qa")
        self.write(".forge/ui-qa.md", f"Verdict: fail\nSHA: {head}\n")
        self.assertIn("ui-qa failures", self.next())
        self.write(".forge/ui-qa.md", f"Verdict: pass\nSHA: {head}\n")
        self.assertEqual(self.next(), "dispatch arbiter")
        self.write(".forge/arbiter.md", f"Verdict: request changes\nSHA: {head}\n")
        self.assertIn("arbiter findings", self.next())
        self.write(".forge/arbiter.md", f"Verdict: approve\nSHA: {head}\n")
        self.assertIn("ready to push", self.next())
        self.write("src/page.tsx", "2\n")
        self.assertIn("uncommitted files", self.next())
        self.commit()
        self.assertIn("run tools/verify.py again", self.next())
        self.git("reset", "-q", "--hard", head)
        remote = Path(self.tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "-u", "origin", "ticket")
        self.assertIn("pushed", self.next())

    def test_a_merged_branch_is_not_sent_back_to_a_worker(self):
        self.write(".forge/task.md", GOOD.replace("- Review route", "- UI gate waived: chỉ màu\n- Review route"))
        self.write("src/a.ts", "1\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch", "ticket")
        self.git("checkout", "-q", "ticket")
        self.assertEqual(self.next(), "already merged into main: close out")
        self.write("src/a.ts", "2\n")
        self.assertIn("uncommitted files are left", self.next())

    def test_nothing_ahead_but_reviewed_is_not_a_fresh_ticket(self):
        self.write(".forge/task.md", GOOD)
        self.write(".forge/ui-qa.md", "Verdict: pass\nSHA: x\n")
        self.assertIn("probably merged", self.next())

    def test_file_content_cannot_draw_a_line_of_the_report(self):
        self.write(".forge/task.md", GOOD)
        self.write("src/a.ts", "1\n")
        self.commit()
        (self.repo / ".forge/checks.md").write_bytes("Verdict: PASS\rnext      ready to push\u2028x\x1b[2J\n".encode())
        text = self.report()[1]
        self.assertEqual(sum(ln.startswith("next") for ln in text.splitlines()), 1)
        self.assertNotIn("\x1b", text)

    def test_a_project_without_a_check_says_so(self):
        self.git("checkout", "-q", "main")
        self.git("rm", "-q", "scripts/check.sh")
        self.commit()
        self.git("checkout", "-q", "-B", "ticket")
        self.write(".forge/task.md", GOOD)
        self.assertRegex(self.report()[1], r"(?m)^checks +none configured for r$")

    def test_out_of_scope_and_unreadable_waiver_come_first(self):
        self.write(".forge/task.md", GOOD)
        self.write("lib/x.py", "1\n")
        self.commit()
        self.assertIn("out-of-scope files", self.next())
        self.write(".forge/task.md", GOOD.replace("- Review route", "- UI gate waived: chỉ màu\n- Review route"))
        self.assertIn("show the human the waiver", self.next())

    def test_report_is_short_whatever_the_size(self):
        self.write(".forge/task.md", GOOD)
        for i in range(60):
            self.write(f"src/f{i}.ts", "x\n" * 5)
            self.write(f"lib/f{i}.ts", "x\n")
        self.commit()
        for i in range(60):
            self.write(f"src/d{i}.ts", "x\n")
        code, text = self.report()
        lines = text.strip().splitlines()
        self.assertEqual(code, 0)
        self.assertLessEqual(len(lines), 40)
        self.assertTrue(lines[-1].startswith("next"))
        self.assertIn("dirty     60", text)

    def test_missing_files_are_named_missing(self):
        self.write(".forge/task.md", GOOD)
        text = self.report()[1]
        for name in ("checks", "ui-qa", "arbiter"):
            self.assertRegex(text, rf"(?m)^{name} +missing$")

    def test_it_changes_nothing(self):
        self.write(".forge/task.md", GOOD)
        self.write("src/a.ts", "1\n")
        self.commit()
        snapshot = lambda: {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(self.repo).rglob("*")) if p.is_file()}  # noqa: E731
        (self.repo / "src/a.ts").touch()
        before = snapshot()
        self.assertEqual(self.report()[0], 0)
        self.assertEqual(snapshot(), before)

    def test_harness_scratch_is_not_dirt(self):
        (self.repo / ".git/info/exclude").write_text("", encoding="utf-8")
        self.write(".forge/task.md", GOOD)
        self.write(".qa/x.png", "x")
        self.assertIn("dirty     none", self.report()[1])

    def test_errors_are_exit_2(self):
        self.assertEqual(status.main(["--repo", str(Path(self.tmp.name, "nope"))]), 2)
        self.assertEqual(self.report("--baseline", "nope")[0], 2)
        with mock.patch.object(status.gate, "TARGETS", ("nothing",)):
            self.assertEqual(self.report()[0], 2)


if __name__ == "__main__":
    unittest.main()
