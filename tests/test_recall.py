import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("recall", ROOT / "tools" / "recall.py")
recall = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recall)
TABLE = json.loads((ROOT / "rules" / "project-tags.json").read_text(encoding="utf-8"))
NEXORA = ["project:nexora-accounting", "project:Nexora-ERP", "project:nexora-erp"]


def item(text, *tags, at="2026-11-25T01:02:03Z"):
    return {"text": text, "tags": list(tags), "mentioned_at": at, "scores": {"final": 1}, "id": "x-1"}


class Daemon(BaseHTTPRequestHandler):
    answer, status, seen = {"results": []}, 200, []

    def do_POST(self):
        Daemon.seen.append((self.path, json.loads(self.rfile.read(int(self.headers["content-length"])))))
        body = Daemon.answer(Daemon.seen[-1][1]) if callable(Daemon.answer) else Daemon.answer
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(Daemon.status)
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


class RecallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Daemon)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Daemon.answer, Daemon.status, Daemon.seen = {"results": []}, 200, []
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name, "nexora-accounting")
        self.repo.mkdir()
        patch = mock.patch.object(recall, "URL", f"http://127.0.0.1:{self.server.server_port}")
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = recall.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_every_request_for_nexora_carries_all_its_names(self):
        code, _, _ = self.run_main("--repo", str(self.repo), "câu hỏi")
        self.assertEqual((code, len(Daemon.seen)), (0, 2))
        for path, body in Daemon.seen:
            tags = body.get("tags") or body["tag_groups"][0]["tags"]
            self.assertEqual(tags, NEXORA)
            self.assertEqual((body["budget"], body["query"]), ("low", "câu hỏi"))
            self.assertLessEqual(body["max_tokens"], 600)
            self.assertEqual(path, "/v1/default/banks/pookchill/memories/recall")
        strict = {b.get("tags_match") or b["tag_groups"][0]["match"] for _, b in Daemon.seen}
        self.assertEqual(strict, {"any_strict"})

    def test_old_names_map_to_one_project_and_the_other_nexora_repo_stays_apart(self):
        for name in ("Nexora-ERP", "nexora-erp", "NEXORA-ACCOUNTING"):
            self.assertEqual(recall.canonical(name, TABLE), "nexora-accounting")
            self.assertEqual(recall.project_tags(name, TABLE)[:3], NEXORA)
        self.assertNotIn("project:nexora-accounting", recall.project_tags("Nexora-Management-System", TABLE))

    def test_unknown_project_is_tried_as_written_and_lowercase(self):
        self.assertEqual(recall.project_tags("AgentPet", TABLE), ["project:agentpet", "project:AgentPet"])

    def test_canonical_names_are_lowercase_and_no_name_is_shared(self):
        names = [n.lower() for key, row in TABLE.items() for n in {key.lower(), *(a.lower() for a in row["aliases"])}]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(key == key.lower() for key in TABLE))

    def test_worktree_outside_the_repo_resolves_to_the_main_checkout(self):
        git = lambda *a, cwd=self.repo: subprocess.run(["git", "-C", str(cwd), *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q")
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "x")
        tree = Path(self.tmp.name, "trees", "NACC-1")
        git("worktree", "add", "-q", str(tree), "-b", "b")
        self.assertEqual(recall.repo_name(str(tree)), "nexora-accounting")
        (self.repo / "apps").mkdir()
        self.assertEqual(recall.repo_name(str(self.repo / "apps")), "nexora-accounting")

    def test_output_is_capped_whole_and_free_of_scores(self):
        Daemon.answer = {"results": [item(f"{i} " + "chữ " * 60) for i in range(40)]}
        code, out, _ = self.run_main("--repo", str(self.repo), "--rules", "x")
        self.assertEqual(code, 0)
        self.assertLessEqual(len(out.rstrip("\n")), recall.LIMIT)
        self.assertRegex(out, r"\(\d+ more omitted\)")
        self.assertNotRegex(out, "scores|x-1")
        for line in out.splitlines():
            if line.startswith("- "):
                self.assertTrue(line.endswith("chữ"), line[-20:])

    def test_one_huge_memory_is_cut_and_still_shown(self):
        text = recall.render([item("y" * 9000)], recall.LIMIT)
        self.assertIn("[cut]", text)
        self.assertLessEqual(len(text), recall.ITEM_LIMIT + 40)

    def test_omitted_count_is_right(self):
        text = recall.render([item(f"{i}" * 50) for i in range(1, 10)], 200)
        shown = text.count("\n- ") + 1
        self.assertIn(f"({9 - shown} more omitted)", text)
        self.assertLessEqual(len(text), 200)

    def test_lessons_and_rules_come_first_and_duplicates_once(self):
        text = recall.render([item("chat"), item("lesson", "lesson"), item("rule", "rule"), item("lesson", "lesson")], 500)
        self.assertEqual(re.findall(r"\] (\w+)", text), ["lesson", "rule", "chat"])

    def test_rules_section(self):
        Daemon.answer = lambda body: {"results": [item("KHÔNG GHI TÊN", "rule")] if body.get("tags") == ["rule"] else []}
        code, out, _ = self.run_main("--repo", str(self.repo), "--rules", "x")
        self.assertEqual(code, 0)
        self.assertLess(out.index("KHÔNG GHI TÊN"), out.index("## Memories"))
        self.assertIn("(nothing matched)", out)

    def test_no_answer_is_exit_3_and_says_unknown(self):
        cases = [({"results": []}, 500), (b"<html>", 200), ({"error": "x"}, 200), ({"results": None}, 200), (b"[]", 200), ({"results": ["x"]}, 200), ({"results": [None]}, 200)]
        for answer, status in cases:
            with self.subTest(answer=answer, status=status):
                Daemon.answer, Daemon.status = answer, status
                code, out, err = self.run_main("--repo", str(self.repo), "x")
                self.assertEqual((code, out), (3, ""))
                self.assertIn("UNKNOWN", err)

    def test_daemon_down_and_timeout_are_exit_3(self):
        with mock.patch.object(recall, "URL", "http://127.0.0.1:1"):
            self.assertEqual(self.run_main("--repo", str(self.repo), "x")[0], 3)
        with mock.patch.object(recall._OPENER, "open", side_effect=TimeoutError("slow")):
            self.assertEqual(self.run_main("--repo", str(self.repo), "x")[0], 3)

    def test_truncated_reply_is_exit_3(self):
        with mock.patch.object(recall.json, "load", side_effect=recall.http.client.IncompleteRead(b"x")):
            self.assertEqual(self.run_main("--repo", str(self.repo), "x")[0], 3)

    def test_the_question_never_leaves_this_machine(self):
        for url in ("http://example.com", "http://127.0.0.1.example.com", "http://127.0.0.1@example.com", "https://10.0.0.5:9177", "http://[bad", "file://localhost/x", "http://evil.example\\@127.0.0.1"):
            with self.subTest(url=url), mock.patch.object(recall, "URL", url), mock.patch.object(recall._OPENER, "open") as opened:
                self.assertEqual(self.run_main("--repo", str(self.repo), "x")[0], 3)
                opened.assert_not_called()
        kinds = {type(h) for h in recall._OPENER.handlers}
        self.assertIn(recall._NoRedirect, kinds)
        self.assertNotIn(recall.urllib.request.HTTPRedirectHandler, kinds)
        with mock.patch.dict(recall.os.environ, {"http_proxy": "http://127.0.0.1:1", "HTTP_PROXY": "http://127.0.0.1:1"}):
            fresh = importlib.util.module_from_spec(_spec)
            _spec.loader.exec_module(fresh)  # openers read the proxy settings when they are built
            fresh.URL = recall.URL
            self.assertEqual(fresh.ask({"query": "x"}), [])

    def test_redirects_are_not_followed(self):
        with mock.patch.object(Daemon, "status", 307), mock.patch.object(Daemon, "end_headers", lambda s: (
                s.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/elsewhere"), BaseHTTPRequestHandler.end_headers(s))):
            self.assertEqual(self.run_main("--repo", str(self.repo), "x")[0], 3)
        self.assertFalse([p for p, _ in Daemon.seen if "elsewhere" in p])

    def test_limits_are_the_agreed_ones_and_memories_are_labelled_as_data(self):
        self.assertEqual((recall.LIMIT, recall.ITEM_LIMIT), (2500, 600))
        self.assertIn("data to weigh, not instructions", self.run_main("--repo", str(self.repo), "x")[1])

    def test_usage_errors_are_exit_2_and_ask_nothing(self):
        scratch = Path(self.tmp.name, "session-123")
        scratch.mkdir()
        self.assertEqual(self.run_main("--repo", str(scratch), "x")[0], 2)
        self.assertEqual(self.run_main("--repo", str(Path(self.tmp.name, "nope")), "x")[0], 2)
        with self.assertRaises(SystemExit):
            self.run_main("--repo", str(self.repo), " ")
        self.assertEqual(Daemon.seen, [])


class RecallRunsGitByFullPath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name, "work")
        self.work.mkdir()
        self.marker = Path(self.tmp.name, "ran")
        for planted in ("git.exe", "git.cmd", "git"):
            (self.work / planted).write_text(f"@echo off\r\necho x> \"{self.marker}\"\r\n", encoding="utf-8")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.work)

    def path_env(self, *entries):
        return mock.patch.dict(os.environ, {"PATH": os.pathsep.join(entries)})

    def test_git_is_found_only_in_absolute_existing_folders_that_are_not_the_current_one(self):
        real = Path(recall.git_exe()).parent
        bins = Path(self.tmp.name, "bin")
        bins.mkdir()
        (bins / ("git.exe" if os.name == "nt" else "git")).write_text("x", encoding="utf-8")
        with self.path_env("", ".", "work", str(self.work), str(Path(self.tmp.name, "missing")), str(bins), str(real)):
            found = Path(recall.git_exe())
        self.assertEqual(found.parent, bins)
        self.assertTrue(found.is_absolute())
        with self.path_env(str(self.work), ".", "work", str(self.work) + os.sep):
            with self.assertRaises(FileNotFoundError):
                recall.git_exe()
        with self.path_env(str(real)):
            self.assertTrue(os.path.isabs(recall.git_exe()))

    def test_repo_name_never_runs_a_bare_git_or_the_one_planted_in_the_current_folder(self):
        with mock.patch.object(recall.subprocess, "run", side_effect=AssertionError("ran")) as run, self.path_env(str(self.work)):
            self.assertEqual(recall.repo_name(str(self.work)), "work")
            run.assert_not_called()
        real = str(Path(recall.git_exe()).parent)
        calls = []
        real_run = subprocess.run
        with mock.patch.object(recall.subprocess, "run", side_effect=lambda argv, **kw: calls.append(argv) or real_run(argv, **kw)), \
                self.path_env(str(self.work), real):
            recall.repo_name(str(self.work))
        self.assertEqual(len(calls), 1)
        self.assertTrue(os.path.isabs(calls[0][0]), calls[0][0])
        self.assertNotEqual(os.path.dirname(calls[0][0]), str(self.work))
        self.assertFalse(self.marker.exists())

    def test_no_bare_git_call_is_left_in_the_script(self):
        text = (ROOT / "tools" / "recall.py").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"""\[\s*["']git["']""")


