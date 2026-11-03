import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "hermes" / "plugins" / "forge-permissions"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_repo(base: Path, name: str, worktree_style: bool = False) -> str:
    repo = base / name
    repo.mkdir(parents=True)
    if worktree_style:
        (repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    else:
        (repo / ".git").mkdir()
    return str(repo)


class PluginCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.home = self.base / "profile-home"
        self.home.mkdir()
        self.plugin = _load("forge_permissions_under_test", PLUGIN_DIR / "__init__.py")
        patcher = mock.patch.object(self.plugin, "_home", return_value=self.home)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_policy(self, data=None, raw=None):
        text = raw if raw is not None else json.dumps(data)
        (self.home / "forge-permissions.json").write_text(text, encoding="utf-8")
        self.plugin._cache.clear()

    def call(self, tool, args=None, task_id=""):
        return self.plugin._pre_tool_call(tool_name=tool, args=args or {}, task_id=task_id,
                                          session_id="s")

    def assertBlocked(self, result, *needles):
        self.assertIsNotNone(result)
        self.assertEqual(result["action"], "block")
        for needle in needles:
            self.assertIn(needle, result["message"])


class MissingPolicyTests(PluginCase):
    def test_missing_policy_allows_everything(self):
        self.assertIsNone(self.call("write_file", {"path": "x"}))
        self.assertIsNone(self.call("terminal", {"command": "rm -rf /"}))


class ExistingBehaviourTests(PluginCase):
    def test_edit_allow_deny_ask(self):
        self.write_policy({"agent": "a", "edit": "deny"})
        self.assertBlocked(self.call("write_file", {"path": "x"}), "edit via write_file", "denied")
        self.assertBlocked(self.call("patch", {"path": "x"}), "denied")
        self.assertIsNone(self.call("read_file", {"path": "x"}))
        self.write_policy({"agent": "a", "edit": "allow"})
        self.assertIsNone(self.call("write_file", {"path": "x"}))
        self.write_policy({"agent": "a", "edit": "ask"})
        ask = self.call("write_file", {"path": "x"})
        self.assertEqual(ask["action"], "approve")
        self.assertTrue(ask["rule_key"].startswith("forge-permissions:a:"))

    def test_shell_glob_last_match_wins(self):
        self.write_policy({"agent": "a", "edit": "deny",
                           "shell": {"*": "deny", "git *": "allow", "git push*": "deny", "ls": "ask"}})
        self.assertBlocked(self.call("terminal", {"command": "rm x"}), "denied")
        self.assertIsNone(self.call("terminal", {"command": "git status"}))
        self.assertBlocked(self.call("terminal", {"command": "git  push   origin"}), "denied")
        self.assertEqual(self.call("terminal", {"command": "ls"})["action"], "approve")

    def test_shell_string_and_fallback_for_process_and_execute_code(self):
        self.write_policy({"agent": "a", "shell": "deny"})
        for tool in ("terminal", "process", "execute_code"):
            self.assertBlocked(self.call(tool, {"command": "x"}), "denied")
        self.write_policy({"agent": "a", "shell": {"*": "deny", "git *": "allow"}})
        self.assertBlocked(self.call("process"), "denied")
        self.assertBlocked(self.call("execute_code"), "denied")
        self.write_policy({"agent": "a", "shell": {"git *": "deny"}})
        self.assertIsNone(self.call("process"))

    def test_mcp_allowlist(self):
        self.write_policy({"agent": "a", "mcp": ["codegraph"], "mcp_known": ["codegraph", "miro", "figwright"]})
        self.assertIsNone(self.call("mcp_codegraph_codegraph_explore"))
        self.assertBlocked(self.call("mcp_miro_board_list"), "MCP server 'miro'", "codegraph")
        self.assertIsNone(self.call("mcp_unknown_server_tool"))

    def test_empty_mcp_allowlist_blocks_known_servers(self):
        self.write_policy({"agent": "a", "mcp": [], "mcp_known": ["miro"]})
        self.assertBlocked(self.call("mcp_miro_x"), "none")

    def test_policy_without_guard_never_loads_guard(self):
        self.write_policy({"agent": "a", "edit": "allow", "shell": "allow"})
        with mock.patch.object(self.plugin, "_load_guard", side_effect=AssertionError("loaded")):
            self.assertIsNone(self.call("write_file", {"path": "x"}))
            self.assertIsNone(self.call("terminal", {"command": "ls"}))


class FailClosedPolicyTests(PluginCase):
    BAD = {
        "bad_json": '{"agent": ',
        "non_object": '["edit", "allow"]',
        "scalar": '"allow"',
        "duplicate_keys": '{"agent": "a", "edit": "deny", "edit": "allow"}',
        "nested_duplicate_keys": '{"agent": "a", "shell": {"git *": "deny", "git *": "allow"}}',
        "guard_string": '{"agent": "a", "guard": "yes"}',
        "guard_int": '{"agent": "a", "guard": 1}',
        "empty_file": "",
    }

    def test_invalid_policy_blocks_edit_and_shell_but_not_reads(self):
        for label, raw in self.BAD.items():
            with self.subTest(label):
                self.write_policy(raw=raw)
                for tool in ("write_file", "patch", "terminal", "process", "execute_code"):
                    self.assertBlocked(self.call(tool, {"command": "ls", "path": "x"}),
                                       "forge-permissions.json unreadable",
                                       "recover: python E:/config_harmess/hermes/sync_to_hermes.py")
                self.assertIsNone(self.call("read_file", {"path": "x"}))
                self.assertIsNone(self.call("mcp_codegraph_x"))

    def test_invalid_marker_is_cached(self):
        self.write_policy(raw="{not json")
        self.call("write_file")
        key = str(self.home / "forge-permissions.json")
        self.assertIs(self.plugin._cache[key][1], self.plugin.INVALID)
        with mock.patch.object(self.plugin.json, "loads", side_effect=AssertionError("re-read")):
            self.assertBlocked(self.call("terminal", {"command": "ls"}), "sync_to_hermes.py")

    def test_fixed_policy_recovers(self):
        self.write_policy(raw="{not json")
        self.assertBlocked(self.call("write_file"), "sync_to_hermes.py")
        path = self.home / "forge-permissions.json"
        path.write_text('{"agent": "a", "edit": "allow"}', encoding="utf-8")
        os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 5))
        self.assertIsNone(self.call("write_file"))

    def test_stat_error_other_than_missing_fails_closed(self):
        self.write_policy({"agent": "a"})
        real = Path.stat

        def boom(self_, *a, **k):
            if self_.name == "forge-permissions.json":
                raise PermissionError("denied")
            return real(self_, *a, **k)

        with mock.patch.object(Path, "stat", boom):
            self.assertBlocked(self.call("write_file"), "sync_to_hermes.py")
            self.assertIsNone(self.call("read_file"))

    def test_valid_guard_bool_accepted(self):
        self.write_policy({"agent": "a", "guard": False, "edit": "allow"})
        self.assertIsNone(self.call("write_file", {"path": "x"}))


