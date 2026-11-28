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

    def code(self, count, tag="x", indent=""):
        return "".join(f"{indent}result_{tag}_{k} = compute_value({k}, '{tag}')\n" for k in range(count))

    def gated(self, reuse="n/a — no new code\n", gate_line="- Reuse gate: on\n"):
        """Freeze a brief in the worktree whose Mandate has the Reuse gate and whose `## Reuse` section is `reuse`."""
        self.write(".forge/task.md", f"# T\n\n## Mandate\n- Gate: v2\n{gate_line}\n## Reuse\n{reuse}\n## Goal\nx\n")

    def duplication(self, text):
        """The rows of each list in the `## Duplication` section: {'FAIL': [...], 'Advisory': [...], 'Cleared': [...]}."""
        section = text.split("\n## Duplication\n")[1].split("\n## Check configuration")[0]
        rows = {}
        for title, body in re.findall(r"### (\w+)[^\n]*\n(.*?)(?=### |\Z)", section, re.S):
            rows[title] = re.findall(r"^- (.+)$", body, re.M)
        return {k: [r for r in v if r != "none"] for k, v in rows.items()}

    def add_duplicate(self, count, original="src/lib.py", copy="src/new.py", tag="x"):
        self.write(original, "def keep():\n    return 1\n\n" + self.code(count, tag))
        self.base = self.commit()
        self.write(copy, "def other():\n    return 2\n\n" + self.code(count, tag))
        self.commit()

    def test_a_clean_diff_has_an_empty_duplication_section(self):
        self.check("true\n")
        self.write("src/lib.py", self.code(30, "lib"))
        self.base = self.commit()
        self.write("src/new.py", self.code(30, "new"))
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 0)
        self.assertEqual(self.duplication(text), {"FAIL": [], "Advisory": [], "Cleared": []})
        self.assertLess(text.index("## Reasons"), text.index("## Duplication"))
        self.assertLess(text.index("## Duplication"), text.index("## Check configuration"))

    def test_an_8_line_copy_is_advisory_and_does_not_change_the_verdict(self):
        self.check("true\n")
        self.gated()
        for count in (8, 11):
            with self.subTest(count=count):
                self.add_duplicate(count, f"src/lib{count}.py", f"src/new{count}.py", f"c{count}")
                code, text, _ = self.run_verify()
                self.assertEqual(code, 0)
                rows = self.duplication(text)
                self.assertEqual(rows["FAIL"], [])
                self.assertEqual(rows["Advisory"], [f"src/new{count}.py:4-{3 + count}  == src/lib{count}.py:4-{3 + count}  ({count} lines)"])

    def test_a_12_line_copy_from_the_baseline_fails_the_verdict(self):
        self.check("true\n")
        self.gated()
        self.add_duplicate(12)
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertTrue(text.startswith("Verdict: FAIL\n"))
        self.assertIn("- duplication: 1 run(s) of >= 12 lines", text)
        self.assertEqual(self.duplication(text)["FAIL"], ["src/new.py:4-15  == src/lib.py:4-15  (12 lines)"])

    def test_the_longest_run_is_reported_once_with_its_whole_length(self):
        self.check("true\n")
        self.gated()
        self.add_duplicate(30)
        rows = self.duplication(self.run_verify()[1])
        self.assertEqual(rows["FAIL"], ["src/new.py:4-33  == src/lib.py:4-33  (30 lines)"])

    def test_duplicate_ok_in_the_brief_clears_that_path_only_with_a_reason(self):
        self.check("true\n")
        self.gated()
        self.add_duplicate(12)
        self.write("src/other.py", self.code(12))
        self.commit()
        cases = (("duplicate-ok: src/new.py — vendored copy, upstream owns it\nduplicate-ok: src/other.py — same\n", 0, 2),
                 ("duplicate-ok: src/new.py — reason\n", 1, 1),
                 ("duplicate-ok: src/new.py\n", 1, 0),
                 ("<!-- duplicate-ok: src/new.py — reason -->\n", 1, 0),
                 ("```\nduplicate-ok: src/new.py — reason\n```\n", 1, 0))
        for line, expected, cleared in cases:
            with self.subTest(line=line):
                self.gated("| need | candidate | decision | reason |\n" + line)
                code, text, _ = self.run_verify()
                rows = self.duplication(text)
                self.assertEqual((code, len(rows["Cleared"])), (expected, cleared), text)
                self.assertEqual(len(rows["FAIL"]), 2 - cleared)

    def test_duplicate_ok_outside_the_reuse_section_does_not_count(self):
        self.check("true\n")
        self.gated()
        self.add_duplicate(12)
        self.write(".forge/task.md", "# T\n\n## Mandate\n- Reuse gate: on\n\n## Reuse\nn/a\n\n## Goal\nduplicate-ok: src/new.py — reason\n")
        self.assertEqual(self.run_verify()[0], 1)

    def test_duplicate_ok_is_read_from_the_reuse_section_and_not_from_reuse_candidates(self):
        def allowed(*sections):
            self.write(".forge/task.md", "# T\n\n## Mandate\n- Reuse gate: on\n\n" + "\n".join(sections) + "\n## Goal\nx\n")
            return verify.brief_reuse(str(self.repo))[1]

        ok = lambda path: f"duplicate-ok: {path} — reason\n"  # noqa: E731
        self.assertEqual(allowed(f"## Reuse candidates\n{ok('src/a.py')}", f"## Reuse\n{ok('src/b.py')}"), {"src/b.py"})
        self.assertEqual(allowed(f"## Reuse\n{ok('src/b.py')}", f"## Reuse candidates\n{ok('src/a.py')}"), {"src/b.py"})
        self.assertEqual(allowed(f"## Reuse candidates\n{ok('src/a.py')}"), set())
        self.assertEqual(allowed(f"## Reuse (from context-explorer)\n{ok('src/b.py')}"), {"src/b.py"})

    def test_without_the_reuse_gate_a_long_copy_is_only_advisory(self):
        self.check("true\n")
        self.add_duplicate(14)
        for name, setup in (("no brief", lambda: None), ("brief without the line", lambda: self.gated(gate_line=""))):
            with self.subTest(case=name):
                setup()
                code, text, _ = self.run_verify()
                rows = self.duplication(text)
                self.assertEqual((code, rows["FAIL"], len(rows["Advisory"])), (0, [], 1), text)
                self.assertIn("so every run is advisory", text)
        self.gated()
        code, text, _ = self.run_verify()
        self.assertEqual((code, len(self.duplication(text)["FAIL"])), (1, 1))

    def test_a_copy_inside_the_diff_across_files_is_found(self):
        self.check("true\n")
        self.gated()
        self.write("src/lib.py", self.code(3, "lib"))
        self.base = self.commit()
        self.write("src/a.py", self.code(12))
        self.write("src/b.ts", self.code(12))
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertEqual(self.duplication(text)["FAIL"], ["src/b.ts:1-12  == src/a.py:1-12  (12 lines)"])
        self.gated("duplicate-ok: src/b.ts — generated twin\n")
        self.assertEqual(self.run_verify()[0], 0)

    def test_a_copy_inside_one_new_file_is_found_but_a_repeating_pattern_is_not(self):
        self.check("true\n")
        self.gated()
        self.write("src/a.py", self.code(12) + "\n" + self.code(12))
        self.commit()
        self.assertEqual(self.run_verify()[0], 1)
        self.git("reset", "-q", "--hard", self.base)
        self.write("src/a.py", "x = [1, 2, 3, 4, 5, 6]\ny = [1, 2, 3, 4, 5, 6]\n" * 30)
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.duplication(text)["FAIL"]), (0, []))

    def test_markdown_lockfiles_generated_and_vendored_paths_are_ignored(self):
        self.check("true\n")
        self.write("docs/guide.md", self.code(30))
        self.write("README.md", self.code(30))
        self.write("package-lock.json", self.code(30))
        self.write("node_modules/dep/index.js", self.code(30))
        self.base = self.commit()
        self.write("docs/copy.md", self.code(30))
        self.write("src/dist/out.js", self.code(30))
        self.write("src/app.min.js", self.code(30))
        self.write("vendor/x.py", self.code(30))
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.duplication(text)), (0, {"FAIL": [], "Advisory": [], "Cleared": []}))

    def test_whitespace_comments_and_blank_lines_do_not_hide_a_copy(self):
        self.check("true\n")
        self.gated()
        self.write("src/lib.py", self.code(14))
        self.base = self.commit()
        spaced = "".join(f"\n# note {k}\n    {line.replace(' = ', '  =  ')}" for k, line in enumerate(self.code(14).splitlines(True)))
        self.write("src/new.py", spaced)
        self.commit()
        self.assertEqual(self.run_verify()[0], 1)

    def assert_copy_fails(self, original, copy, ext="py"):
        self.check("true\n")
        self.gated()
        self.write(f"src/lib.{ext}", original)
        self.base = self.commit()
        self.write(f"src/new.{ext}", copy)
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1, text)
        self.assertEqual(self.duplication(text)["FAIL"], [f"src/new.{ext}:1-12  == src/lib.{ext}:1-12  (12 lines)"])

    def lines(self, count=12):
        return self.code(count).splitlines()

    def test_a_copy_with_no_whitespace_is_still_a_copy(self):
        self.assert_copy_fails(self.code(12), "".join(line.replace(" ", "") + "\n" for line in self.lines()))

    def test_a_copy_with_a_trailing_hash_comment_added_is_still_a_copy(self):
        self.assert_copy_fails(self.code(12), "".join(f"{line}  # changed {k}\n" for k, line in enumerate(self.lines())))

    def test_a_copy_with_a_trailing_slash_comment_added_is_still_a_copy(self):
        self.assert_copy_fails(self.code(12), "".join(f"{line} // c{k}\n" for k, line in enumerate(self.lines())), "ts")

    def test_a_copy_with_inline_block_comments_is_still_a_copy(self):
        copy = [f"/* c */ {line}" if k % 3 == 0 else f"{line} /* d */" if k % 3 == 1 else line.replace(" = ", " = /*x*/ ") for k, line in enumerate(self.lines())]
        self.assert_copy_fails(self.code(12), "\n".join(copy) + "\n", "ts")

    def test_a_copy_whose_comments_changed_is_still_a_copy(self):
        old = "".join(f"{line}  # old {k}\n" for k, line in enumerate(self.lines()))
        self.assert_copy_fails(old, old.replace("# old", "# new, reworded"))

    def test_a_copy_with_a_hash_comment_glued_to_the_code_is_still_a_copy(self):
        self.assert_copy_fails(self.code(12), "".join(f"{line}#note {k}\n" for k, line in enumerate(self.lines())))

    def test_a_hash_outside_quotes_is_a_comment_in_python_ruby_and_powershell_but_not_in_shell_words(self):
        keys = lambda text, path: [k for _, k in verify.dup_lines(text.encode(), path)]  # noqa: E731
        for ext in ("py", "rb", "ps1"):
            self.assertEqual(keys("total = compute(1, 2)#note\n", f"a.{ext}"), ["total=compute(1,2)"])
        self.assertEqual(keys('print(f"{x:#x} {y!r}")#c\n', "a.py"), ['print(f"{x:#x}{y!r}")'])
        self.assertEqual(keys("mask = '#fff' + \"#000\"#c\n", "a.py"), ["mask='#fff'+\"#000\""])
        self.assertEqual(keys("cat file#name.txt $# ${#x}#c\n", "a.sh"), ["catfile#name.txt$#${#x}#c"])
        self.assertEqual(keys("cat file#name.txt $# ${#x} # c\n", "a.sh"), ["catfile#name.txt$#${#x}"])

    def test_a_lookalike_gate_line_still_enforces_the_gate(self):
        self.check("true\n")
        self.add_duplicate(12)
        for line in ("- Reuse gates: on\n", "- Reuse gate: off\n", "- reuse gate: on\n"):
            with self.subTest(line=line):
                self.gated(gate_line=line)
                code, text, _ = self.run_verify()
                self.assertEqual((code, len(self.duplication(text)["FAIL"])), (1, 1), text)

    def test_comment_markers_inside_quotes_and_hashes_that_are_not_comments_stay(self):
        keys = lambda text, path: [k for _, k in verify.dup_lines(text.encode(), path)]  # noqa: E731
        self.assertEqual(keys("url = 'http://a.com/x'  // tail\n", "a.ts"), ["url='http://a.com/x'"])
        self.assertEqual(keys('message = "a # b"  # tail\n', "a.py"), ['message="a#b"'])
        self.assertEqual(keys("color: #ff00aa;  /* c */\n", "a.css"), ["color:#ff00aa;"])
        self.assertEqual(keys("#field = compute(1, 2);\n", "a.ts"), ["#field=compute(1,2);"])
        self.assertEqual(keys("x = ${#items[@]} + 1000  # tail\n", "a.sh"), ["x=${#items[@]}+1000"])
        self.assertEqual(keys("SELECT name, price FROM items -- tail\n", "a.sql"), ["SELECTname,priceFROMitems"])
        self.assertEqual(keys("a = 1 /* open\nstill = 99999999\nend */ b = 2222222222\n", "a.ts"), ["b=2222222222"])
        self.assertEqual(keys("return a + b;\nx = 1\n", "a.ts"), ["returna+b;"])

    def test_short_lines_imports_and_braces_do_not_count(self):
        self.check("true\n")
        lines = "".join(f"import something{k} from 'package-{k}-name';\n}}\n" for k in range(40))
        self.write("src/a.ts", lines)
        self.base = self.commit()
        self.write("src/b.ts", lines)
        self.commit()
        self.assertEqual(self.run_verify()[0], 0)

    def test_moved_code_is_not_a_copy(self):
        self.check("true\n")
        self.gated()
        self.write("src/a.py", "def keep():\n    return 1\n\n" + self.code(14))
        self.base = self.commit()
        self.write("src/a.py", "def keep():\n    return 1\n")
        self.write("src/b.py", self.code(14))
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.duplication(text)["FAIL"]), (0, []))

    def test_binary_and_non_utf8_files_do_not_crash_the_measure(self):
        self.check("true\n")
        self.gated()
        (self.repo / "src").mkdir()
        (self.repo / "src/lib.py").write_bytes(b"\x00\x01\x02" * 100 + b"\n" + self.code(12).encode())
        (self.repo / "src/latin.py").write_bytes(self.code(12).replace("compute", "calcul\xe9").encode("latin-1"))
        self.base = self.commit()
        (self.repo / "src/new.py").write_bytes(b"\xff\xfe\x00\x00\n" * 50)
        (self.repo / "src/latin2.py").write_bytes(self.code(12).replace("compute", "calcul\xe9").encode("latin-1"))
        self.commit()
        code, text, _ = self.run_verify()
        self.assertNotIn("not measured", text)
        self.assertEqual(code, 1)
        self.assertEqual(self.duplication(text)["FAIL"], ["src/latin2.py:1-12  == src/latin.py:1-12  (12 lines)"])

    def test_a_measure_that_crashes_fails_closed(self):
        self.check("true\n")
        self.write("src/a.py", self.code(3))
        self.commit()
        with mock.patch.object(verify, "diff_hunks", side_effect=RuntimeError("boom")):
            code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("duplication: not measured (RuntimeError: boom)", text)

    def test_the_measure_is_fast_on_a_big_repo(self):
        self.check("true\n")
        for n in range(60):
            self.write(f"src/m{n}.py", self.code(500, f"m{n}"))
        self.base = self.commit()
        self.write("src/new.py", self.code(500, "new") + self.code(10, "m7"))
        self.commit()
        start = time.monotonic()
        fail, advisory, _ = verify.duplication(str(self.repo), self.base, "HEAD", set(), True)
        self.assertLess(time.monotonic() - start, 20)
        self.assertEqual((fail, advisory), ([], ["src/new.py:501-510  == src/m7.py:1-10  (10 lines)"]))

    FRONT = "- Needs API evidence: yes\n"

    def brief(self, mandate_extra="", needs=True):
        self.write(".forge/task.md", f"# T\n\n## Intent\n- AC1: x\n\n## Mandate\n- Gate: v2\n{self.FRONT if needs else ''}{mandate_extra}\n## Goal\nx\n")

    def mock_data(self, text):
        section = text.split("\n## Mock data\n")[1].split("\n## Check configuration")[0]
        rows = {}
        for title, body in re.findall(r"### ([^\n]+)\n(.*?)(?=### |\Z)", section, re.S):
            rows[title.split()[0]] = [r for r in re.findall(r"^- (.+)$", body, re.M) if r != "none"]
        return rows

    def front_commit(self, path, text):
        self.check("true\n")
        self.write(path, text)
        self.commit()
        return self.run_verify()

    def test_a_brief_without_the_flag_has_no_mock_data_section_and_mock_code_passes(self):
        self.check("true\n")
        self.brief(needs=False)
        self.write("src/page.ts", "import { setupServer } from 'msw/node'\nconst mockData = []\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 0)
        self.assertNotIn("## Mock data", text)
        self.assertNotIn("## Mock data", self.front_commit("src/other.ts", "const x = 1\n")[1])

    def test_a_front_end_brief_gets_a_clean_mock_data_section_next_to_duplication(self):
        self.check("true\n")
        self.brief()
        self.write("src/page.ts", "export const load = () => fetch('/api/expenses')\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 0)
        self.assertEqual(self.mock_data(text), {"FAIL": [], "Cleared": []})
        self.assertLess(text.index("## Duplication"), text.index("## Mock data"))
        self.assertLess(text.index("## Mock data"), text.index("## Check configuration"))
        self.assertNotIn("mock data", text.split("## Reasons")[1].split("## Duplication")[0])

    def test_each_mock_pattern_in_added_source_fails_the_verdict(self):
        cases = ("import { setupServer } from 'msw/node'", "import { faker } from '@faker-js/faker'", "from faker import Faker",
                 "vi.mock('../api/client')", 'jest.mock("./httpClient", () => ({}))', "const mockData = []", "export const MOCK_USERS = 1",
                 "const fakeData = load()", "import api from './__mocks__/api'")
        for line in cases:
            with self.subTest(line=line):
                self.git("reset", "-q", "--hard", self.base)
                self.brief()
                code, text, _ = self.front_commit("src/page.ts", f"const a = 1\n{line}\n")
                self.assertEqual(code, 1, line)
                self.assertEqual([r.split("  ")[0] for r in self.mock_data(text)["FAIL"]], ["src/page.ts:2"])
                self.assertIn("- mock data: 1 hit(s), see ## Mock data", text)

    def test_test_story_fixture_and_mock_folders_and_comments_are_skipped(self):
        self.check("true\n")
        self.brief()
        for path in ("tests/a.ts", "src/__tests__/a.ts", "src/a.test.ts", "src/a.spec.tsx", "e2e/a.ts", "src/fixtures/a.ts", "src/__mocks__/api.ts",
                     "src/a.stories.tsx", "test_a.py", "docs/a.md", "src/data.json"):
            self.write(path, "import { setupServer } from 'msw/node'\nconst mockData = [1]\n")
        self.write("src/page.ts", "// mockData is not used here\n/* msw */\n * faker\nconst a = 1\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.mock_data(text)["FAIL"]), (0, []))

    def test_only_added_lines_count(self):
        self.check("true\n")
        self.write("src/page.ts", "const mockData = []\nconst a = 1\n")
        self.base = self.commit()
        self.brief()
        self.write("src/page.ts", "const mockData = []\nconst a = 2\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.mock_data(text)["FAIL"]), (0, []))

    def test_five_sibling_objects_with_the_same_keys_are_sample_data(self):
        rows = lambda n, key="name": "".join(f"  {{ id: {i}, {key}: 'x{i}' }},\n" for i in range(n))  # noqa: E731
        multi = "".join(f"  {{\n    id: {i},\n    \"name\": 'x',\n  }},\n" for i in range(5))
        for label, body, hit in (("five", f"export const items = [\n{rows(5)}]\n", True), ("four", f"export const items = [\n{rows(4)}]\n", False),
                                 ("multi-line", f"export const items = [\n{multi}]\n", True),
                                 ("mixed keys", "export const items = [\n" + rows(3) + rows(2, "title") + "]\n", False),
                                 ("one key", "export const items = [\n" + "".join(f"  {{ id: {i} }},\n" for i in range(9)) + "]\n", False),
                                 ("not siblings", "".join(f"const a{i} = {{ id: {i}, name: 'x' }}\n" for i in range(6)), False)):
            with self.subTest(label=label):
                self.git("reset", "-q", "--hard", self.base)
                self.brief()
                code, text, _ = self.front_commit("src/page.ts", body)
                self.assertEqual((code, len(self.mock_data(text)["FAIL"])), (1, 1) if hit else (0, 0), text)
        self.git("reset", "-q", "--hard", self.base)
        self.brief()
        text = self.front_commit("src/page.ts", f"export const items = [\n{rows(5)}]\n")[1]
        self.assertEqual(self.mock_data(text)["FAIL"], ["src/page.ts:2  inline array of >= 5 objects with the same keys"])

    def test_mock_ok_in_the_mandate_clears_that_path_only_with_a_reason(self):
        self.check("true\n")
        self.write("src/page.ts", "const mockData = []\n")
        self.write("src/other.ts", "const fakeData = []\n")
        self.commit()
        cases = (("- Mock-ok: src/page.ts — demo screen, no API yet\n- Mock-ok: src/other.ts — same\n", 0, 2), ("- Mock-ok: src/page.ts — reason\n", 1, 1),
                 ("- Mock-ok: src/page.ts\n", 1, 0), ("<!-- - Mock-ok: src/page.ts — reason -->\n", 1, 0), ("```\n- Mock-ok: src/page.ts — reason\n```\n", 1, 0),
                 ("- Mock-ok: src/nothing.ts — reason\n", 1, 0))
        for line, expected, cleared in cases:
            with self.subTest(line=line):
                self.brief(line)
                code, text, _ = self.run_verify()
                rows = self.mock_data(text)
                self.assertEqual((code, len(rows["Cleared"])), (expected, cleared), text)
                self.assertEqual(len(rows["FAIL"]), 2 - cleared)

    def test_mock_ok_outside_the_mandate_does_not_count(self):
        self.check("true\n")
        self.write("src/page.ts", "const mockData = []\n")
        self.commit()
        self.write(".forge/task.md", "# T\n\n## Mandate\n- Needs API evidence: yes\n\n## Reuse\n- Mock-ok: src/page.ts — reason\n")
        self.assertEqual(self.run_verify()[0], 1)

    def test_a_split_marks_which_files_are_front_end(self):
        self.check("true\n")
        self.brief(needs=False)
        self.write(".forge/split.md", "## Slices\n| id | tier | files | depends_on | verify | api |\n|---|---|---|---|---|---|\n"
                   "| S1 | low | `api/**` | - | t | produces AC1 |\n| S2 | low | `web/**` | S1 | t | needs AC1 |\n")
        self.write("api/a.ts", "const fakeData = []\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.mock_data(text)["FAIL"]), (0, []))
        self.write("web/a.ts", "const fakeData = []\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, [r.split("  ")[0] for r in self.mock_data(text)["FAIL"]]), (1, ["web/a.ts:1"]))

    def test_json_mjs_cjs_and_svelte_files_are_scanned_too(self):
        self.check("true\n")
        self.brief()
        for path in ("src/a.mjs", "src/b.cjs", "src/c.svelte"):
            self.write(path, "const mockData = []\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, sorted(r.split("  ")[0] for r in self.mock_data(text)["FAIL"])), (1, ["src/a.mjs:1", "src/b.cjs:1", "src/c.svelte:1"]))

    def test_a_new_json_data_file_with_sibling_objects_is_sample_data_but_other_json_is_not(self):
        rows = lambda n: ",\n".join(f'  {{ "id": {i}, "name": "x{i}" }}' for i in range(n))  # noqa: E731
        self.check("true\n")
        self.brief()
        self.write("src/users.json", f"[\n{rows(5)}\n]\n")
        self.write("src/short.json", f"[\n{rows(4)}\n]\n")
        self.write("tests/users.json", f"[\n{rows(9)}\n]\n")
        self.write("src/fixtures/users.json", f"[\n{rows(9)}\n]\n")
        self.write("package.json", '{ "name": "x", "devDependencies": { "msw": "^2.0.0", "faker": "1" } }\n')
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual((code, [r.split("  ")[0] for r in self.mock_data(text)["FAIL"]]), (1, ["src/users.json:2"]))
        self.brief("- Mock-ok: src/users.json — seed list agreed with the PO\n")
        code, text, _ = self.run_verify()
        self.assertEqual((code, self.mock_data(text)["FAIL"], len(self.mock_data(text)["Cleared"])), (0, [], 1))

    def test_importing_a_local_json_data_file_is_a_hit(self):
        bad = ("import users from './mockUsers.json'", "import data from '../lib/data.json'", "const s = require('./sample-items.json')",
               "const f = await import('./fake_rows.json')", "import x from '@/lib/fixture.json'")
        good = ("import cfg from './config.json'", "import vi from './i18n/vi.json'", "import pkg from './package.json'", "import data from './dataset'")
        for line in bad:
            with self.subTest(line=line):
                self.git("reset", "-q", "--hard", self.base)
                self.brief()
                code, text, _ = self.front_commit("src/page.ts", f"{line}\n")
                self.assertEqual((code, len(self.mock_data(text)["FAIL"])), (1, 1), line)
        for line in good:
            with self.subTest(line=line):
                self.git("reset", "-q", "--hard", self.base)
                self.brief()
                code, text, _ = self.front_commit("src/page.ts", f"{line}\n")
                self.assertEqual((code, self.mock_data(text)["FAIL"]), (0, []), line)

    def test_the_section_says_what_it_scans_and_what_it_does_not(self):
        self.check("true\n")
        self.brief()
        self.write("src/a.ts", "const a = 1\n")
        self.write("src/index.html", "<p>msw</p>\n")
        self.write("config/app.yml", "mockData: true\n")
        self.write("README.md", "mockData\n")
        self.commit()
        code, text, _ = self.run_verify()
        section = text.split("\n## Mock data\n")[1].split("\n## Check configuration")[0]
        self.assertEqual(code, 0)
        self.assertIn("Scanned file types: .cjs, .cs,", section)
        self.assertIn(".json", section)
        self.assertIn("Any other type is not scanned.", section)
        self.assertIn("Not scanned in this diff: .html (1), .yml (1).", section)
        self.base = self.git("rev-parse", "HEAD")
        self.write("src/b.ts", "const b = 1\n")
        self.commit()
        self.assertIn("Not scanned in this diff: nothing.", self.run_verify()[1])

    def test_an_unreadable_split_fails_closed_for_an_api_first_brief_only(self):
        self.check("true\n")
        self.brief("- API-first: on\n- API ACs: AC1\n", needs=False)
        self.write(".forge/split.md", "this is not a split\n")
        self.write("web/a.ts", "const a = 1\n")
        self.commit()
        code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("mock data: not measured (VerifyError: .forge/split.md cannot be read", text)
        self.brief(needs=False)
        code, text, _ = self.run_verify()
        self.assertEqual(code, 0)
        self.assertNotIn("## Mock data", text)

    def test_a_mock_scan_that_crashes_fails_closed(self):
        self.check("true\n")
        self.brief()
        self.write("src/a.ts", "const a = 1\n")
        self.commit()
        with mock.patch.object(verify, "blobs", side_effect=RuntimeError("boom")):
            code, text, _ = self.run_verify()
        self.assertEqual(code, 1)
        self.assertIn("mock data: not measured (RuntimeError: boom)", text)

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