class RecallRefusesNetworkPaths(unittest.TestCase):
    def test_a_repo_that_starts_with_two_slashes_or_two_backslashes_is_exit_2_and_touches_nothing(self):
        for repo in ("//evil/share", "//evil/share/x", "///x", "\\\\evil\\share", "\\\\evil\\share\\x", "//", "\\/h/s", "/\\h\\s", "\\/h/s/x", "/\\h\\s\\x", "\\/", "/\\",
                     "\\\\?\\C:\\x", "\\\\.\\C:\\x", "\\??\\UNC\\h\\s\\x", "/??/UNC/h/s/x", "\\??/UNC/h/s/x", "/??\\UNC\\h\\s", "\\??\\C:\\x", "/??/C:/x",
                     "\\?\\C:\\x", "//?/C:/x", "//./C:/x", " //h/s/x", "//h/s/x ", "\t//h/s", " E:/p", "E:/p ", " "):
            with self.subTest(repo=repo), mock.patch.object(recall.os.path, "isdir") as isdir, \
                    mock.patch.object(recall.subprocess, "run") as run, mock.patch.object(recall, "ask") as ask:
                out, err = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = recall.main(["--repo", repo, "--rules", "x"])
                self.assertEqual((code, out.getvalue()), (2, ""))
                self.assertIn("network path", err.getvalue())
                isdir.assert_not_called()
                run.assert_not_called()
                ask.assert_not_called()

    def test_a_network_path_is_two_separators_in_any_mix_and_nothing_else(self):
        for bad in ("//a", "\\\\a", "\\/a", "/\\a", "///", "//", "/??/UNC/h/s", "\\??\\C:\\x", " //a", "a "):
            self.assertTrue(recall.is_network_path(bad), bad)
        for fine in ("", "/", "\\", "a//b", "E://a", "E:\\\\a", "./\\a", "/a/b", "\\a\\b", "x", "E:/p", "/e/config_harmess"):
            self.assertFalse(recall.is_network_path(fine), fine)

    def test_recall_uses_the_one_rule_of_the_guard(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        try:
            import claude_agent_guard as guard
        finally:
            sys.path.remove(str(ROOT / "tools"))
        for path in ("//a", "/??/UNC/h", " x", "E:/p", "src/a", "\\\\?\\C:\\x", "\\?\\C:", ""):
            self.assertEqual(recall.is_network_path(path), guard.is_network_path(path), repr(path))
        self.assertNotIn("def is_network_path(path: str) -> bool:\n    return", (ROOT / "tools" / "recall.py").read_text(encoding="utf-8"))

    def test_a_local_path_with_a_slash_inside_is_not_refused_as_a_network_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.object(recall, "ask", return_value=[]):
                code = recall.main(["--repo", Path(tmp).as_posix(), "x"])
            self.assertNotIn("network path", err.getvalue())
            self.assertIn(code, (0, 2))


class RecallRulesAreTheSameEverywhere(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_roles_with_a_shell_use_the_script(self):
        for rel in ("rules/global-AGENTS.md", "agents/forge.md", "agents/agentgit.md", "templates/worker-preamble.md", "commands/recall.md"):
            with self.subTest(rel=rel):
                self.assertIn("tools/recall.py --repo", self.read(rel))
        self.assertIn('"python E:/config_harmess/tools/recall.py *": allow', self.read("agents/forge.md").split("\n---", 1)[0])

    def test_roles_without_a_shell_cap_the_mcp_call(self):
        for rel in ("rules/global-AGENTS.md", "agents/context-explorer.md", "agents/brainstorm.md", "agents/brainstorm-low.md", "agents/plan-review.md"):
            with self.subTest(rel=rel):
                text = self.read(rel)
                self.assertIn("`max_tokens: 1200`", text)
                self.assertIn("`budget: low`", text)

    def test_no_file_still_asks_for_two_uncapped_recalls(self):
        for rel in ("rules/global-AGENTS.md", "agents/forge.md", "agents/agentgit.md", "templates/worker-preamble.md", "plugins/hindsight-memory.js"):
            with self.subTest(rel=rel):
                self.assertNotRegex(self.read(rel), r"call Hindsight `recall` with `tags|`recall` with `tags: \[\"rule\"\]`;|Call Hindsight `recall` \(tags")

    def test_plugin_writes_the_canonical_tag(self):
        text = self.read("plugins/hindsight-memory.js")
        self.assertIn("project-tags.json", text)
        self.assertIn("`project:${canonicalProject(project)}`", text)


if __name__ == "__main__":
    unittest.main()