class HookExceptionTests(PluginCase):
    def test_policy_exception_blocks_edit_and_shell(self):
        with mock.patch.object(self.plugin, "_policy", side_effect=RuntimeError("boom")):
            for tool in ("write_file", "patch", "terminal", "process", "execute_code"):
                self.assertBlocked(self.call(tool), "RuntimeError", "edit/shell blocked")
            self.assertIsNone(self.call("read_file"))

    def test_evaluate_exception_blocks(self):
        self.write_policy({"agent": "a", "edit": "allow"})
        with mock.patch.object(self.plugin, "_evaluate", side_effect=KeyError("k")):
            self.assertBlocked(self.call("write_file"), "KeyError")
            self.assertIsNone(self.call("read_file"))

    def test_guard_import_failure_blocks_edit_and_shell(self):
        self.write_policy({"agent": "a", "guard": True})
        self.plugin._guard_module = None
        with mock.patch.object(self.plugin.importlib.util, "spec_from_file_location",
                               side_effect=OSError("no guard.py")):
            self.assertBlocked(self.call("write_file", {"path": "x"}), "OSError")
            self.assertBlocked(self.call("terminal", {"command": "ls"}), "OSError")
            self.assertIsNone(self.call("read_file", {"path": "x"}))

    def test_guard_check_exception_blocks(self):
        self.write_policy({"agent": "a", "guard": True})
        guard = self.plugin._load_guard()
        with mock.patch.object(guard, "check", side_effect=ZeroDivisionError("x")):
            self.assertBlocked(self.call("write_file", {"path": "x"}), "ZeroDivisionError")

    def test_non_string_tool_name_does_not_raise(self):
        self.write_policy({"agent": "a", "guard": True})
        self.assertIsNone(self.plugin._pre_tool_call(tool_name=None, args=None))


