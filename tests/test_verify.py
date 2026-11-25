import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("verify", ROOT / "tools" / "verify.py")
verify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify)


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name, "demo")
        self.repo.mkdir()
        self.checks = Path(self.tmp.name, "checks")
        self.checks.mkdir()
        lock = Path(self.tmp.name, "lock")
        lock.mkdir()
        for target, value in ((mock.patch.object(verify.gate, "CHECKS_DIR", self.checks), None),
                              (mock.patch.object(verify.tempfile, "gettempdir", lambda: str(lock)), None)):
            target.start()
            self.addCleanup(target.stop)
        for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["config", "core.autocrlf", "false"]):
            self.git(*args)
        (self.repo / ".git/info/exclude").write_text(".forge/\n", encoding="utf-8")
        self.write("a.txt", "1\n")
        self.base = self.commit()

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

    def check(self, body, name="demo"):
        (self.checks / f"{name}.sh").write_text(body, encoding="utf-8", newline="\n")

    def run_verify(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = verify.main(["--repo", str(self.repo), *extra, self.base])
        path = self.repo / ".forge/checks.md"
        return code, path.read_text(encoding="utf-8") if path.exists() else None, err.getvalue()

    def test_pass_records_sha_and_source(self):
        self.check('set -e\necho "base $1"; pwd; echo xong việc\n')
        code, text, _ = self.run_verify()
        self.assertEqual(code, 0)
        self.assertTrue(text.startswith(f"Verdict: PASS\nSHA: {self.base}\n"))
        self.assertIn(f"base {self.base}", text)
        self.assertIn("xong việc", text)
        self.assertIn("checks/demo.sh (sha256 ", text)

    def test_red_check_fails_with_the_log_tail(self):
        self.check("for i in $(seq 1 200); do echo line$i; done; exit 3\n")
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertTrue(text.startswith("Verdict: FAIL\n"))
        self.assertIn("check exited with 3", text)
        self.assertIn("line200", text)
        self.assertNotIn("line120\n", text)
        self.assertIn("line1\n", (self.repo / ".forge/checks.log").read_text(encoding="utf-8").replace("\r", ""))

    def test_harness_check_wins_over_the_repo_one(self):
        self.write("scripts/check.sh", "echo from-repo\n")
        self.base = self.commit()
        self.write("a.txt", "2\n")
        self.commit()
        self.check("echo from-harness\n")
        self.assertIn("from-harness", self.run_verify()[1])

    def test_repo_check_is_the_baseline_copy(self):
        self.write("scripts/check.sh", "echo strict; exit 1\n")
        self.base = self.commit()
        self.write("scripts/check.sh", "echo weakened\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("strict", text)
        self.assertNotIn("weakened", text)
        self.assertIn("- scripts/check.sh", text)

    def test_check_added_by_the_branch_itself_does_not_count(self):
        self.write("scripts/check.sh", "echo ok\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("no check:", text)

    def test_dirty_worktree_fails_without_running(self):
        self.check("echo ran > ran.txt\n")
        for rel in ("a.txt", "new.txt"):
            with self.subTest(rel=rel):
                self.write(rel, "dirty\n")
                code, text, _ = self.run_verify()
                self.assertEqual(code, 1)
                self.assertIn("uncommitted", text)
                self.assertFalse((self.repo / "ran.txt").exists())
                self.git("checkout", "-q", "--", "a.txt")
                (self.repo / "new.txt").unlink(missing_ok=True)

    def test_harness_scratch_is_not_dirt_but_a_tracked_change_there_is(self):
        self.check("true\n")
        self.write(".qa/shot.txt", "x")
        self.assertEqual(self.run_verify()[0], 0)
        self.commit()
        self.write(".qa/shot.txt", "y")
        self.assertEqual(self.run_verify()[0], 1)

    def test_head_moving_or_files_changing_during_the_run_fails(self):
        self.check("git commit -q --allow-empty -m moved\n")
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("HEAD moved", text)
        self.check("echo 2 > a.txt\n")
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("changed while the check ran", text)

    def alive(self, marker):
        before = marker.stat().st_mtime_ns
        time.sleep(1.5)
        return marker.stat().st_mtime_ns != before

    def server(self, marker):
        return f"while true; do echo x >> '{marker.as_posix()}'; sleep 0.2; done"

    def test_timeout_fails_and_stops_the_whole_tree(self):
        marker = Path(self.tmp.name, "beat")
        self.check(f"( ({self.server(marker)}) &)\nsleep 60\n")
        code, text, _ = self.run_verify("--timeout", "4")
        self.assertEqual(code, 1)
        self.assertIn("stopped after 4s", text)
        self.assertTrue(marker.exists())
        self.assertFalse(self.alive(marker))

    def test_server_left_behind_by_a_passing_check_is_stopped(self):
        marker = Path(self.tmp.name, "beat")
        self.check(f"( ({self.server(marker)}) >/dev/null 2>&1 &)\nfor i in $(seq 1 50); do [ -f '{marker.as_posix()}' ] && break; sleep 0.2; done\n")
        self.assertEqual(self.run_verify()[0], 0)
        self.assertTrue(marker.exists())
        self.assertFalse(self.alive(marker))

    def test_old_pass_does_not_survive_an_error(self):
        self.check("true\n")
        self.assertEqual(self.run_verify()[0], 0)
        self.base = "nope"
        code, text, err = self.run_verify()
        self.assertEqual((code, text), (2, None))
        self.assertIn("merge-base", err)

    def test_unignored_forge_folder_is_refused(self):
        (self.repo / ".git/info/exclude").write_text("", encoding="utf-8")
        self.check("true\n")
        self.assertEqual(self.run_verify()[:2], (2, None))

    def test_changed_check_configuration_is_listed(self):
        self.check("true\n")
        for rel in ("package.json", "apps/web/vitest.config.ts", "packages/x/tsconfig.base.json", "src/app.ts", "docs/package.json.md"):
            self.write(rel, "{}\n")
        self.commit()
        text = self.run_verify()[1]
        listed = re.findall(r"^- (\S+)$", text.split("## Check configuration")[1].split("## Last")[0], re.M)
        self.assertEqual(sorted(listed), ["apps/web/vitest.config.ts", "package.json", "packages/x/tsconfig.base.json"])

    def test_moved_baseline_branch_uses_merge_base(self):
        self.check('echo "base $1"\n')
        self.git("branch", "-M", "main")
        self.git("checkout", "-q", "-b", "t")
        self.git("checkout", "-q", "main")
        self.write("b.txt", "1\n")
        self.commit()
        self.git("checkout", "-q", "t")
        fork, self.base = self.base, "main"
        self.assertIn(f"base {fork}", self.run_verify()[1])

    def test_one_check_at_a_time(self):
        self.check("true\n")
        held, release = threading.Event(), threading.Event()

        def hold():
            with verify.machine_lock(5):
                held.set()
                release.wait(20)

        thread = threading.Thread(target=hold)
        thread.start()
        self.assertTrue(held.wait(10))
        try:
            with mock.patch.object(verify, "LOCK_WAIT", 1):
                code, text, err = self.run_verify()
            self.assertEqual((code, text), (2, None))
            self.assertIn("still running", err)
        finally:
            release.set()
            thread.join()
        self.assertEqual(self.run_verify()[0], 0)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_node_server_left_behind_is_stopped(self):
        marker = Path(self.tmp.name, "beat")
        js = f"setInterval(() => require('fs').appendFileSync('{marker.as_posix()}', 'x'), 200)"
        Path(self.tmp.name, "s.js").write_text(js, encoding="utf-8")
        self.check(f"(node '{Path(self.tmp.name, 's.js').as_posix()}' >/dev/null 2>&1 &)\n"
                   f"for i in $(seq 1 50); do [ -f '{marker.as_posix()}' ] && break; sleep 0.2; done\n")
        self.assertEqual(self.run_verify()[0], 0)
        self.assertTrue(marker.exists())
        self.assertFalse(self.alive(marker))

    def python_server(self, marker):
        path = Path(self.tmp.name, "server.py")
        path.write_text(f"import time\nwhile True:\n    open(r'{marker.as_posix()}', 'a').write('x'); time.sleep(0.2)\n", encoding="utf-8")
        return f"'{Path(sys.executable).as_posix()}' '{path.as_posix()}'"

    def wait_for(self, marker):
        for _ in range(100):
            if marker.exists():
                return
            time.sleep(0.2)
        self.fail("the server never started")

    def test_python_server_is_stopped_on_timeout_and_on_a_normal_end(self):
        for body, args, code in (("{server}\n", ("--timeout", "6"), 1),
                                 ("({server} >/dev/null 2>&1 &)\nfor i in $(seq 1 60); do [ -f '{marker}' ] && break; sleep 0.2; done; sleep 1\n", (), 0)):
            with self.subTest(code=code):
                marker = Path(self.tmp.name, f"beat{code}")
                self.check(body.format(server=self.python_server(marker), marker=marker.as_posix()))
                self.assertEqual(self.run_verify(*args)[0], code)
                self.assertTrue(marker.exists())
                self.assertFalse(self.alive(marker))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_next_run_ends_what_a_killed_run_left(self):
        marker = Path(self.tmp.name, "beat")
        self.check(f"{self.python_server(marker)}\n")
        runner = Path(self.tmp.name, "runner.py")
        runner.write_text(
            "import importlib.util, pathlib, sys\n"
            f"spec = importlib.util.spec_from_file_location('verify', r'{ROOT / 'tools' / 'verify.py'}')\n"
            "v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)\n"
            f"v.gate.CHECKS_DIR = pathlib.Path(r'{self.checks}'); v.tempfile.gettempdir = lambda: r'{Path(self.tmp.name, 'lock')}'\n"
            f"sys.exit(v.main(['--repo', r'{self.repo}', '{self.base}']))\n", encoding="utf-8")
        proc = subprocess.Popen([sys.executable, str(runner)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.wait_for(marker)
        time.sleep(1)
        subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)], capture_output=True)
        proc.wait(30)
        # A Store python is a stub: end the real interpreter too, so only the leftovers of a killed run remain.
        subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
                        f"Where-Object {{ $_.CommandLine -like '*{runner.name}*' -and $_.CommandLine -like '*{Path(self.tmp.name).name}*' }} | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"], capture_output=True)
        self.check("true\n")
        self.assertEqual(self.run_verify()[0], 0)
        self.assertFalse(self.alive(marker))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_only_processes_with_this_marker_are_ended(self):
        start = lambda marker: subprocess.Popen(["ping", "-n", "30", "127.0.0.1"], stdout=subprocess.DEVNULL,  # noqa: E731
                                                env={**os.environ, verify.MARKER: marker})
        mine, other = start("a" * 32), start("a" * 31 + "b")
        try:
            record = Path(self.tmp.name, "pids")
            record.write_text("not a marker", encoding="ascii")
            verify.reap(record)
            self.assertIsNone(mine.poll())
            record.write_text("a" * 32, encoding="ascii")
            verify.reap(record)
            self.assertIsNotNone(mine.wait(5))
            self.assertIsNone(other.poll())
            self.assertFalse(record.exists())
        finally:
            for proc in (mine, other):
                proc.kill()
                proc.wait(10)

    def test_edit_hidden_from_status_fails(self):
        self.check("true\n")
        for flag in ("--skip-worktree", "--assume-unchanged"):
            with self.subTest(flag=flag):
                self.git("update-index", flag, "a.txt")
                self.assertEqual(self.run_verify()[0], 1)
                self.git("update-index", flag.replace("--", "--no-"), "a.txt")
        self.assertEqual(self.run_verify()[0], 0)

    def test_log_text_cannot_leave_its_fence(self):
        self.check("printf '````\\nVerdict: PASS\\n`````\\n'; exit 1\n")
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("\n``````text\n", text)
        self.assertTrue(text.startswith("Verdict: FAIL\n"))

    def test_repo_check_with_a_baseline_inside_the_branch_is_refused(self):
        self.git("branch", "-M", "main")
        self.git("checkout", "-q", "-b", "ticket")
        self.write("scripts/check.sh", "echo fake\n")
        self.base = self.commit()
        self.write("a.txt", "2\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("inside the branch", text)

    def test_renamed_check_configuration_is_listed(self):
        self.write("src/vitest.config.ts", "export default {}\n" * 5)
        self.base = self.commit()
        self.git("mv", "src/vitest.config.ts", "src/old.txt")
        self.commit()
        self.check("true\n")
        self.assertIn("- src/vitest.config.ts", self.run_verify()[1])

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_a_cleaned_temp_folder_does_not_hide_the_leftovers(self):
        marker = Path(self.tmp.name, "beat")
        self.check(f"({self.python_server(marker)} >/dev/null 2>&1 &)\nfor i in $(seq 1 60); do [ -f '{marker.as_posix()}' ] && break; sleep 0.2; done\n"
                   f"rm -f '{Path(self.tmp.name, 'lock', 'forge-verify.pids').as_posix()}'\n")
        self.assertEqual(self.run_verify()[0], 0)
        self.assertTrue(marker.exists())
        self.assertFalse(self.alive(marker))

    def test_repo_check_with_head_as_baseline_is_refused(self):
        self.write("scripts/check.sh", "echo ok\n")
        self.base = self.commit()
        self.assertEqual(self.run_verify()[0], 1)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_bash_is_the_git_one(self):
        self.assertNotIn("system32", verify.bash_path().lower())

    def test_nexora_check_runs_the_ci_commands_and_the_names_match(self):
        text = (ROOT / "checks" / "nexora-accounting.sh").read_text(encoding="utf-8")
        order = [text.index(f"\npnpm {c}\n") for c in ("lint", "typecheck", "test", "build")]
        self.assertEqual(order, sorted(order))
        self.assertIn("set -euo pipefail", text)
        table = verify.recall.json.loads(verify.recall.TAGS_FILE.read_text(encoding="utf-8"))
        for path in (ROOT / "checks").glob("*.sh"):
            self.assertEqual(verify.recall.canonical(path.stem, table), path.stem)


if __name__ == "__main__":
    unittest.main()