class GuardWiringTests(PluginCase):
    def setUp(self):
        super().setUp()
        self.repo = _make_repo(self.base, "repo")
        self.write_policy({"agent": "worker-x", "edit": "allow", "shell": "allow", "guard": True})
        self.guard = self.plugin._load_guard()

    def test_inside_repo_allowed_with_absolute_paths(self):
        self.assertIsNone(self.call("write_file", {"path": os.path.join(self.repo, "a.txt")}))
        self.assertIsNone(self.call("terminal", {"command": "ls", "workdir": self.repo}))

    def test_outside_repo_blocked_with_message_format(self):
        outside = self.base / "plain"
        outside.mkdir()
        res = self.call("write_file", {"path": str(outside / "a.txt")})
        self.assertBlocked(res, "[forge-permissions] worker-x: unresolved blocked", "a.txt",
                           "If the brief requires this, return a blocker to Forge.")
        self.assertBlocked(self.call("terminal", {"command": "ls", "workdir": str(outside)}), "unresolved")

    def test_relative_path_uses_task_resolver_not_process_cwd(self):
        repo_b = _make_repo(self.base, "repo_b")
        calls = []

        def resolver(path, task_id):
            calls.append((path, task_id))
            return Path(repo_b) / path

        old = os.getcwd()
        os.chdir(self.repo)
        try:
            with mock.patch.object(self.guard, "_default_resolver", resolver):
                self.assertIsNone(self.call("write_file", {"path": "src/a.txt"}, task_id="t1"))
        finally:
            os.chdir(old)
        self.assertEqual(calls, [("src/a.txt", "t1")])

    def test_unresolvable_relative_path_blocks(self):
        with mock.patch.object(self.guard, "_default_resolver", lambda p, t: None):
            self.assertBlocked(self.call("write_file", {"path": "a.txt"}), "unresolved", "a.txt")

    def test_resolver_exception_blocks_without_escaping(self):
        def boom(p, t):
            raise RuntimeError("resolver down")

        with mock.patch.object(self.guard, "_default_resolver", boom):
            self.assertBlocked(self.call("write_file", {"path": "a.txt"}), "unresolved")
            self.assertBlocked(self.call("terminal", {"command": "ls", "workdir": "sub"}), "unresolved")

    def test_hermes_unavailable_blocks_relative_paths(self):
        # default resolver lazily imports Hermes' tools package, which is absent under unittest
        with mock.patch.dict(sys.modules, {"tools": None, "tools.file_tools_paths": None}):
            self.assertBlocked(self.call("write_file", {"path": "a.txt"}), "unresolved")
            self.assertBlocked(self.call("terminal", {"command": "ls"}), "unresolved")

    def test_existing_deny_wins_and_ask_still_guarded(self):
        outside = self.base / "plain2"
        outside.mkdir()
        self.write_policy({"agent": "w", "edit": "deny", "guard": True})
        self.assertBlocked(self.call("write_file", {"path": os.path.join(self.repo, "a")}), "denied")
        self.write_policy({"agent": "w", "edit": "ask", "guard": True})
        ok = self.call("write_file", {"path": os.path.join(self.repo, "a")})
        self.assertEqual(ok["action"], "approve")
        self.assertBlocked(self.call("write_file", {"path": str(outside / "a")}), "unresolved")

    def test_non_edit_tools_not_guarded(self):
        self.assertIsNone(self.call("read_file", {"path": "whatever"}))
        self.assertIsNone(self.call("mcp_codegraph_x"))


class GuardUnitTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.guard = _load("forge_guard_under_test", PLUGIN_DIR / "guard.py")

    def test_find_repo_root_dir_and_file_git(self):
        a = _make_repo(self.base, "a")
        w = _make_repo(self.base, "w", worktree_style=True)
        deep = Path(a) / "x" / "y"
        deep.mkdir(parents=True)
        self.assertEqual(self.guard.find_repo_root(str(deep / "new.txt")), a)
        self.assertEqual(self.guard.find_repo_root(w), w)
        plain = self.base / "plain"
        plain.mkdir()
        self.assertIsNone(self.guard.find_repo_root(str(plain)))
        self.assertIsNone(self.guard.find_repo_root(""))

    def test_resolve_target_absolute_and_resolver(self):
        absolute = str(self.base / "x" / ".." / "y.txt")
        self.assertEqual(self.guard.resolve_target(absolute, "t", resolver=lambda p, t: 1 / 0),
                         os.path.normpath(absolute))
        seen = []

        def resolver(path, task_id):
            seen.append((path, task_id))
            return self.base / path

        self.assertEqual(self.guard.resolve_target("a.txt", "", resolver), str(self.base / "a.txt"))
        self.assertEqual(seen, [("a.txt", "default")])
        self.assertIsNone(self.guard.resolve_target("a.txt", "t", lambda p, t: None))
        self.assertIsNone(self.guard.resolve_target("a.txt", "t", lambda p, t: "relative/out"))
        self.assertIsNone(self.guard.resolve_target("a.txt", "t", lambda p, t: 1 / 0))
        self.assertIsNone(self.guard.resolve_target("", "t", resolver))
        self.assertIsNone(self.guard.resolve_target(None, "t", resolver))

    def test_resolve_workdir(self):
        root = str(self.base)
        self.assertEqual(self.guard.resolve_workdir({}, "t", root_fn=lambda t: root), root)
        self.assertEqual(self.guard.resolve_workdir({"workdir": ""}, "t", root_fn=lambda t: root), root)
        self.assertIsNone(self.guard.resolve_workdir({}, "t", root_fn=lambda t: None))
        self.assertIsNone(self.guard.resolve_workdir({}, "t", root_fn=lambda t: 1 / 0))
        self.assertIsNone(self.guard.resolve_workdir({}, "t", root_fn=lambda t: "rel"))
        explicit = str(self.base / "abs")
        self.assertEqual(self.guard.resolve_workdir({"workdir": explicit}, "t", root_fn=lambda t: 1 / 0),
                         os.path.normpath(explicit))
        self.assertEqual(
            self.guard.resolve_workdir({"workdir": "sub"}, "t", root_fn=lambda t: 1 / 0,
                                       resolver=lambda p, t: self.base / p),
            str(self.base / "sub"))

    def test_cwd_is_repo_a_but_task_resolves_into_repo_b(self):
        repo_a = _make_repo(self.base, "A")
        repo_b = _make_repo(self.base, "B")
        old = os.getcwd()
        os.chdir(repo_a)
        try:
            self.assertEqual(os.path.realpath(self.guard.find_repo_root(os.getcwd())), os.path.realpath(repo_a))
            resolver = lambda p, t: Path(repo_b) / p  # noqa: E731
            resolved = self.guard.resolve_target("f.txt", "t", resolver)
            self.assertEqual(self.guard.find_repo_root(resolved), repo_b)
            self.assertIsNone(self.guard.check("write_file", {"path": "f.txt"}, "t", resolver=resolver))
            hit = self.guard.check("write_file", {"path": "f.txt"}, "t", resolver=lambda p, t: None)
            self.assertEqual(hit[0], "unresolved")
            workdir_hit = self.guard.check("terminal", {"command": "ls"}, "t", root_fn=lambda t: repo_b)
            self.assertIsNone(workdir_hit)
            self.assertEqual(self.guard.check("terminal", {"command": "ls"}, "t", root_fn=lambda t: None)[0],
                             "unresolved")
        finally:
            os.chdir(old)

    def test_check_outside_repo_and_other_tools(self):
        plain = self.base / "plain"
        plain.mkdir()
        hit = self.guard.check("write_file", {"path": str(plain / "a")}, "t")
        self.assertEqual(hit[0], "unresolved")
        self.assertIn("not inside a git repository", hit[1])
        self.assertIsNone(self.guard.check("read_file", {"path": str(plain / "a")}, "t"))
        self.assertIsNone(self.guard.check("process", {}, "t"))
        self.assertEqual(self.guard.check("write_file", {}, "t")[0], "unresolved")
        self.assertEqual(self.guard.check("write_file", None, "t")[0], "unresolved")

    def test_patch_v4a_paths_are_all_checked(self):
        repo = _make_repo(self.base, "r")
        plain = self.base / "plain"
        plain.mkdir()
        inside = os.path.join(repo, "a.txt")
        outside = str(plain / "b.txt")
        patch_text = f"*** Begin Patch\n*** Update File: {inside}\n@@\n-a\n+b\n*** End Patch"
        self.assertIsNone(self.guard.check("patch", {"mode": "patch", "patch": patch_text}, "t"))
        both = f"*** Begin Patch\n*** Update File: {inside}\n*** Add File: {outside}\n+x\n*** End Patch"
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": both}, "t")[0], "unresolved")
        moved = f"*** Move File: {inside} -> {outside}"
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": moved}, "t")[0], "unresolved")
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": "nothing"}, "t")[0], "unresolved")

    def test_rules_extension_point(self):
        repo = _make_repo(self.base, "r2")
        target = os.path.join(repo, "src", "a.txt")
        seen = []

        def rule(ctx):
            seen.append((ctx.tool_name, ctx.targets[0].rel))
            return ("demo", f"{ctx.targets[0].rel}: nope")

        with mock.patch.object(self.guard, "RULES", [rule]):
            self.assertEqual(self.guard.check("write_file", {"path": target}, "t"), ("demo", "src/a.txt: nope"))
        self.assertEqual(seen, [("write_file", "src/a.txt")])
        self.assertEqual(self.guard.RULES, [])


class SyncPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sync = _load("sync_to_hermes_under_test", ROOT / "hermes" / "sync_to_hermes.py")

    def policy(self, name, perm=None):
        return self.sync.permission_policy(name, perm or {"edit": "deny"}, ["codegraph", "miro"])

    def test_workers_have_guard_true(self):
        for name in ("worker-low", "worker-medium", "worker-high"):
            self.assertIs(self.policy(name)["guard"], True, name)

    def test_non_workers_have_no_guard_key(self):
        for name in ("arbiter", "agentgit", "forge", "sentinel", "doc-writer"):
            self.assertNotIn("guard", self.policy(name), name)

    def test_existing_keys_unchanged(self):
        pol = self.policy("worker-medium", {"edit": "allow", "shell": {"*": "deny"}})
        self.assertEqual(pol["agent"], "worker-medium")
        self.assertEqual(pol["edit"], "allow")
        self.assertEqual(pol["shell"], {"*": "deny"})
        self.assertEqual(pol["mcp_known"], ["codegraph", "miro"])
        self.assertEqual(pol["_source"], "agents/worker-medium.md")
        json.dumps(pol)

    def test_policy_function_does_not_write(self):
        with mock.patch.object(Path, "write_text", side_effect=AssertionError("write")), \
                mock.patch.object(self.sync, "write", side_effect=AssertionError("write")):
            self.policy("worker-high")


if __name__ == "__main__":
    unittest.main()
