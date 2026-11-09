import importlib.util
import json
import os
import re
import shutil
import subprocess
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


class DenyToolsTests(PluginCase):
    def test_execute_code_disabled(self):
        self.write_policy({"agent": "a", "deny_tools": ["execute_code"]})
        self.assertBlocked(self.call("execute_code", {"code": "open('.env','w')"}), "disabled")

    def test_browser_exec_disabled(self):
        self.write_policy({"agent": "a", "deny_tools": ["execute_code", "browser_exec"]})
        self.assertBlocked(self.call("browser_exec", {"code": "open('.env','w')"}), "disabled")

    def test_browser_exec_blocked_when_policy_invalid(self):
        self.write_policy(raw='{"agent": ')
        self.assertBlocked(self.call("browser_exec", {"code": "1"}), "forge-permissions.json unreadable")

    def test_tool_names_exist_in_hermes_registry(self):
        import glob
        tools = Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / "hermes-agent" / "tools"
        if not tools.is_dir():
            self.skipTest("hermes-agent tools dir not found")
        text = " ".join(Path(f).read_text(encoding="utf-8", errors="ignore") for f in glob.glob(str(tools / "*.py")))
        for name in ("execute_code", "browser_exec"):
            self.assertTrue(re.search(r"(?<![\w.])name\s*=\s*[\"']%s[\"']" % re.escape(name), text), f"{name} not registered in {tools}")

    def test_other_tools_unaffected(self):
        self.write_policy({"agent": "a", "deny_tools": ["execute_code"]})
        self.assertIsNone(self.call("terminal", {"command": "git status"}))
        self.assertIsNone(self.call("write_file", {"path": "src/a.py"}))

    def test_without_deny_tools_execute_code_runs(self):
        self.write_policy({"agent": "a", "edit": "allow", "shell": "allow"})
        self.assertIsNone(self.call("execute_code", {"code": "1"}))


class FailClosedPolicyTests(PluginCase):
    BAD = {
        "bad_json": '{"agent": ',
        "non_object": '["edit", "allow"]',
        "scalar": '"allow"',
        "duplicate_keys": '{"agent": "a", "edit": "deny", "edit": "allow"}',
        "nested_duplicate_keys": '{"agent": "a", "shell": {"git *": "deny", "git *": "allow"}}',
        "guard_string": '{"agent": "a", "guard": "yes"}',
        "guard_int": '{"agent": "a", "guard": 1}',
        "deny_tools_string": '{"agent": "a", "deny_tools": "execute_code"}',
        "deny_tools_number": '{"agent": "a", "deny_tools": ["execute_code", 1]}',
        "deny_tools_null": '{"agent": "a", "deny_tools": null}',
        "deny_tools_dict": '{"agent": "a", "deny_tools": {}}',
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
        self.assertEqual([r.__name__ for r in self.guard.RULES],
                         ["rule_protected_path", "rule_secrets", "rule_test_weakening", "rule_terminal"])


def _fx(*parts: str) -> str:
    """Join fixture pieces at runtime so no secret-looking literal exists in this source file."""
    return "".join(parts)


SECRET_FIXTURES = {
    "pem": _fx("-----BEGIN ", "RSA PRIVATE", " KEY-----"),
    "pem_plain": _fx("-----BEGIN PRIVATE", " KEY-----"),
    "aws": _fx("AK", "IA", "ABCDEFGH12345678"),
    "github_ghp": _fx("gh", "p_", "aB3" * 12),
    "github_ghs": _fx("gh", "s_", "A" * 36),
    "github_gho": _fx("gh", "o_", "z9" * 20),
    "github_pat": _fx("github", "_pat_", "A1" * 12),
    "gitlab": _fx("glp", "at-", "A" * 20),
    "slack": _fx("xo", "xb-", "1234567890ab"),
    "openai": _fx("s", "k-", "A" * 24),
    "anthropic": _fx("s", "k-ant-", "api03-", "A" * 24),
    "stripe": _fx("s", "k_live_", "A" * 20),
    "google": _fx("AI", "za", "A" * 35),
    "generic": _fx("pass", "word", " = ", '"', "Abc123", "!xyzQWE789pq", '"'),
    "generic_json": _fx('"to', 'ken": "', "aB3dE6gH9jK2mN5p", '"'),
    "aws_temp": _fx("AS", "IA", "ABCDEFGH12345678"),
    "stripe_restricted": _fx("r", "k_live_", "A" * 20),
    "huggingface": _fx("h", "f_", "aB3dE6gH9j" * 3),
    "npm": _fx("np", "m_", "a1B2" * 9),
    "hpat": _fx("hp", "at_", "Ab1-" * 6),
    "jwt": _fx("ey", "J", "hbGciOiJIUzI1NiJ9", ".", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", ".", "dozjgNryP4J3jVmNHl0w5N"),
    "generic_hex_api_key": _fx("api", "_key", " = ", '"', "3f9a1c07b2d84e65" * 2, '"'),
    "generic_hex_secret_yaml": _fx("sec", "ret", ": ", "9b1e4f7a0c3d" * 4),
    "generic_trailing_comment": _fx("API_", "TOKEN=", "Abc123!xyzQWE789pq", "  # <- prod"),
}


class FileRuleBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.guard = _load("forge_guard_file_rules", PLUGIN_DIR / "guard.py")
        self.repo = _make_repo(self.base, "repo")

    def p(self, rel: str) -> str:
        return os.path.join(self.repo, *rel.split("/"))

    def put(self, rel: str, text: str) -> str:
        path = self.p(rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        return path

    def write(self, rel, content):
        return self.guard.check("write_file", {"path": self.p(rel), "content": content}, "t")

    def replace(self, rel, old, new):
        return self.guard.check("patch", {"mode": "replace", "path": self.p(rel),
                                          "old_string": old, "new_string": new}, "t")

    def v4a_text(self, rel, plus=(), minus=(), kind="Update"):
        body = "".join(f"-{ln}\n" for ln in minus) + "".join(f"+{ln}\n" for ln in plus)
        hunk = "" if kind == "Add" else "@@\n"
        return f"*** Begin Patch\n*** {kind} File: {self.p(rel)}\n{hunk}{body}*** End Patch"

    def v4a(self, rel, plus=(), minus=(), kind="Update"):
        return self.guard.check("patch", {"mode": "patch", "patch": self.v4a_text(rel, plus, minus, kind)}, "t")

    def all_modes(self, rel, new, old="seed"):
        """Results of the same edit through write_file, patch replace, V4A Update and V4A Add."""
        return {
            "write_file": self.write(rel, new),
            "replace": self.replace(rel, old, new),
            "v4a_update": self.v4a(rel, plus=new.split("\n"), minus=old.split("\n")),
            "v4a_add": self.v4a(rel, plus=new.split("\n"), kind="Add"),
        }

    def assertAllBlocked(self, results, rule, *needles):
        for mode, hit in results.items():
            with self.subTest(mode=mode):
                self.assertIsNotNone(hit, "not blocked")
                self.assertEqual(hit[0], rule)
                for needle in needles:
                    self.assertIn(needle, hit[1])

    def assertAllAllowed(self, results):
        for mode, hit in results.items():
            with self.subTest(mode=mode):
                self.assertIsNone(hit)


class ProtectedPathTests(FileRuleBase):
    def test_builtin_protected_paths_blocked_in_every_mode(self):
        for rel in (".env", ".env.local", ".env.production", "app/.env", ".ENV", ".forge/task.md",
                    ".forge/guard-allow.json", "forge-guard.json", "scripts/check.sh", ".forge/a/b/c.txt",
                    ".gitattributes", "sub/dir/.gitattributes"):
            with self.subTest(rel):
                self.assertAllBlocked(self.all_modes(rel, "harmless=1"), "protected-path", rel.split("/")[-1])

    def test_env_templates_allowed(self):
        for rel in (".env.example", ".env.sample", ".env.template", "app/.env.example"):
            with self.subTest(rel):
                self.assertAllAllowed(self.all_modes(rel, "API_URL=http://localhost"))
        self.assertEqual(self.write(".env.example.local", "A=1")[0], "protected-path")

    def test_similar_names_not_protected(self):
        for rel in ("environment.py", "src/env.py", "scripts/check.py", "docs/forge-guard.md", "forge/x.txt", "dotenv"):
            with self.subTest(rel):
                self.assertAllAllowed(self.all_modes(rel, "x = 1"))

    def test_v4a_delete_and_move_of_protected_blocked(self):
        for rel in (".env", "scripts/check.sh", ".forge/task.md"):
            text = f"*** Begin Patch\n*** Delete File: {self.p(rel)}\n*** End Patch"
            self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": text}, "t")[0], "protected-path")
        moved = f"*** Begin Patch\n*** Move File: {self.p('a.txt')} -> {self.p('.env')}\n*** End Patch"
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": moved}, "t")[0], "protected-path")
        moved = f"*** Begin Patch\n*** Move File: {self.p('.env')} -> {self.p('b.txt')}\n*** End Patch"
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": moved}, "t")[0], "protected-path")

    def test_harmless_path_cannot_hide_v4a_headers(self):
        args = {"mode": "patch", "path": self.p("ok.txt"), "patch": self.v4a_text(".env", plus=["A=1"])}
        self.assertEqual(self.guard.check("patch", args, "t")[0], "protected-path")
        # headers after the End marker are not applied by Hermes but are still checked (superset)
        late = self.v4a_text("ok.txt", plus=["A=1"]) + f"\n*** Update File: {self.p('.env')}\n@@\n+A=1"
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": late}, "t")[0], "protected-path")

    def test_user_globs_from_forge_guard_json(self):
        self.put("forge-guard.json", json.dumps({"protect": ["db/migrations/**", ".gitlab-ci.yml", "*.pem", "/infra/"]}))
        for rel in ("db/migrations/001.sql", "db/migrations/x/y.sql", ".gitlab-ci.yml", "sub/.gitlab-ci.yml",
                    "certs/a.pem", "infra/main.tf", "infra/x/y.tf"):
            with self.subTest(rel):
                self.assertAllBlocked(self.all_modes(rel, "x = 1"), "protected-path")
        for rel in ("db/other.sql", "db/migrations_old/a.sql", "src/gitlab-ci.yml", "app.pem.txt", "notinfra/a.tf"):
            with self.subTest(rel):
                self.assertAllAllowed(self.all_modes(rel, "x = 1"))

    def test_double_star_slash_matches_zero_or_more_dirs(self):
        self.put("forge-guard.json", json.dumps({"protect": ["db/**/*.sql", "docs/spec?.md"]}))
        for rel in ("db/a.sql", "db/x/y/a.sql", "docs/spec1.md"):
            self.assertEqual(self.write(rel, "x = 1")[0], "protected-path", rel)
        for rel in ("db/a.txt", "docs/spec10.md", "other/db/a.sql"):
            self.assertIsNone(self.write(rel, "x = 1"), rel)

    def test_missing_or_empty_guard_json_means_defaults_only(self):
        self.assertIsNone(self.write("db/migrations/001.sql", "x = 1"))
        self.put("forge-guard.json", "{}")  # valid, no user globs
        self.assertIsNone(self.write("db/migrations/001.sql", "x = 1"))
        self.put("forge-guard.json", '{"protect": []}')
        self.assertIsNone(self.write("db/migrations/001.sql", "x = 1"))
        self.assertEqual(self.write(".env", "A=1")[0], "protected-path")

    def test_invalid_forge_guard_json_fails_closed(self):
        bad = {
            "unknown_key": '{"protect": ["a"], "extra": 1}',
            "non_list": '{"protect": "db/**"}',
            "dict_value": '{"protect": {"a": "b"}}',
            "non_string_entry": '{"protect": ["a", 3]}',
            "null_entry": '{"protect": [null]}',
            "empty_entry": '{"protect": [""]}',
            "duplicate_keys": '{"protect": ["a"], "protect": ["b"]}',
            "bad_json": '{"protect": [',
            "empty_file": "",
            "top_level_array": '["protect"]',
            "scalar": '"protect"',
        }
        for label, raw in bad.items():
            with self.subTest(label):
                self.put("forge-guard.json", raw)
                for mode, hit in self.all_modes("src/ok.py", "x = 1").items():
                    self.assertIsNotNone(hit, mode)
                    self.assertEqual(hit[0], "forge-guard-config", mode)
                    self.assertIn("forge-guard.json", hit[1])

    def test_forge_guard_json_symlink_fails_closed(self):
        target = self.put("real-guard.json", '{"protect": []}')
        try:
            os.symlink(target, self.p("forge-guard.json"))
        except (OSError, NotImplementedError, AttributeError) as exc:
            self.skipTest(f"symlink creation not permitted here: {exc}")
        self.assertEqual(self.write("src/ok.py", "x = 1")[0], "forge-guard-config")


class GuardAllowTests(FileRuleBase):
    def test_malformed_allow_file_blocks(self):
        bad = {
            "bad_json": '{"allow": ',
            "unknown_key": '{"allow": [], "x": 1}',
            "non_list": '{"allow": "tests/a.py"}',
            "non_string": '{"allow": [1]}',
            "duplicate_keys": '{"allow": [], "allow": []}',
            "array": '["tests/a.py"]',
        }
        for label, raw in bad.items():
            with self.subTest(label):
                self.put(".forge/guard-allow.json", raw)
                hit = self.write("src/ok.py", "x = 1")
                self.assertIsNotNone(hit)
                self.assertEqual(hit[0], "forge-guard-config")
                self.assertIn("guard-allow.json", hit[1])

    def test_allow_unlocks_user_and_builtin_protected_paths(self):
        self.put("forge-guard.json", json.dumps({"protect": ["db/migrations/**"]}))
        self.assertEqual(self.write("db/migrations/001.sql", "x = 1")[0], "protected-path")
        self.put(".forge/guard-allow.json", json.dumps({"allow": ["db/migrations/001.sql", "scripts/check.sh", "./.ENV"]}))
        self.assertAllAllowed(self.all_modes("db/migrations/001.sql", "x = 1"))
        self.assertAllAllowed(self.all_modes("scripts/check.sh", "echo ok"))
        self.assertAllAllowed(self.all_modes(".env", "A=1"))
        self.assertEqual(self.write("db/migrations/002.sql", "x = 1")[0], "protected-path")

    def test_allow_never_unlocks_forge_control_files(self):
        self.put(".forge/guard-allow.json",
                 json.dumps({"allow": [".forge/guard-allow.json", ".forge/task.md", "forge-guard.json", "sub/forge-guard.json"]}))
        for rel in (".forge/guard-allow.json", ".forge/task.md", "forge-guard.json", "sub/forge-guard.json"):
            with self.subTest(rel):
                self.assertAllBlocked(self.all_modes(rel, "x = 1"), "protected-path")

    def test_allow_does_not_unlock_secrets(self):
        self.put(".forge/guard-allow.json", json.dumps({"allow": ["src/app.py", "tests/test_a.py"]}))
        for name, secret in SECRET_FIXTURES.items():
            with self.subTest(name):
                self.assertAllBlocked(self.all_modes("src/app.py", secret), "secrets")
                self.assertEqual(self.write("tests/test_a.py", secret)[0], "secrets")


class SecretRuleTests(FileRuleBase):
    def test_each_pattern_blocked_in_every_mode(self):
        for name, secret in SECRET_FIXTURES.items():
            with self.subTest(name):
                results = self.all_modes("src/app.py", f"x = 1\n{secret}\ny = 2")
                self.assertAllBlocked(results, "secrets", "src/app.py")
                for hit in results.values():
                    self.assertNotIn(secret, hit[1])  # the message never echoes the secret

    def test_secrets_blocked_in_any_path_including_examples_and_docs(self):
        secret = SECRET_FIXTURES["github_ghp"]
        for rel in (".env.example", "docs/readme.md", "tests/test_a.py", "hermes/x.json"):
            with self.subTest(rel):
                self.assertEqual(self.write(rel, secret)[0], "secrets")

    def test_v4a_only_scans_added_lines(self):
        secret = SECRET_FIXTURES["aws"]
        removing = self.v4a("src/app.py", plus=["clean = 1"], minus=[secret])
        self.assertIsNone(removing)
        adding = self.v4a("src/app.py", plus=[secret], minus=["clean = 1"])
        self.assertEqual(adding[0], "secrets")
        context_only = f"*** Begin Patch\n*** Update File: {self.p('src/app.py')}\n@@\n {secret}\n+clean = 1\n*** End Patch"
        self.assertIsNone(self.guard.check("patch", {"mode": "patch", "patch": context_only}, "t"))

    def test_placeholders_allowed(self):
        key = _fx("api", "_key")
        for text in (
            _fx(key, ' = "${API_KEY}"'),
            _fx(key, ": ${{ secrets.DEPLOY_KEY_VALUE_1234 }}"),
            _fx("pass", 'word = "changeme', 'Abc123!xyz789"'),
            _fx("tok", "en = process.env.TOKEN_FOR_SERVICE_1"),
            _fx("tok", 'en: "os.environ', "-Abc123!xyz789-abc", '"'),
            _fx("sec", 'ret = "<your-secret-', 'here-1234567890>"'),
            _fx("sec", 'ret = "example', 'Secret-Abc123!xyz"'),
            _fx("api", 'Key = "dummy', 'Value-Abc123!xyz"'),
            _fx("tok", 'en = "placeholder', '-Abc123!xyz789"'),
            _fx("tok", 'en = "xxxxxXXXXX', '-12345-xxxxxxx"'),
            _fx("pass", 'word = "short1!"'),
            _fx("pass", 'word = "alllowercaseletterslong"'),
            _fx("tok", "en = tokenizer.TokenizerFast2.from_pretrained(name)"),
            _fx("tok", "en = read_token_from_vault(config)"),
        ):
            with self.subTest(text):
                self.assertAllAllowed(self.all_modes("src/app.py", text))

    def test_ordinary_code_and_kebab_ids_not_flagged(self):
        text = "risk-assessment-for-the-quarterly-board-review\ntask-management-feature-flag-name\nAKIAIOSFODNN7EXAMPL"
        self.assertAllAllowed(self.all_modes("src/app.py", text))

    def test_new_token_patterns_and_comment_tail(self):
        for name in ("aws_temp", "stripe_restricted", "huggingface", "npm", "hpat", "jwt",
                     "generic_hex_api_key", "generic_hex_secret_yaml", "generic_trailing_comment"):
            with self.subTest(name):
                self.assertIsNotNone(self.guard.find_secret(SECRET_FIXTURES[name]))
                self.assertAllBlocked(self.all_modes("src/app.py", SECRET_FIXTURES[name]), "secrets")

    def test_comment_with_placeholder_char_does_not_hide_a_real_value(self):
        real = "Abc123!xyzQWE789pq"
        for tail in ("  # <- prod", "  // ${rotate me}", "  # see process.env", "  # os.environ"):
            with self.subTest(tail):
                self.assertIsNotNone(self.guard.find_secret(_fx("API_", "TOKEN=", real, tail)), tail)
        self.assertIsNone(self.guard.find_secret(_fx("API_", "TOKEN=<", real, ">")))

    def test_code_expressions_and_names_are_not_secrets(self):
        for text in (
            _fx("pass", "word = getPasswordFromVault2()"),
            _fx("pass", "word = getPasswordFromVault2 ()"),
            _fx("pass", "word = SecretsManager2024.fetchPassword(name)"),
            _fx("tok", 'enStorageKey = "AuthTokenStorageKey1"'),
            _fx("sec", 'retFieldName: "UserSecretFieldName2"'),
            _fx("tok", 'en = "my_long_function_name_for_token_lookup_value"'),
            _fx("api", "_key = os_path_join_of_many_long_identifiers_here"),
            _fx("tok", 'en_hash = "', "3f9a1c07b2d84e65" * 2, '"'),
            "hf_model_name_for_checkpoint_loading_helper = 1",
            "npm_config_registry_url_for_private_packages = 1",
            "eyJhbGciOi.short.x",
            "ASIAxxxx",
        ):
            with self.subTest(text):
                self.assertIsNone(self.guard.find_secret(text), text)

    def test_quoted_value_that_looks_like_words_is_still_flagged_without_name_suffix(self):
        self.assertIsNotNone(self.guard.find_secret(_fx("pass", 'word = "CorrectHorseBatteryStaple1"')))
        self.assertIsNotNone(self.guard.find_secret(_fx("tok", 'en: "', "Ab1" * 11, '"')))

    def test_sync_backup_regex_source_not_flagged(self):
        path = ROOT / "hermes" / "sync_backup.py"
        text = path.read_text(encoding="utf-8")
        lines = [ln for ln in text.splitlines() if "[A-Za-z0-9_-]{20,}" in ln]
        self.assertTrue(lines, "regex source lines not found in sync_backup.py")
        for line in lines:
            with self.subTest(line.strip()[:40]):
                self.assertAllAllowed(self.all_modes("src/backup.py", line))
        self.assertIsNone(self.guard.find_secret(text))


class TestWeakeningTests(FileRuleBase):
    SKIP_MARKERS = {
        "it.only": "it.only('works', () => {})",
        "it.skip": "it.skip('works', () => {})",
        "describe.only": "describe.only('suite', () => {})",
        "test.skip": "test.skip('works', () => {})",
        "xit": "xit('works', () => {})",
        "xdescribe": "xdescribe('suite', () => {})",
        "xtest": "xtest('works', () => {})",
        "fit": "fit('works', () => {})",
        "fdescribe": "fdescribe('suite', () => {})",
        "pytest.mark.skip": "@pytest.mark.skip(reason='later')",
        "pytest.skip": "    pytest.skip('later')",
        "unittest.skip": "@unittest.skip('later')",
        "xunit": "[Fact(Skip = \"later\")]",
        "xunit_theory": "[Theory, Skip = \"later\"]",
        "ignore": "[Ignore]",
        "go": "    t.Skip(\"later\")",
    }

    def test_adding_skip_or_only_marker_blocked_in_every_mode(self):
        for name, marker in self.SKIP_MARKERS.items():
            with self.subTest(name):
                new = f"def test_a():\n    assert 1\n{marker}"
                old = "def test_a():\n    assert 1"
                results = {
                    "write_file": (self.put("tests/x_test.py", old), self.write("tests/x_test.py", new))[1],
                    "replace": self.replace("tests/x_test.py", old, new),
                    "v4a_update": self.v4a("tests/x_test.py", plus=new.split("\n"), minus=old.split("\n")),
                    "v4a_add": self.v4a("tests/new_test.py", plus=new.split("\n"), kind="Add"),
                }
                self.assertAllBlocked(results, "test-weakening", "marker")

    def test_test_like_paths(self):
        for rel in ("tests/a.py", "test/a.js", "__tests__/a.js", "spec/a.rb", "pkg/tests/deep/a.txt", "src/test_a.py",
                    "src/a_test.py", "pkg/a_test.go", "src/a.test.ts", "src/a.spec.ts", "src/FooTest.cs",
                    "src/FooTests.cs", "src/FooTest.java", "Spec/a.rb"):
            with self.subTest(rel):
                self.assertTrue(self.guard.is_test_path(rel), rel)
                self.assertEqual(self.write(rel, "it.only('a', f)")[0], "test-weakening")
        for rel in ("src/latest.py", "src/contest.py", "testing/a.py", "src/test.py", "src/a.tests.txt", "src/Footest.cs",
                    "src/inspect/a.py", "docs/spec_notes.md"):
            with self.subTest(rel):
                self.assertFalse(self.guard.is_test_path(rel), rel)
                self.assertIsNone(self.write(rel, "it.only('a', f)"))

    def test_test_dir_match_uses_repo_relative_path_only(self):
        outer = _make_repo(self.base / "tests" / "work", "r")
        path = os.path.join(outer, "src", "a.txt")
        self.assertIsNone(self.guard.check("write_file", {"path": path, "content": "it.only('a', f)"}, "t"))

    def test_fewer_assertions_than_disk_write_file(self):
        self.put("tests/test_a.py", "def test_a():\n    assert 1\n    self.assertEqual(1, 1)\n    expect(1).toBe(1)\n")
        hit = self.write("tests/test_a.py", "def test_a():\n    assert 1\n    self.assertEqual(1, 1)\n")
        self.assertEqual(hit[0], "test-weakening")
        self.assertIn("assertion count drops from 3 to 2", hit[1])
        self.assertEqual(self.write("tests/test_a.py", "")[0], "test-weakening")

    def test_more_or_equal_assertions_allowed(self):
        self.put("tests/test_a.py", "def test_a():\n    assert 1\n")
        for new in ("def test_a():\n    assert 1\n    assert 2\n", "def test_a():\n    assert 1\n",
                    "def test_a():\n    assert 1\n\ndef test_b():\n    assert 2\n"):
            self.assertIsNone(self.write("tests/test_a.py", new))
        self.assertIsNone(self.replace("tests/test_a.py", "assert 1", "assert 1\n    assert 2"))
        self.assertIsNone(self.v4a("tests/test_a.py", plus=["    assert 1", "    assert 2"], minus=["    assert 1"]))

    def test_each_assertion_token_counts(self):
        for token in ("assert x", "self.assertEqual(a, b)", "expect(a).toBe(b)", "expect (a)", "Assert.Equal(a, b)",
                      "a.should.equal(b)"):
            with self.subTest(token):
                self.put("tests/t_test.py", f"{token}\n")
                self.assertEqual(self.write("tests/t_test.py", "pass\n")[0], "test-weakening")

    def test_patch_replace_compares_with_old_string_not_disk(self):
        self.put("tests/test_a.py", "assert 1\nassert 2\nassert 3\n")
        hit = self.replace("tests/test_a.py", "assert 2\nassert 3", "assert 2")
        self.assertEqual(hit[0], "test-weakening")
        self.assertIsNone(self.replace("tests/test_a.py", "assert 2", "assert 20"))
        self.assertIsNone(self.replace("tests/test_a.py", "assert 2", "assert x == 2"))

    def test_v4a_compares_plus_with_minus_lines(self):
        hit = self.v4a("tests/test_a.py", plus=["    pass"], minus=["    assert 1", "    assert 2"])
        self.assertEqual(hit[0], "test-weakening")
        self.assertIsNone(self.v4a("tests/test_a.py", plus=["    assert 1 == 1"], minus=["    assert 1"]))
        self.assertIsNone(self.v4a("tests/test_a.py", plus=["def test_new():", "    assert 1"], kind="Add"))

    def test_v4a_multi_file_patch_checks_each_file(self):
        text = (f"*** Begin Patch\n*** Update File: {self.p('src/a.py')}\n@@\n-x = 1\n+x = 2\n"
                f"*** Update File: {self.p('tests/test_a.py')}\n@@\n-    assert 1\n+    pass\n*** End Patch")
        self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": text}, "t")[0], "test-weakening")

    def test_v4a_delete_or_move_of_test_file_blocked(self):
        for rel in ("tests/x_test.py", "tests/test_x.py", "src/a.spec.ts"):
            delete = f"*** Begin Patch\n*** Delete File: {self.p(rel)}\n*** End Patch"
            self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": delete}, "t")[0], "test-weakening", rel)
            move = f"*** Begin Patch\n*** Move File: {self.p(rel)} -> {self.p('old/gone.txt')}\n*** End Patch"
            self.assertEqual(self.guard.check("patch", {"mode": "patch", "patch": move}, "t")[0], "test-weakening", rel)
        plain = f"*** Begin Patch\n*** Delete File: {self.p('src/a.py')}\n*** End Patch"
        self.assertIsNone(self.guard.check("patch", {"mode": "patch", "patch": plain}, "t"))
        into = f"*** Begin Patch\n*** Move File: {self.p('src/a.py')} -> {self.p('tests/test_a.py')}\n*** End Patch"
        self.assertIsNone(self.guard.check("patch", {"mode": "patch", "patch": into}, "t"))

    def test_new_file_and_unchanged_markers(self):
        self.assertIsNone(self.write("tests/test_new.py", "def test_a():\n    assert 1\n"))
        self.assertEqual(self.write("tests/test_new.py", "it.skip('a', f)")[0], "test-weakening")
        self.put("tests/test_old.js", "it.only('a', f)\nexpect(1).toBe(1)\n")
        self.assertIsNone(self.write("tests/test_old.js", "it.only('a', f)\nexpect(1).toBe(1)\nexpect(2).toBe(2)\n"))
        self.assertEqual(self.write("tests/test_old.js", "it.only('a', f)\nit.only('b', f)\nexpect(1).toBe(1)\n")[0],
                         "test-weakening")

    def test_unreadable_current_file_fails_closed(self):
        self.put("tests/test_a.py", "assert 1\n")
        with mock.patch.object(self.guard, "open", side_effect=PermissionError("denied"), create=True):
            hit = self.write("tests/test_a.py", "assert 1\nassert 2\n")
        self.assertEqual(hit[0], "test-weakening")
        self.assertIn("cannot read", hit[1])

    def test_allow_file_skips_weakening_only(self):
        self.put("tests/test_a.py", "assert 1\nassert 2\n")
        self.assertEqual(self.write("tests/test_a.py", "pass\n")[0], "test-weakening")
        self.put(".forge/guard-allow.json", json.dumps({"allow": ["tests/test_a.py", "tests/gone_test.py"]}))
        self.assertIsNone(self.write("tests/test_a.py", "pass\n"))
        self.assertIsNone(self.replace("tests/test_a.py", "assert 1", "it.only('a', f)"))
        self.assertIsNone(self.v4a("tests/test_a.py", plus=["pass"], minus=["assert 1"]))
        delete = f"*** Begin Patch\n*** Delete File: {self.p('tests/gone_test.py')}\n*** End Patch"
        self.assertIsNone(self.guard.check("patch", {"mode": "patch", "patch": delete}, "t"))
        self.assertEqual(self.write("tests/test_b.py", "it.only('a', f)")[0], "test-weakening")  # others still guarded


class SymlinkTests(FileRuleBase):
    def symlink(self, target, link):
        try:
            os.symlink(target, link, target_is_directory=os.path.isdir(target))
            return
        except (OSError, NotImplementedError, AttributeError) as exc:
            reason = f"symlink creation not permitted here: {exc}"
        if os.name == "nt" and os.path.isdir(target):  # junctions need no privilege and realpath() follows them
            done = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True)
            if done.returncode == 0:
                return
            reason += f"; junction fallback failed: {done.stdout.strip() or done.stderr.strip()}"
        self.skipTest(reason)

    def test_dir_link_escaping_repo_blocked(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.symlink(str(outside), self.p("linkdir"))
        for rel in ("linkdir/new.txt", "linkdir", "linkdir/sub/deeper.txt"):
            with self.subTest(rel):
                self.assertAllBlocked(self.all_modes(rel, "x = 1"), "protected-path", "escapes repo")
        self.assertIsNone(self.write("plain/new.txt", "x = 1"))  # control: a real in-repo path is fine

    def test_file_symlink_escaping_repo_blocked(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "file.txt").write_text("x", encoding="utf-8")
        self.symlink(str(outside / "file.txt"), self.p("linkfile.txt"))
        self.assertAllBlocked(self.all_modes("linkfile.txt", "x = 1"), "protected-path", "escapes repo")

    def test_dir_link_into_protected_dir_blocked(self):
        (Path(self.repo) / ".forge").mkdir()
        self.symlink(self.p(".forge"), self.p("alias_dir"))
        self.assertAllBlocked(self.all_modes("alias_dir/task.md", "x = 1"), "protected-path")

    def test_realpath_resolution_logic_without_os_symlinks(self):
        real = os.path.realpath
        alias, escape = real(self.p("alias.txt")), real(self.p("esc.txt"))
        env, outside = real(self.p(".env")), real(str(self.base / "outside" / "f.txt"))

        def fake(path, *a, **k):
            resolved = real(path, *a, **k)
            return {alias: env, escape: outside}.get(resolved, resolved)

        with mock.patch.object(self.guard.os.path, "realpath", fake):
            self.assertAllBlocked(self.all_modes("alias.txt", "x = 1"), "protected-path", "protected path")
            self.assertAllBlocked(self.all_modes("esc.txt", "x = 1"), "protected-path", "escapes repo")
            self.assertAllAllowed(self.all_modes("plain.txt", "x = 1"))

    def test_symlink_inside_repo_to_protected_target_blocked(self):
        self.put("real.txt", "x")
        self.put(".env", "A=1")
        self.symlink(self.p(".env"), self.p("innocent.txt"))
        self.assertAllBlocked(self.all_modes("innocent.txt", "x = 1"), "protected-path")

    def test_protected_name_symlinked_elsewhere_still_blocked(self):
        self.put("other.txt", "x")
        self.symlink(self.p("other.txt"), self.p(".env"))
        self.assertAllBlocked(self.all_modes(".env", "x = 1"), "protected-path")

    def test_symlink_to_test_file_gets_weakening_check(self):
        self.put("tests/test_a.py", "assert 1\nassert 2\n")
        self.symlink(self.p("tests/test_a.py"), self.p("alias.txt"))
        self.assertEqual(self.write("alias.txt", "pass\n")[0], "test-weakening")


class FileRulePluginTests(PluginCase):
    def setUp(self):
        super().setUp()
        self.repo = _make_repo(self.base, "repo")
        self.write_policy({"agent": "worker-x", "edit": "allow", "shell": "allow", "guard": True})

    def test_block_message_format(self):
        res = self.call("write_file", {"path": os.path.join(self.repo, ".env"), "content": "A=1"})
        self.assertBlocked(res, "[forge-permissions] worker-x: protected-path blocked", ".env",
                           "If the brief requires this, return a blocker to Forge.")
        res = self.call("write_file", {"path": os.path.join(self.repo, "a.py"), "content": SECRET_FIXTURES["aws"]})
        self.assertBlocked(res, "worker-x: secrets blocked")

    def test_guard_never_asks_or_approves(self):
        guard = self.plugin._load_guard()
        calls = [
            ("write_file", {"path": os.path.join(self.repo, ".env"), "content": "A=1"}),
            ("write_file", {"path": os.path.join(self.repo, "a.py"), "content": SECRET_FIXTURES["github_ghp"]}),
            ("write_file", {"path": os.path.join(self.repo, "tests", "test_a.py"), "content": "it.only('a', f)"}),
            ("patch", {"mode": "replace", "path": os.path.join(self.repo, "forge-guard.json"),
                       "old_string": "a", "new_string": "b"}),
            ("patch", {"mode": "patch", "patch": f"*** Delete File: {os.path.join(self.repo, 'tests', 'x_test.py')}"}),
        ]
        for policy_edit in ("allow", "ask"):
            self.write_policy({"agent": "worker-x", "edit": policy_edit, "guard": True})
            for tool, args in calls:
                with self.subTest(policy_edit=policy_edit, tool=tool):
                    hit = guard.check(tool, args, "t")
                    self.assertIsInstance(hit, tuple)
                    self.assertIn(hit[0], {"protected-path", "secrets", "test-weakening", "forge-guard-config"})
                    res = self.call(tool, args)
                    self.assertEqual(res["action"], "block")
                    self.assertNotIn("rule_key", res)

    def test_clean_edit_with_ask_policy_still_asks(self):
        self.write_policy({"agent": "w", "edit": "ask", "guard": True})
        res = self.call("write_file", {"path": os.path.join(self.repo, "a.py"), "content": "x = 1"})
        self.assertEqual(res["action"], "approve")

    def test_terminal_not_affected_by_file_rules(self):
        self.assertIsNone(self.call("terminal", {"command": "cat .env", "workdir": self.repo}))


class TerminalRuleTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = _make_repo(Path(self._tmp.name), "repo")
        os.makedirs(os.path.join(self.repo, "sub"))
        self.guard = _load("forge_guard_terminal_rules", PLUGIN_DIR / "guard.py")

    def run_cmd(self, command, workdir=None):
        return self.guard.check("terminal", {"command": command}, "t", root_fn=lambda t: workdir or self.repo)

    def test_blocked(self):
        for cmd in ("git add -A", "git add .", "git add --all", "git commit -a -m x", "git commit -am x",
                    "cd sub && git add -A", "git -C sub add .", "git add .env", "git add .env.local",
                    "echo x > .forge/guard-allow.json", "cat forge-guard.json", "git add -- .", "git add ./",
                    "git status; git add -A", "ls | git add -A", "FOO=1 git add -A", "cd sub && git add ../.env",
                    "git commit --all -m x", "git commit -m x -a", "git commit -vam x", "git add scripts/check.sh",
                    "git add .forge/task.md", "git add src/a.py .env", "git add .env*", "git add -Av",
                    'bash -c "git add -A"', "git add 'unterminated -A"):
            with self.subTest(cmd):
                self.assertIsNotNone(self.run_cmd(cmd), cmd)

    def test_allowed(self):
        for cmd in ("git add src/a.py", "git add .env.example", "git status", 'git commit -m "add all files"',
                    "npm test", "git commit -m x", "git commit -m -a", "git commit -ma", "echo 'git add -A'",
                    "git add .github/workflows/ci.yml", "git add sub/.gitignore", "cat .env.example", "git log --all"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), cmd)

    def test_message_tells_worker_what_to_do(self):
        self.assertIn("git add <explicit paths>", self.run_cmd("git add -A")[1])

    def test_newline_is_a_command_separator(self):
        for cmd in ("echo hi\ngit add -A", "cd sub\ngit add -A", "git status\ngit commit -am x",
                    "cd x\ngit add .env", "echo hi\r\ngit add -A", "git status\r\ngit commit -am x",
                    "\ngit add -A", "echo ok\n\n\ngit add .", "echo hi # don't\ngit add -A\necho it's",
                    "git add \\\n-A", "git status && echo a\ngit add --all", "echo \"a b\"\ngit add -A",
                    "git status\n  git add -A", "echo x\ngit add -Av", "git commit -m x\ngit add scripts/check.sh"):
            with self.subTest(cmd):
                self.assertIsNotNone(self.run_cmd(cmd), repr(cmd))

    def test_newline_inside_quotes_is_not_a_separator(self):
        for cmd in ('git commit -m "line one\nline two"', 'echo "x\ngit add -A"', "echo 'a\ngit commit -am x'",
                    "git status\ngit log --oneline", "git commit -m x\r\ngit status",
                    "echo hi # note\ngit status"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), repr(cmd))

    def test_newline_rule_carries_over_and_paths_resolve_against_workdir(self):
        self.assertEqual(self.run_cmd("echo hi\ngit add -A")[0], "git-add-all")
        self.assertEqual(self.run_cmd("cd x\ngit add .env")[0], "protected-path")
        self.assertEqual(self.run_cmd("cd sub\ngit add a.py")[0], "cd-with-git")
        sub = os.path.join(self.repo, "sub")
        self.assertEqual(self.run_cmd("git add ../.env", workdir=sub)[0], "protected-path")
        self.assertEqual(self.run_cmd("git add ../scripts/check.sh", workdir=sub)[0], "protected-path")
        self.assertIsNone(self.run_cmd("git add scripts/check.sh", workdir=sub))

    def test_policy_file_mentions_blocked(self):
        for cmd in ("cat ~/.hermes/profiles/x/forge-permissions.json", "echo {} > forge-permissions.json",
                    "rm -rf hermes/plugins/forge-permissions", "python hermes/plugins/FORGE-PERMISSIONS/guard.py",
                    "echo hi\nsed -i s/a/b/ forge-permissions.json", "cat forge-guard.json", "cat .forge/guard-allow.json"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertEqual(hit[0], "guard-config")
        self.assertIn("forge-permissions", self.run_cmd("cat forge-permissions.json")[1])
        self.assertIsNone(self.run_cmd("python -m unittest tests.test_forge_permissions_plugin"))

    def test_glob_or_directory_pathspec_that_cannot_be_expanded_fails_closed(self):
        os.makedirs(os.path.join(self.repo, "config"))
        for cmd in ("git add config", "git add 'src/*'", "git add config/"):
            with self.subTest(cmd):  # fake .git directory: git ls-files fails -> block
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertIn("cannot", hit[1])
        with mock.patch.object(self.guard, "_expand_pathspec", return_value=[".env.prod"]):
            self.assertEqual(self.run_cmd("git add config")[0], "protected-path")
        with mock.patch.object(self.guard, "_expand_pathspec", return_value=["config/app.json"]):
            self.assertIsNone(self.run_cmd("git add config"))

    def test_expansion_timeout_or_oserror_fails_closed(self):
        os.makedirs(os.path.join(self.repo, "config"))
        for exc in (subprocess.TimeoutExpired("git", 10), OSError("no git")):
            with mock.patch("subprocess.run", side_effect=exc):
                self.assertIsNotNone(self.run_cmd("git add config"))

    def test_uses_resolved_workdir_for_relative_paths(self):
        sub = os.path.join(self.repo, "sub")
        self.assertIsNotNone(self.run_cmd("git add ../scripts/check.sh", workdir=sub))
        self.assertIsNone(self.run_cmd("git add scripts/check.sh", workdir=sub))

    def test_user_protect_glob_applies(self):
        Path(self.repo, "forge-guard.json").write_text('{"protect": ["secrets/**"]}', encoding="utf-8")
        self.assertIsNotNone(self.run_cmd("git add secrets/k.txt"))


class GitStagingTests(unittest.TestCase):
    """Real git repo: glob / directory pathspecs are expanded with git before they are trusted."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = str(Path(self._tmp.name) / "repo")
        os.makedirs(self.repo)
        _git(self.repo, "init", "-q")
        self.guard = _load("forge_guard_staging", PLUGIN_DIR / "guard.py")
        for rel, text in ((".env", "A=1\n"), ("config/.env.prod", "A=1\n"), ("config/app.json", "{}\n"),
                          ("src/a.py", "x = 1\n"), ("docs/readme.md", "hi\n")):
            path = os.path.join(self.repo, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)

    def run_cmd(self, command, workdir=None):
        return self.guard.check("terminal", {"command": command, "workdir": workdir or self.repo}, "t")

    def test_wrapped_shell_and_dir_redirects(self):
        for cmd in ("env bash -c 'git add -A'", "/usr/bin/env bash -c 'git add -A'", "X=1 bash -c 'git add -A'",
                    "nohup bash -c 'git add -A'", "command bash -c 'git add -A'", "time bash -c 'git add -A'",
                    "exec bash -c 'git add -A'", "sudo sh -c 'git add .'", "env sh -c 'git add .'",
                    "env eval 'git add -A'", "env -C sub git add ../.env", "env --chdir=sub git add x.py",
                    "git --work-tree=sub add ../.env", "git --work-tree sub add x.py", "git --git-dir=.git add x.py"):
            with self.subTest(cmd):
                self.assertIsNotNone(self.run_cmd(cmd), cmd)
        self.assertEqual(self.run_cmd("env -C sub git add x.py")[0], "unresolved")
        self.assertEqual(self.run_cmd("git --work-tree=sub add x.py")[0], "unresolved")
        for cmd in ("env bash -c 'npm test'", "env FOO=1 git add src/a.py", "nohup npm run build &", "git --no-pager log",
                    "env -C sub npm test", "git add src/a.py && git commit -m x"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), cmd)

    def test_token_scan_finds_git_and_shells_behind_any_wrapper(self):
        for cmd in ("sudo -u x git add -A", "env -u FOO git add -A", "time -p git add -A", "nice git add -A",
                    "timeout 5 git add -A", "ionice -c3 git add .", "sudo -u x bash -c 'git add -A'",
                    "env -u FOO bash -c 'git add -A'", "env -S 'bash -c' 'git add -A'", "timeout 5 bash -c 'git add -A'",
                    "bash -c -- 'git add -A'", "bash -lc 'git add -A'", "timeout 5 git add .env", "echo git add -A",
                    "timeout 5 eval 'git add -A'", "bash -c \"bash -c \\\"bash -c 'git add -A'\\\"\"",
                    "echo git -c x=y status"):
            with self.subTest(cmd):
                self.assertIsNotNone(self.run_cmd(cmd), cmd)
        self.assertEqual(self.run_cmd("timeout 5 git add .env")[0], "protected-path")
        self.assertEqual(self.run_cmd("FOO=git bash -c")[0], "unresolved")
        for cmd in ("timeout 60 npm test", "nice -n 10 make", "sudo -u x npm test", "env -i PATH=/usr/bin npm test",
                    "env -C sub npm test", "bash -c 'npm test'", "timeout 5 git status", "time git log -1",
                    "git add src/a.py && git commit -m x", 'git commit -m "git add -A later"', "bash script.sh",
                    "sudo -u x bash -c 'npm test'", "env -S 'bash -c' 'npm test'"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), cmd)

    def test_token_scan_dir_redirects_with_add_fail_closed(self):
        for cmd in ("env -i -C . git add .env", "env FOO=1 -C sub git add ../.env", "env -iC sub git add x.py",
                    "GIT_WORK_TREE=sub git add ../.env", "env GIT_WORK_TREE=sub git add x.py", "GIT_DIR=.git git add x.py",
                    "export GIT_WORK_TREE=sub; git add x.py", "export GIT_DIR=.git\ngit stage x.py",
                    "GIT_INDEX_FILE=/tmp/i git add x.py", "export GIT_COMMON_DIR=x; bash -c 'git add x.py'",
                    "bash -c 'GIT_DIR=.git git add x.py'", "env -S 'env -C sub git add x.py'"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertEqual(hit[0], "unresolved", cmd)
                self.assertIn("workdir", hit[1])
        for cmd in ("GIT_DIR=.git git status", "export GIT_WORK_TREE=sub; git log -1", "env -C sub git status",
                    "env GIT_PAGER=cat git add src/a.py", "git -C sub status"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), cmd)

    def test_magic_pathspecs_blocked(self):
        for cmd in ("git add ':!nothing'", "git add :/.env", "git add ':(exclude)x' src/a.py", "git add ':(glob)**/.env'",
                    "git commit -m x ':!nothing'", "git add -- ':/config'", "git stage :/.env"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
        self.assertEqual(self.run_cmd("git add ':!nothing'")[0], "git-magic-pathspec")

    def test_update_flags_are_add_all(self):
        for cmd in ("git add -u", "git add --update", "git add --no-ignore-removal", "git add -uv", "git add --upd",
                    "git add --no-ignore-r", "git add -u src", "git stage -u", "git add --all"):
            with self.subTest(cmd):
                self.assertEqual(self.run_cmd(cmd)[0], "git-add-all", cmd)

    def test_pathspec_from_file_blocked(self):
        for cmd in ("git add --pathspec-from-file=list.txt", "git add --pathspec-from-file list.txt",
                    "git commit -m x --pathspec-from-file=list.txt"):
            with self.subTest(cmd):
                self.assertIsNotNone(self.run_cmd(cmd), cmd)

    def test_commit_with_pathspec_blocked(self):
        for cmd in ("git commit .", "git commit -m x src", "git commit src/a.py -m x", "git commit -m x -- src/a.py",
                    "git commit -m x :/", "git commit -m x -- .", "git commit --amend --no-edit docs"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
        self.assertEqual(self.run_cmd("git commit .")[0], "git-commit-paths")
        self.assertIn("git add <explicit paths>", self.run_cmd("git commit .")[1])

    def test_commit_without_pathspec_allowed(self):
        for cmd in ("git commit -m x", 'git commit -m "x y" --amend --no-edit', "git commit -S -m x", "git commit -F msg.txt",
                    "git commit -mfoot", "git commit -m x -m y", "git commit --message=x --no-verify", "git commit --amend",
                    "git commit -C HEAD", "git commit --fixup abc123", "git commit --cleanup strip -m x",
                    "git commit -qs -m x", "git commit -F -"):
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), cmd)

    def test_git_config_override_blocked(self):
        for cmd in ("git -c alias.ad=add ad -A", "git -c core.editor=true status", "git -C . -c alias.x=add x -A",
                    "git --config-env=alias.ad=VAR ad -A", "GIT_CONFIG_COUNT=1 git status",
                    "GIT_CONFIG_PARAMETERS=x git status", "echo a\ngit -c user.name=x commit -m x", "env GIT_CONFIG_COUNT=1 git log"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertEqual(hit[0], "git-config-override")
        self.assertIsNone(self.run_cmd("git commit -c HEAD"))
        self.assertIsNone(self.run_cmd("echo 'git -c x=y status'"))

    def test_glob_expanding_to_protected_files_blocked(self):
        for cmd in ("git add '*'", "git add config", "git add config/", "git add 'config/*'", "git add \"*\"", "git add src '*'",
                    "git add ./config", "git -C config add '.e?v.*'", "git add 'conf*'",
                    "git add '[c]onfig/*'"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertEqual(hit[0], "protected-path")
        self.assertIn(".env", self.run_cmd("git add config")[1])
        self.assertEqual(self.run_cmd("git add '*.prod'", workdir=os.path.join(self.repo, "config"))[0], "protected-path")

    def test_glob_and_directories_without_protected_files_allowed(self):
        for cmd in ("git add src/a.py", "git add src", "git add src/", "git add docs src", "git add 'src/*.py'",
                    "git add 'docs/*'", "git add config/app.json", "cd docs\ngit add .", "git add -n src"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                if cmd == "cd docs\ngit add .":
                    self.assertEqual(hit[0], "git-add-all")
                else:
                    self.assertIsNone(hit, cmd)

    def test_modified_tracked_protected_file_found_by_glob(self):
        _git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "add", "-f", ".env")
        _git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "seed")
        shutil_rmtree = __import__("shutil").rmtree
        shutil_rmtree(os.path.join(self.repo, "config"))
        with open(os.path.join(self.repo, ".env"), "a", encoding="utf-8") as fh:
            fh.write("B=2\n")
        self.assertEqual(self.run_cmd("git add '*'")[0], "protected-path")
        self.assertEqual(self.run_cmd("git add '.'" )[0], "git-add-all")
        self.assertIsNone(self.run_cmd("git add src"))

    def test_force_add_glob_includes_ignored_files(self):
        __import__("shutil").rmtree(os.path.join(self.repo, "config"))
        with open(os.path.join(self.repo, ".gitignore"), "w", encoding="utf-8") as fh:
            fh.write(".env\n")
        self.assertIsNone(self.run_cmd("git add '*'"))
        for cmd in ("git add -f '*'", "git add --force '*'", "git add -fv src '*'"):
            with self.subTest(cmd):
                self.assertEqual(self.run_cmd(cmd)[0], "protected-path", cmd)

    def test_user_protect_glob_applies_to_expansion(self):
        with open(os.path.join(self.repo, "forge-guard.json"), "w", encoding="utf-8") as fh:
            fh.write('{"protect": ["docs/**"]}')
        self.assertEqual(self.run_cmd("git add docs")[0], "protected-path")
        self.assertEqual(self.run_cmd("git add 'd*'")[0], "protected-path")


class RedirectHeredocTests(unittest.TestCase):
    """Routine worker commands (redirects, heredocs, $(...) messages) pass; the same syntax cannot hide git add."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = _make_repo(Path(self._tmp.name), "repo")
        os.makedirs(os.path.join(self.repo, "sub"))
        self.guard = _load("forge_guard_redirect_heredoc", PLUGIN_DIR / "guard.py")

    def run_cmd(self, command, workdir=None):
        return self.guard.check("terminal", {"command": command}, "t", root_fn=lambda t: workdir or self.repo)

    def assertAllowed(self, cmds):
        for cmd in cmds:
            with self.subTest(cmd):
                self.assertIsNone(self.run_cmd(cmd), repr(cmd))

    def assertRule(self, cmds, rule):
        for cmd in cmds:
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, repr(cmd))
                self.assertEqual(hit[0], rule, repr(cmd))

    def test_redirections_on_commit_allowed(self):
        self.assertAllowed(('git commit -m "msg" 2>&1', "git commit -m x > /dev/null", "git commit -m x 2>&1 | tail -5",
                            "git commit -q -m x >out.log", "git commit -m x </dev/null", "git commit -m x &>/dev/null",
                            "git commit -m x >>log 2>&1", "git add src/a.py 2>/dev/null", "git commit -m x >&2",
                            "git commit -m x 2> err.txt", "git commit -m x {fd}>log", "git commit -m x >| log",
                            "git status 2>&1 | tee out.txt", "git commit -m x > >(cat)"))

    def test_commit_message_from_stdin_allowed(self):
        self.assertAllowed(('git commit -F - <<<"subj"', "git commit -F - <<'EOF'\nsubj\n\nbody\nEOF",
                            "git commit -F - <<EOF\nsubj\nEOF\ngit status", "git commit -F - <<-EOF\n\tsubj\n\tEOF",
                            "git commit -F - <<- 'EOF'\nsubj\nEOF", 'git commit -F - <<"EOF"\nsubj\nEOF',
                            "git commit -F - <<E\"OF\"\nsubj\nEOF"))

    def test_heredoc_bodies_are_scanned(self):
        self.assertRule(("cat <<EOF > notes.txt\ngit add -A\nEOF", "cat <<'EOF' >n.md\nDon't\ngit commit -am x\nEOF\ngit status",
                            "cat <<A <<'B'\ngit add -A\nA\ngit add .\nB\ngit status",
                            "cat <<EOF\r\ngit add -A\r\nEOF\r\ngit status", "cat <<EOF\ngit add -A\nEOF",
                            "cat <<-EOF\n\tgit add -A\n\tEOF\ngit status", "cat <<EOF 2>&1\ngit add -A\nEOF"),
                        "git-add-all")

    def test_heredoc_with_harmless_body_allowed(self):
        self.assertAllowed(("cat <<'EOF' > notes.md\nDon't worry, \"quotes\" fine\nEOF\ngit status",
                            "cat <<EOF > notes.txt\nplain text\n\nmore text\nEOF", "cat <<-EOF\n\tindented\n\tEOF\ngit status",
                            'git commit -m "$(cat <<\'EOF\'\nfix: don\'t break "q\nEOF\n)" 2>&1',
                            'git commit -m "$(cat <<\'EOF\'\nfix: thing (partial\n\nCo-Authored-By: X <a@b.com>\nsee `x` and $(y) ; | &\nEOF\n)"'))

    def test_command_substitution_heredoc_message_allowed(self):
        self.assertAllowed(('git commit -m "$(cat <<\'EOF\'\nfix: don\'t break "q\nEOF\n)"',
                            'git commit -m "$(cat <<\'EOF\'\nsubj\n\nbody\nEOF\n)"',
                            'git commit -m "$(cat <<EOF\nsubj\nEOF\n)" 2>&1'))

    def test_command_substitution_heredoc_body_is_scanned(self):
        self.assertRule(('git commit -m "$(cat <<\'EOF\'\ngit add -A\nEOF\n)"\ngit status',
                         'bash -c "$(cat <<EOF\ngit add -A\nEOF\n)"', 'eval "$(cat <<EOF\ngit add -A\nEOF\n)"',
                         '$(cat <<EOF\ngit add -A\nEOF\n)', 'sh -c "$(cat <<\'EOF\'\ngit commit -am x\nEOF\n)"'), "git-add-all")

    def test_arithmetic_shift_is_not_a_heredoc(self):
        self.assertAllowed(("echo $((1<<2))\ngit status", "echo $((1 << 2))\ngit log"))

    def test_misdetected_heredocs_cannot_hide_commands(self):
        self.assertRule(("cat <<$'EOF'\nEOF\ngit add -A\n$EOF", 'cat <<$"EOF"\nEOF\ngit add -A\n$EOF',
                         "(( x = 1<<2 ))\ngit add -A\n2", "echo $((1<<EOF))\ngit add -A\nEOF"), "git-add-all")

    def test_heredoc_body_is_scanned_not_executed(self):
        self.assertRule(("cat <<EOF\ncd /\nEOF\ngit add .env", "cat <<'EOF' > n.md\ncd /\nEOF\ngit add .env",
                         "cat <<-EOF\n\tcd /\n\tEOF\ngit add .env", 'git commit -m "$(cat <<EOF\ncd /\nEOF\n)"\ngit add .env'),
                        "protected-path")
        self.assertEqual(self.guard._split_lines("cat <<EOF\nx\nEOF\ngit add -A"), ["cat <<EOF", "x", "EOF", "git add -A"])

    def test_cd_with_git_staging_blocked(self):
        self.assertRule(("cat <<EOF\n(\nEOF\ncd sub\ngit add ../.env", "# note (\ncd sub; git add ../.env",
                         "[[ a =~ (a ]]; cd scripts; git add check.sh", "pushd sub; git add ../.env",
                         "if true; then cd sub; fi; git add x.py", "{ cd scripts; }; git add check.sh",
                         "builtin cd scripts; git add check.sh", "command cd scripts; git add a.py",
                         "x=1 cd scripts; git add a.py", "f() { cd scripts; }; f; git add a.py", "cd scr*; git add a.py",
                         "cd sub && git add a.py", "cd sub; git commit -m x", "popd; git add a.py",
                         'bash -c "cd sub; git add a.py"', "cd sub\ngit add a.py", "cd / ; git stage a.py",
                         "cd /; git update-index --refresh; git commit -m x", "\\cd sub; git add a.py",
                         '"cd" sub; git add a.py', "c''d sub; git add a.py", "(cd sub && git add a.py)",
                         "echo $(cd sub); git add a.py", "cd sub; bash -c 'git add a.py'", "eval 'cd sub; git add a.py'",
                         "bash <<EOF\ncd sub\ngit add a.py\nEOF", "# cd\ngit add a.py", "cat <<EOF\ncd x\nEOF\ngit add a.py",
                         "git add a.py; cd sub", 'cd sub; git commit -m "fix cd script"',
                         'bash -c \'bash -c "cd sub; git add a.py"\'', "cd sub &&\ngit add a.py"),
                        "cd-with-git")
        self.assertIn("set the terminal workdir", self.run_cmd("cd sub; git add a.py")[1])

    def test_cd_without_git_staging_allowed(self):
        self.assertAllowed(("cd sub && npm test", "cd apps/web && npx vitest run", "(cd sub && make)", "cd sub\ngit status",
                            "cd /tmp && ls; git log", "pushd sub; ls; popd", "cd sub && git diff", "cd -P . ; git status",
                            "cat <<EOF > notes.md\ncd somewhere\nEOF\ngit status", "((cd sub); ls) <<EOF\nx\nEOF\ngit status"))

    def test_cd_word_inside_quotes_is_not_cd(self):
        self.assertAllowed(('git commit -m "fix cd script"', "git commit -m 'pushd helper'", 'git commit -m "popd; cd x"',
                            "git add src/cd.py", "git add src/a.py && git commit -m x", "echo cd; git status"))
        self.assertRule(("git commit -m \"$(cat <<'EOF'\nfix cd handling\nEOF\n)\"", "bash -c \"git commit -m 'fix cd'\""),
                        "cd-with-git")  # accepted false positive: heredoc bodies and bash -c text are not quote-aware

    def test_staging_paths_resolve_against_workdir_only(self):
        sub = os.path.join(self.repo, "sub")
        self.assertAllowed(("git -C sub add x.py", "git -C ./sub commit -m x", "git -C . add src/a.py"))
        self.assertRule(("git -C .. add .env", "git -C ../x add a.py", "git -C /nonexistent/elsewhere add a.py",
                         "git -C $X add a.py", "git -C ~ add a.py", "git -C sub/.. -C .. add a.py"), "unresolved")
        self.assertEqual(self.run_cmd("git add ../.env", workdir=sub)[0], "protected-path")
        self.assertEqual(self.run_cmd("git -C .. add .env", workdir=sub)[0], "protected-path")

    def test_no_cwd_tracking_left(self):
        for name in ("_Seg", "_stages"):
            self.assertFalse(hasattr(self.guard, name), name)
        self.assertEqual(self.guard._split_segments("cd sub; git status"), [["cd", "sub"], ["git", "status"]])
        self.assertFalse(hasattr(self.guard._split_segments("cd sub")[0], "nocd"))

    def test_shift_inside_arithmetic_is_not_a_heredoc(self):
        self.assertAllowed(("echo $((1<<2))\ngit status", "(( x = 1<<2 ))\ngit status", "echo $(( 1 << 2 ))\ngit log",
                            "cat <<EOF > notes.md\ncd somewhere\nEOF\ngit status", "((cd sub); ls) <<EOF\nx\nEOF\ngit status"))
        self.assertRule(("(( x = 1<<EOF ))\necho 'x\nEOF\n'; git add -A; echo '",
                         "echo $((1<<EOF))\necho 'x\nEOF\n'; git add -A; echo '"), "git-add-all")
        self.assertEqual(self.guard._split_lines("(( x = 1<<EOF ))\ngit status\nEOF"),
                         ["(( x = 1<<EOF ))", "git status", "EOF"])

    def test_ansi_c_heredoc_delimiter_dropped_dollar(self):
        split = self.guard._split_lines
        self.assertEqual(split("cat <<$'EOF'\nDon't\nEOF\ngit status\n# it's"),
                         ["cat <<$'EOF'", "Don't", "EOF", "git status", "# it's"])

    def test_quoted_punctuation_is_not_an_operator(self):
        self.assertRule(("git commit -m ';' -a", "git commit -m '|' -a", "git commit -m '>' -a", "git commit -m '&&' -a",
                         'git commit -m "<" -a', "git commit -m '(' -a"), "git-add-all")
        self.assertRule(("git add '>' .env", "git add ';' .env"), "protected-path")
        self.assertAllowed(("git commit -m 'a; b | c > d'", 'git commit -m "x && y"', "git commit -m ';'",
                            "git commit -m 'a>b' 2>&1", "echo '>' > out.txt"))

    def test_separators_constant_removed(self):
        self.assertFalse(hasattr(self.guard, "_SEPARATORS"))

    def test_git_config_reads_and_plain_keys_allowed(self):
        self.assertAllowed(("git config --get alias.co", "git config user.name x", "git config --list", "git config -l",
                            "git config --get-regexp 'alias.*'", "git update-index --refresh", "eval echo hi",
                            "ls *.json", "export FOO=1"))

    def test_leading_redirect_cannot_hide_git_add(self):
        self.assertRule((">/dev/null git add -A", "2>&1 git add -A", "</dev/null git commit -am x", "true;>f git add -A",
                         "cat <(git add -A)", "git add -A 2>&1", "git commit -m x 2>&1 -a", "echo hi >f && git add -A",
                         ">f git add .", "2>&1 git commit -a -m x", "echo x > ; git add -A", "cat > >(git add -A)"),
                        "git-add-all")

    def test_redirect_does_not_hide_other_rules(self):
        self.assertRule(("git add .env >/dev/null", "2>&1 git add scripts/check.sh"), "protected-path")
        self.assertRule(("git commit -m x >log src/a.py", "git commit -m x 2>&1 src"), "git-commit-paths")

    def test_heredoc_body_quotes_cannot_hide_later_commands(self):
        self.assertRule(("cat > n.md <<'EOF'\nDon't\nEOF\ngit add -A\n# that's it",
                         'cat <<EOF\n"\nEOF\ngit add -A\necho "',
                         'git commit -m "$(cat <<\'EOF\'\nsubj "q\nEOF\n)"\ngit add -A',
                         "cat <<-EOF\n\tx\n\tEOF\ngit add -A", "cat <<A <<B\nx\nA\ny\nB\ngit add -A",
                         "cat <<A <<'B'\nx\nA\nDon't\nB\ngit add -A"), "git-add-all")

    def test_unterminated_or_misdetected_heredoc_fails_closed(self):
        self.assertRule(("cat <<EOF\ngit add -A", "cat <<EOF\nx\nEOFX\ngit add -A", "cat <<EOF\nx\n EOF\ngit add -A",
                         "cat <<EOF\nx\nEOF \ngit add -A", "cat <<EOF\nx\nEOF\ngit add -A\ncat <<B\ngit add .",
                         "cat <<A <<B\nx\nA\ngit add -A", "echo $((1<<2))\ngit add -A"), "git-add-all")

    def test_heredoc_feeding_a_shell_is_blocked(self):
        self.assertRule(("bash <<EOF\ngit add -A\nEOF", "cat <<EOF | sh\ngit add -A\nEOF", "sh <<'EOF'\ngit commit -am x\nEOF",
                         'bash -c "cat <<EOF\nx\nEOF\ngit add -A"', 'bash -c "cat <<EOF\ngit add -A\nEOF\ngit add ."',
                         "eval <<EOF\ngit add -A\nEOF"), "git-add-all")

    def test_heredoc_regions_end_at_exact_delimiter_line(self):
        split = self.guard._split_lines
        self.assertEqual(split("cat <<EOF\nx\nEOF\ngit add -A"), ["cat <<EOF", "x", "EOF", "git add -A"])
        self.assertEqual(split("cat <<EOF\nx\nEOFX\ngit add -A"), ["cat <<EOF", "x", "EOFX", "git add -A"])
        self.assertEqual(split("cat <<EOF\nx\n EOF\ngit add -A"), ["cat <<EOF", "x", " EOF", "git add -A"])
        self.assertEqual(split("cat <<EOF\r\nx\r\nEOF\r\ngit add -A"), ["cat <<EOF", "x", "EOF", "git add -A"])
        self.assertEqual(split("cat <<-EOF\n\tx\n\t\tEOF\ngit add -A"), ["cat <<-EOF", "\tx", "\t\tEOF", "git add -A"])
        self.assertEqual(split("cat <<EOF\nx\n\tEOF\ngit add -A"), ["cat <<EOF", "x", "\tEOF", "git add -A"])
        self.assertEqual(split("cat <<A <<B\nx\nA\ny\nB\ngit add -A"), ["cat <<A <<B", "x", "A", "y", "B", "git add -A"])
        self.assertEqual(split("cat <<EOF\ngit add -A"), ["cat <<EOF", "git add -A"])
        self.assertEqual(split("cat <<<EOF\ngit add -A"), ["cat <<<EOF", "git add -A"])
        self.assertEqual(split("cat <<'EOF' >n\nDon't\nEOF\ngit status\n# it's"),
                         ["cat <<'EOF' >n", "Don't", "EOF", "git status", "# it's"])

    def test_substitution_frames_survive_odd_quotes(self):
        split = self.guard._split_lines
        self.assertEqual(split('git commit -m "$(cat <<\'EOF\'\nsubj "q\nEOF\n)"\ngit add -A'),
                         ['git commit -m "$(cat <<\'EOF\'\n)"', 'subj "q', "EOF", "git add -A"])
        self.assertEqual(split("echo $(echo 'a\nb')\ngit add -A"), ["echo $(echo 'a\nb')", "git add -A"])
        self.assertEqual(split('echo "$(echo "x\ny")"\nls'), ['echo "$(echo "x\ny")"', "ls"])

    def test_eval_is_looked_into(self):
        self.assertRule(("eval git add -A", 'eval "git add -A"', "eval 'git commit -am x'", "eval echo hi\ngit add -A"),
                        "git-add-all")
        self.assertRule(('eval "eval \\"git add -A\\""',), "git-add-all")

    def test_git_config_env_export_blocked(self):
        self.assertRule(("export GIT_CONFIG_COUNT=1", "declare -x GIT_CONFIG_PARAMETERS=x", "readonly GIT_CONFIG_GLOBAL=/x",
                         "typeset -x GIT_CONFIG_COUNT=1", "export GIT_CONFIG_KEY_0=alias.x", "export GIT_CONFIG"),
                        "git-config-override")

    def test_git_config_alias_and_include_blocked(self):
        self.assertRule(("git config alias.x add", "git config --global alias.x 'add -A'", "git config include.path /tmp/x",
                         "git config includeIf.gitdir:/x.path /tmp/y", "git config --add ALIAS.ad add",
                         "git -C sub config alias.x add", "git config --local include.path /tmp/x"),
                        "git-config-override")

    def test_update_index_staging_blocked(self):
        for cmd in ("git update-index --add .env", "git update-index --cacheinfo 100644,abc,.env",
                    "git update-index --index-info", "git update-index --add --info-only x", "git update-index --ad x"):
            with self.subTest(cmd):
                hit = self.run_cmd(cmd)
                self.assertIsNotNone(hit, cmd)
                self.assertIn("git add <paths>", hit[1])

    def test_obfuscated_policy_file_names_blocked(self):
        self.assertRule(("rm forge-perm*.json", 'rm "forge-""permissions.json"', "rm forge-guard.js?n", "cat 'guard'-allow.json",
                         "echo {} > 'forge-''permissions.json'", 'bash -c "rm forge-perm*.json"', "cat sub/Forge-Perm*.json",
                         "rm [f]orge-permissions.json"), "guard-config")

    def test_policy_name_globs_do_not_over_block(self):
        self.assertAllowed(("ls *.json", "rm *.log", "cat docs/*.md", "git status", "echo forge", "ls forge*"))


class ProcessInputTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = _make_repo(Path(self._tmp.name), "repo")
        os.makedirs(os.path.join(self.repo, "sub"))
        self.guard = _load("forge_guard_process", PLUGIN_DIR / "guard.py")

    def run_proc(self, args, tool="process_manage", root=None):
        return self.guard.check(tool, args, "t", root_fn=lambda t: root or self.repo)

    def test_stdin_with_blocked_git_command(self):
        for tool in ("process_manage", "process"):
            for action in ("write", "submit", "send"):
                for data in ("git add -A\n", "git commit -am x", "cd sub\ngit add .env", "echo hi\ngit add -A",
                             "git add --update", "git -c alias.ad=add ad -A", "cat forge-permissions.json",
                             "git add scripts/check.sh"):
                    with self.subTest(tool=tool, action=action, data=data):
                        hit = self.run_proc({"action": action, "session_id": "proc_1", "data": data}, tool=tool)
                        self.assertIsNotNone(hit, data)

    def test_rules_match_terminal(self):
        hit = self.run_proc({"action": "submit", "session_id": "p", "data": "git add -A"})
        self.assertEqual(hit[0], "git-add-all")
        hit = self.run_proc({"action": "write", "session_id": "p", "data": "cat forge-permissions.json"})
        self.assertEqual(hit[0], "guard-config")

    def test_ordinary_stdin_and_other_actions_allowed(self):
        self.assertIsNone(self.run_proc({"action": "submit", "session_id": "p", "data": "y"}))
        self.assertIsNone(self.run_proc({"action": "write", "session_id": "p", "data": "git add src/a.py"}))
        self.assertIsNone(self.run_proc({"action": "write", "session_id": "p", "data": "git status\n"}))
        for action in ("list", "poll", "log", "wait", "kill", "close", "handoff"):
            with self.subTest(action):
                self.assertIsNone(self.run_proc({"action": action, "session_id": "p", "data": "git add -A"}))
        self.assertIsNone(self.run_proc({"action": "write", "session_id": "p"}))
        self.assertIsNone(self.run_proc({"action": "write", "session_id": "p", "data": 5}))
        self.assertIsNone(self.run_proc({}))

    def test_unresolvable_session_root_fails_closed_for_input(self):
        hit = self.guard.check("process_manage", {"action": "submit", "session_id": "p", "data": "y"}, "t",
                               root_fn=lambda t: None)
        self.assertEqual(hit[0], "unresolved")
        plain = Path(self._tmp.name) / "plain"
        plain.mkdir()
        hit = self.run_proc({"action": "submit", "session_id": "p", "data": "y"}, root=str(plain))
        self.assertEqual(hit[0], "unresolved")
        self.assertIsNone(self.guard.check("process_manage", {"action": "poll", "session_id": "p"}, "t",
                                           root_fn=lambda t: None))


class ProcessPluginWiringTests(PluginCase):
    def setUp(self):
        super().setUp()
        self.repo = _make_repo(self.base, "repo")
        self.guard = self.plugin._load_guard()
        patcher = mock.patch.object(self.guard, "_default_root_fn", lambda t: self.repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_process_manage_input_is_guarded_for_workers(self):
        self.write_policy({"agent": "worker-x", "edit": "allow", "shell": "allow", "guard": True})
        for tool in ("process_manage", "process"):
            res = self.call(tool, {"action": "submit", "session_id": "p", "data": "git add -A"})
            self.assertBlocked(res, "worker-x: git-add-all blocked")
            self.assertIsNone(self.call(tool, {"action": "poll", "session_id": "p"}))
            self.assertIsNone(self.call(tool, {"action": "submit", "session_id": "p", "data": "y"}))

    def test_process_manage_input_fails_closed_when_policy_invalid(self):
        for label, raw in FailClosedPolicyTests.BAD.items():
            self.write_policy(raw=raw)
            for tool in ("process_manage", "process"):
                with self.subTest(label, tool=tool):
                    for action in ("write", "submit", "send"):
                        self.assertBlocked(self.call(tool, {"action": action, "session_id": "p", "data": "git add -A"}),
                                           "forge-permissions.json unreadable")
                    self.assertBlocked(self.call(tool, {"data": "y"}), "unreadable")
                    for action in ("list", "poll", "log", "wait", "kill", "close", "handoff"):
                        if tool == "process_manage":
                            self.assertIsNone(self.call(tool, {"action": action, "session_id": "p", "data": "x"}), action)
                            self.assertIsNone(self.call(tool, {"action": action, "session_id": "p"}), action)
            self.assertIsNone(self.call("process_manage", {"action": "write", "session_id": "p"}))

    def test_process_manage_input_fails_closed_when_hook_raises(self):
        self.write_policy({"agent": "worker-x", "edit": "allow", "shell": "allow", "guard": True})
        with mock.patch.object(self.plugin, "_policy", side_effect=RuntimeError("boom")):
            for action in ("write", "submit"):
                self.assertBlocked(self.call("process_manage", {"action": action, "session_id": "p", "data": "git add -A"}),
                                   "RuntimeError", "edit/shell blocked")
            self.assertIsNone(self.call("process_manage", {"action": "poll", "session_id": "p"}))
            self.assertIsNone(self.call("process_manage", {"action": "kill", "session_id": "p", "data": "x"}))
        guard = self.plugin._load_guard()
        with mock.patch.object(guard, "check", side_effect=ZeroDivisionError("x")):
            self.assertBlocked(self.call("process_manage", {"action": "submit", "session_id": "p", "data": "ls"}),
                               "ZeroDivisionError")
            self.assertIsNone(self.call("process_manage", {"action": "poll", "session_id": "p"}))

    def test_process_manage_not_guarded_without_guard_flag_or_shell_policy_change(self):
        self.write_policy({"agent": "a", "edit": "allow", "shell": "allow"})
        self.assertIsNone(self.call("process_manage", {"action": "submit", "session_id": "p", "data": "git add -A"}))
        self.write_policy({"agent": "a", "shell": "deny", "guard": False})
        self.assertIsNone(self.call("process_manage", {"action": "poll", "session_id": "p"}))


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class DiffScanCliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = str(Path(self._tmp.name) / "repo")
        os.makedirs(self.repo)
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.name", "t")
        _git(self.repo, "config", "user.email", "t@example.com")
        _git(self.repo, "config", "core.autocrlf", "false")
        self.put("a.py", "x = 1\n")
        self.put("a.test.js", "it('a', () => { expect(1).toBe(1); });\n")
        self.put("scripts/check.sh", "echo ok\n")
        self.base = self.commit("base")
        self.guard_module = _load("forge_guard_cli_attr", PLUGIN_DIR / "guard.py")

    def put(self, rel, text):
        path = os.path.join(self.repo, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def commit(self, msg):
        _git(self.repo, "add", "-A")
        _git(self.repo, "commit", "-q", "-m", msg)
        return _git(self.repo, "rev-parse", "HEAD")

    def scan(self, *extra, repo=None, cwd=None, base=None, head="HEAD"):
        return subprocess.run(
            [sys.executable, str(PLUGIN_DIR / "guard.py"), "--repo", repo or self.repo, *extra, base or self.base, head],
            cwd=cwd or self._tmp.name, capture_output=True, text=True)

    def test_clean_change_passes_from_other_cwd(self):
        self.put("a.py", "x = 2\n")
        self.commit("c")
        res = self.scan(cwd=tempfile.gettempdir())
        self.assertEqual((res.returncode, res.stdout.strip()), (0, "GUARD_PASS"), res.stderr)

    def test_scope_flags_outside_path(self):
        self.put("docs/x.md", "hi\n")
        self.commit("c")
        res = self.scan("--scope", "src/**")
        self.assertEqual(res.returncode, 1)
        self.assertIn("out-of-scope docs/x.md:0 outside --scope", res.stdout)

    def test_scope_passes_inside_path(self):
        self.put("src/a.py", "x = 1\n")
        self.commit("c")
        res = self.scan("--scope", "src/**")
        self.assertEqual((res.returncode, res.stdout.strip()), (0, "GUARD_PASS"), res.stderr)

    def test_scope_rename_checks_both_paths(self):
        self.put("src/a.py", "x = 1\n")
        base = self.commit("add")
        os.makedirs(os.path.join(self.repo, "lib"))
        _git(self.repo, "mv", "src/a.py", "lib/a.py")
        self.commit("mv")
        res = self.scan("--scope", "src/**", base=base)
        self.assertEqual(res.returncode, 1)
        self.assertIn("out-of-scope lib/a.py:0", res.stdout)

    def test_scope_basename_glob_matches_deep_and_help_documents(self):
        self.put("docs/deep/x.md", "hi\n")
        self.commit("c")
        res = self.scan("--scope", "*.md")
        self.assertEqual((res.returncode, res.stdout.strip()), (0, "GUARD_PASS"), res.stderr)
        helped = subprocess.run([sys.executable, str(PLUGIN_DIR / "guard.py"), "--help"], capture_output=True, text=True)
        self.assertIn("basename", helped.stdout)

    def test_two_scope_globs_both_honoured(self):
        self.put("src/a.py", "x = 1\n")
        self.put("docs/x.md", "hi\n")
        self.commit("c")
        self.assertEqual(self.scan("--scope", "src/**", "--scope", "docs/**").returncode, 0)
        self.assertEqual(self.scan("--scope", "src/**").returncode, 1)

    def test_env_file_blocked(self):
        self.put(".env", "A=1\n")
        self.commit("c")
        res = self.scan()
        self.assertEqual(res.returncode, 1)
        self.assertTrue(res.stdout.startswith("protected-path .env:0 "), res.stdout)

    def test_env_example_allowed(self):
        self.put(".env.example", "A=\n")
        self.commit("c")
        self.assertEqual(self.scan().returncode, 0)

    def test_it_only_blocked(self):
        self.put("a.test.js", "it.only('a', () => { expect(1).toBe(1); });\n")
        self.commit("c")
        res = self.scan()
        self.assertEqual(res.returncode, 1)
        self.assertIn("test-weakening a.test.js:1 ", res.stdout)

    def test_assertion_drop_blocked(self):
        self.put("a.test.js", "it('a', () => {});\n")
        self.commit("c")
        self.assertIn("test-weakening a.test.js", self.scan().stdout)

    def test_secret_blocked_and_not_echoed(self):
        token = _fx("gh", "p_", "aB3" * 12)
        self.put("conf.py", f"T = '{token}'\n")
        self.commit("c")
        res = self.scan("--allow", "conf.py")
        self.assertEqual(res.returncode, 1)
        self.assertIn("secrets conf.py:1 ", res.stdout)
        self.assertNotIn(token, res.stdout + res.stderr)

    def test_check_sh_needs_allow(self):
        self.put("scripts/check.sh", "echo changed\n")
        self.commit("c")
        self.assertEqual(self.scan().returncode, 1)
        self.assertEqual(self.scan("--allow", "scripts/check.sh").returncode, 0)

    def test_never_allowed_even_with_allow(self):
        self.put("forge-guard.json", '{"protect": []}')
        self.put(".forge/x.md", "x")
        self.commit("c")
        res = self.scan("--allow", "forge-guard.json", "--allow", ".forge/x.md")
        self.assertEqual(res.returncode, 1)
        self.assertIn("protected-path forge-guard.json:0", res.stdout)
        self.assertIn("protected-path .forge/x.md:0", res.stdout)

    def test_guard_allow_json_not_read(self):
        self.put(".forge/guard-allow.json", '{"allow": ["scripts/check.sh"]}')
        self.put("scripts/check.sh", "echo changed\n")
        self.commit("c")
        self.assertIn("protected-path scripts/check.sh:0", self.scan().stdout)

    def test_deleted_test_file_blocked(self):
        os.remove(os.path.join(self.repo, "a.test.js"))
        self.commit("c")
        res = self.scan()
        self.assertEqual(res.returncode, 1)
        self.assertIn("test-weakening a.test.js:0 ", res.stdout)
        self.assertEqual(self.scan("--allow", "a.test.js").returncode, 0)

    def test_renamed_away_test_file_blocked(self):
        _git(self.repo, "mv", "a.test.js", "b.js")
        self.commit("c")
        self.assertIn("test-weakening", self.scan().stdout)

    def test_forge_guard_json_at_head_is_honoured(self):
        self.put("forge-guard.json", '{"protect": ["secrets/**"]}')
        mid = self.commit("config")
        self.put("secrets/k.txt", "v\n")
        self.commit("c")
        res = self.scan(base=mid)
        self.assertEqual(res.returncode, 1)
        self.assertIn("protected-path secrets/k.txt:0", res.stdout)

    def test_bad_inputs_exit_2(self):
        for res in (self.scan(base="deadbeef" * 5), self.scan(head="nosuchref"),
                    self.scan(repo=self._tmp.name), self.scan(repo=os.path.join(self._tmp.name, "missing"))):
            self.assertEqual(res.returncode, 2, res.stdout)
            self.assertTrue(res.stderr.strip())
            self.assertEqual(res.stdout, "")

    def test_usage_error_exit_2(self):
        res = subprocess.run([sys.executable, str(PLUGIN_DIR / "guard.py"), "x"], capture_output=True, text=True)
        self.assertEqual(res.returncode, 2)


    def drop_scan(self, attributes):
        self.put(".gitattributes", attributes)
        self.put("test_x.py", "def test_a():\n    assert 1\n    assert 2\n")
        mid = self.commit("attrs")
        token = _fx("gh", "p_", "aB3" * 12)
        self.put("test_x.py", f"def test_a():\n    T = '{token}'\n")
        self.commit("drop")
        return token, self.scan(base=mid)

    def test_gitattributes_diff_off_does_not_blind_scan(self):
        for attributes in ("*.py -diff\n", "*.py binary\n", "* -diff\n", "test_x.py -diff -text\n"):
            with self.subTest(attributes):
                token, res = self.drop_scan(attributes)
                self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
                self.assertIn("secrets test_x.py:2 ", res.stdout)
                self.assertIn("test-weakening test_x.py", res.stdout)
                self.assertNotIn("Binary files", res.stdout)
                self.assertNotIn(token, res.stdout + res.stderr)
                _git(self.repo, "reset", "-q", "--hard", self.base)

    def test_global_attributes_file_and_info_attributes_ignored(self):
        info = os.path.join(self.repo, ".git", "info")
        os.makedirs(info, exist_ok=True)
        with open(os.path.join(info, "attributes"), "w", encoding="utf-8") as fh:
            fh.write("*.py -diff\n")
        token, res = self.drop_scan("# nothing\n")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("secrets test_x.py:2 ", res.stdout)

    def test_gitattributes_change_is_protected(self):
        self.put(".gitattributes", "*.py -diff\n")
        self.put("sub/.gitattributes", "*.py -diff\n")
        self.commit("c")
        res = self.scan()
        self.assertEqual(res.returncode, 1)
        self.assertIn("protected-path .gitattributes:0", res.stdout)
        self.assertIn("protected-path sub/.gitattributes:0", res.stdout)
        self.assertEqual(self.scan("--allow", ".gitattributes", "--allow", "sub/.gitattributes").returncode, 0)

    def test_binary_marker_without_hunks_is_binary_change(self):
        self.put("blob.dat", "x\n")
        self.commit("c")
        real = self.guard_module._git

        def fake(repo, *args):
            if "-U0" in args:
                return (b"diff --git a/blob.dat b/blob.dat\nnew file mode 100644\nindex 0000000..e69de29\n"
                        b"Binary files /dev/null and b/blob.dat differ\n"
                        b"diff --git a/a.py b/a.py\nBinary files a/a.py and b/a.py differ\n")
            return real(repo, *args)

        with mock.patch.object(self.guard_module, "_git", fake):
            found = self.guard_module.scan_diff(self.repo, self.base, "HEAD")
        binary = [f for f in found if f[0] == "binary-change"]
        self.assertEqual([f[1] for f in binary], ["blob.dat"])
        self.assertIn("textual hunks", binary[0][3])
        self.assertEqual(binary[0][2], 0)

    def test_text_flag_and_attribute_isolation_used(self):
        seen = []
        real = self.guard_module._git

        def spy(repo, *args):
            seen.append(args)
            return real(repo, *args)

        self.put("a.py", "x = 3\n")
        self.commit("c")
        with mock.patch.object(self.guard_module, "_git", spy):
            self.guard_module.scan_diff(self.repo, self.base, "HEAD")
        diffs = [a for a in seen if a and a[0] == "diff" and "-U0" in a]
        self.assertTrue(diffs)
        for args in diffs:
            for flag in ("--text", "--no-ext-diff", "--no-textconv"):
                self.assertIn(flag, args)
        self.assertIn(f"core.attributesFile={os.devnull}", self.guard_module._git_prefix())


FENCE_WRITERS = (
    "git merge --ff-only feature/x", "git reset --keep HEAD~1", "git reset --hard HEAD", "git add src/a.py",
    "git commit -m ok", "git commit --amend --no-edit", "git checkout feature/x", "git switch -c feature/y",
    "git restore src/a.py", "git stash push -m wip", "git rebase main", "git clean -fd", "git cherry-pick abc123",
    "git revert HEAD", "git am patch.mbox", "git apply fix.patch", "git pull --ff-only",
    "git push origin feature/x", "git push -u origin HEAD", "git push --force-with-lease origin feature/x",
    "git commit -m 'fix git reset docs'", "git commit -m 'drop git branch -D x'", "git stash", "git stash save wip",
    "git stash apply", "git branch newb", "git tag v1", "git rebase --update-refs main",
    "git init", "git clone https://example.com/x.git y",
    "git st", "git frobnicate --now",
)
FENCE_READONLY_AT_BASE = (
    "git status", "git status --porcelain", "git diff", "git diff --stat HEAD~1", "git log --oneline -5",
    "git show HEAD", "git rev-parse --show-toplevel", "git rev-list --count HEAD",
    "git merge-base main feature/w1", "git ls-files", "git ls-tree HEAD", "git cat-file -p HEAD",
    "git blame f.txt", "git grep needle", "git describe --always", "git shortlog -sn", "git reflog show",
    "git reflog", "git branch -v", "git branch -vv", "git branch -a", "git branch -r",
    "git branch --list 'feature/*'", "git branch --show-current", "git branch --contains @SHA",
    "git branch --merged main", "git worktree list", "git stash list", "git stash show -p",
    "git config --get user.name", "git config --list", "git config -l", "git remote -v", "git remote",
    "git fetch origin", "git fetch", "git fetch --all", "git fetch origin main", "git fetch --depth 1 origin main",
    "git fetch https://example.com/x.git", "git fetch git@github.com:x/y.git",
    "git -C @B log", "git --no-pager log -3", "git log 2>&1 | tail -5", "git diff --stat; git log -1",
    "git status\ngit log -1", "git --git-dir @B/.git log", "git --version", "git",
)
FENCE_ANYWHERE = (
    "git reflog expire --expire=now --all", "git reflog delete HEAD@{1}", "git branch -f main HEAD~1",
    "git branch -D feature/x", "git branch -d feature/x", "git branch -m old new", "git branch -M old new",
    "git branch -fd x", "git branch --force x", "git branch --delete x", "git branch --move a b",
    "git branch -vD x", "git update-ref refs/heads/main HEAD~1", "git update-ref -d refs/heads/x",
    "git symbolic-ref HEAD refs/heads/other", "git tag -d v1",
    "git worktree add ../x -b new", "git worktree add -b new @B/.worktrees/n",
    "git worktree add -B new @B/.worktrees/n", "git worktree add @B/.worktrees/n main",
    "git worktree add -f @B/.worktrees/n", "git worktree add --detach --lock @B/.worktrees/n @SHA",
    "git worktree add --detach --force @B/.worktrees/n @SHA", "git worktree add --detach @OUT/n @SHA",
    "git worktree add --detach @B/../escape @SHA", "git worktree add --detach @B/.worktrees @SHA",
    "git worktree add --detach", "git worktree remove @W", "git worktree remove --force @W", "git worktree prune",
    "git worktree move @W @B/.worktrees/w9", "git gc", "git gc --prune=now", "git prune",
    "git push . HEAD:main", "git push . feature/x", "git push ../other main", "git push @OUT main",
    "git push --repo=. origin x", "git push file:///x main",
    "git fetch origin main:main", "git fetch origin +refs/heads/*:refs/remotes/origin/*",
    "git fetch --update-head-ok origin", "git fetch -u origin", "git fetch .", "git fetch ../other",
    "git fetch @OUT main", "git fetch file:///x", "git pull origin a:b",
    "git checkout --ignore-other-worktrees main", "git switch --ignore-other-worktrees main",
    "git checkout --ignore-other main", "git stash drop", "git stash drop stash@{0}", "git stash pop",
    "git stash clear", "git config user.name x", "git config --global alias.x '!git reset'",
    "git config --unset user.name", "git config alias.x status", "git config --add remote.o.url x",
    "git -c alias.up='!git update-ref -d refs/heads/x' up", "git --super-prefix x status",
    "git branch -u origin/main", "git remote add up https://example.com/x.git",
)
FENCE_WORKTREE_ADD_OK = (
    "git worktree add --detach @B/.worktrees/arb @SHA", "git worktree add -q --detach @B/.worktrees/arb2 @SHA",
    "git worktree add --detach .worktrees/arb3 @SHA", "git worktree add --detach @W/.worktrees/arb4 @SHA",
)
FENCE_BYPASS_AT_BASE = (
    "echo hi\ngit merge x", "echo hi ; \\\ngit merge x", "cat <<EOF\nhello\nEOF\ngit merge x",
    "cat <<'EOF' >/dev/null\nDon't\nEOF\ngit reset --hard", "bash <<EOF\ngit reset --hard\nEOF",
    "bash -c 'git merge x'", "sh -lc \"git merge x\"", "eval \"git merge x\"", "env -S 'git merge x'",
    "sudo -u nobody git merge x", "timeout 5 git merge x", "nice -n 5 git merge x", "command git merge x",
    "git.exe merge x", "GIT.EXE merge x", "/usr/bin/git merge x", "\"C:/Program Files/Git/bin/git.exe\" merge x",
    "g''it merge x", "g\\it merge x", "$(git merge x)", "echo `git merge x`", "git -C `pwd` merge x",
    "bash -c \"bash -c 'git merge x'\"", "bash -c \"bash -c \\\"bash -c 'git merge x'\\\"\"",
    "git status && git merge x", "git status; git reset --hard", "git merge x 2>&1", "git merge x | tail -3",
    "env FOO=1 git merge x", "git -c core.pager=cat merge x", "echo x | xargs git merge",
    "find . -name x -exec git reset --hard \\;", "echo a" + chr(13) + "\ngit merge x", "(git merge x)", "{ git merge x; }",
)
FENCE_BYPASS_AT_WORKTREE_OK = (
    "echo hi\ngit commit -m x", "cat <<EOF\nhello\nEOF\ngit commit -m x", "bash -c 'git commit -m x'",
    "sudo -u nobody git commit -m x", "timeout 5 git commit -m x", "git.exe commit -m x",
    "git commit -m \"$(cat <<'EOF'\nfix: it's done\nEOF\n)\"", "git add a.py && git commit -m x 2>&1 | tail -3",
    "git status && git merge --ff-only x", "git -c user.name=a commit -m x", "git merge x 2>&1 | tail -3",
    "env GIT_AUTHOR_NAME=a git commit -m x", "cd src && git status", "cd src && npm test", "npm test",
    "git commit -m 'fix cd script'", "git diff | head -5", "ls -la",
)
FENCE_EXEC_CONFIG = (
    "git -c diff.external='git reset --hard;:' diff HEAD", "git -c core.fsmonitor='git reset --hard' status",
    "git -c core.pager='sh -c \"git reset --hard\"' -p log",
    "git -c Diff.External=x diff", "git -c diff.astextplain.textconv=x diff", "git -c diff.foo.command=x diff",
    "git -c pager.log=x log", "git -c core.sshCommand=x ls-remote origin", "git -c core.editor=x log",
    "git -c sequence.editor=x log", "git -c gpg.program=x log", "git -c credential.helper=x fetch origin",
    "git -c core.hooksPath=x log",
    "git --config-env=diff.external=VAR diff", "git --config-env diff.external=VAR diff",
    "git -c filter.x.smudge=y status", "git -c merge.x.driver=y diff", "git -c difftool.x.cmd=y log",
    "bash -c \"git -c core.pager=x log\"", "git -c user.name=a -c diff.external=x diff",
    "git -c core.pager='sh' -p log", "git -c diff.external='x' diff", "git -c core.fsmonitor='x' status",
    "git -c foo.bar=x log", "git --config-env=core.pager=VAR log", "git -c core.askPass=x fetch origin",
    "git -c uploadpack.packObjectsHook=x fetch origin", "git -c help.browser=x help log",
)
FENCE_EXEC_ALWAYS = (
    "git grep -O'git reset --hard' x", "git grep --open-files-in-pager='git reset --hard' x", "git grep -n -O x",
    "git grep -nOsh x", "git -c alias.x='!y' status", "git -c include.path=x status",
    "git -c includeIf.gitdir:/.path=x status", "git -c core.worktree=x status", "git -c protocol.ext.allow=always status",
    "git -c protocol.file.allow=always log", "git -c Protocol.Allow=never log", "GIT_CONFIG_COUNT=1 git log",
    "GIT_CONFIG_PARAMETERS=x git log", "GIT_ALLOW_PROTOCOL=ext git log", "export GIT_ALLOW_PROTOCOL=ext",
    "bash -c \"git -c alias.x=y status\"",
)
FENCE_EXEC_ENV_INLINE = (
    "GIT_EXTERNAL_DIFF='git reset --hard;:' git diff HEAD", "PAGER='git reset --hard;:' git -p log",
    "GIT_SSH_COMMAND=x git ls-remote origin", "GIT_SSH_COMMAND='ssh -i k' git log", "PAGER=less git log",
    "GIT_PAGER=less git log", "GIT_EDITOR=vim git log", "GIT_SEQUENCE_EDITOR=vim git log", "FOO=1 git log",
    "LESSOPEN=x git log", "env PAGER=less git log", "env FOO=1 git status", "GIT_ASKPASS=x git fetch origin",
    "GIT_PROXY_COMMAND=x git ls-remote origin", "GIT_EXEC_PATH=x git log", "EDITOR=vim git log",
)
FENCE_BASE_CONFIG_OK = (
    "git -c color.ui=always diff", "git -c user.name=x log", "git -c core.quotepath=false status",
    "git -c advice.detachedHead=false log", "git config -f .gitmodules submodule.x.url", "GIT_EDITOR=true git log",
    "git -c commit.gpgsign=false log", "git -c merge.conflictstyle=diff3 diff", "git -c rebase.autoStash=true log",
    "git -c core.autocrlf=false status", "git -c core.safecrlf=false status", "git -c i18n.logOutputEncoding=utf-8 log",
    "git -c log.showSignature=false log", "git -c diff.algorithm=patience diff", "git -c diff.renames=copies diff",
    "git -c diff.colorMoved=zebra diff", "git --config-env=user.name=NAME log", "LC_ALL=C git log", "LANG=C git status",
    "NO_COLOR=1 git diff", "GIT_TERMINAL_PROMPT=0 git fetch origin", "GIT_PAGER=cat git log",
    "GIT_AUTHOR_NAME=a git log", "GIT_COMMITTER_EMAIL=a@b git log", "GIT_SEQUENCE_EDITOR=true git log",
    "GIT_EDITOR=: git log", "GIT_EDITOR=cat git log", "GIT_EDITOR=false git log", "git -c color.ui=always -c user.name=x log",
)
FENCE_REGRESSION_AT_WORKTREE = (
    "GIT_SEQUENCE_EDITOR=\"sed -i s/pick/squash/\" git rebase -i HEAD~3",
    "GIT_SSH_COMMAND=\"ssh -i ~/.ssh/k\" git push origin w", "PAGER=less git log",
    "git -c core.sshCommand=\"ssh -i k\" push origin w", "git -c core.pager=cat log", "git -c pager.diff=false diff",
    "git -c credential.helper= push origin w", "git -c gpg.format=ssh commit -m x",
    "git -c core.editor=true rebase --continue", "GIT_EDITOR=true git rebase --continue",
)
FENCE_REMOTE_EXEC = (
    "git -c protocol.ext.allow=always ls-remote 'ext::sh -c touch% X'",
    "GIT_ALLOW_PROTOCOL=ext git ls-remote 'ext::sh -c touch% X'",
    "git -c protocol.ext.allow=always fetch 'ext::sh -c touch% X'",
    "git fetch --upload-pack='touch X; git-upload-pack' foo",
    "git fetch 'ext::sh -c touch% X'", "git fetch origin fd::3", "git ls-remote helper::x", "git pull 'ext::sh -c x'",
    "git push 'ext::sh -c x' main", "git push --repo=ext::x origin main", "git clone 'ext::sh -c x' y",
    "git clone fd::3 y", "git ls-remote --upload-pack=x origin", "git ls-remote --upload-pack x origin",
    "git ls-remote --exec=x origin", "git push --receive-pack=x origin main", "git push --exec=x origin main",
    "git pull --upload-pack x origin", "git clone --upload-pack=x https://example.com/x.git y",
    "git clone -u x https://example.com/x.git y", "git fetch --pager=x origin", "git ls-remote --pager x origin",
    "git fetch --upload-pack=x origin", "bash -c \"git fetch 'ext::sh -c x'\"",
    "GIT_ALLOW_PROTOCOL=file:ext git clone x y",
)
FENCE_REMOTE_OK_ANYWHERE = (
    "git fetch origin", "git fetch --prune origin", "git ls-remote origin", "git ls-remote --heads origin",
    "git fetch --depth 1 origin main", "git fetch origin main",
)
FENCE_REMOTE_OK_AT_WORKTREE = (
    "git push origin w", "git push -u origin HEAD", "git pull --ff-only", "git push origin HEAD:refs/heads/x",
    "git push --force-with-lease origin w", "git clone https://example.com/x.git y",
)
FENCE_STDIN_SHELL = (
    "bash <<< 'git reset --hard'", "echo 'git reset --hard' | sh", "printf 'git merge x' | bash -s",
    "echo 'git reset --hard' | bash", "echo 'git reset --hard' | zsh", "echo 'git reset --hard' | dash",
    "echo 'git reset --hard' | ksh", "echo 'git reset --hard' | fish", "echo 'git reset --hard' | ash",
    "bash <<EOF\ngit reset --hard\nEOF", "echo 'git status' | bash -", "echo 'git commit -m x' | sudo bash",
    "echo 'git commit -m x' | bash -o pipefail", "echo 'git commit -m x' | /bin/bash -l",
    "echo 'git commit -m x' | env bash", "sh <<< 'git log'", "cat cmds.txt | sh; git status",
    "bash <<< \"$(printf 'git %s' reset)\"",
)
FENCE_STDIN_SHELL_OK_AT_WORKTREE = (
    "bash scripts/check.sh abc", "git status && bash scripts/check.sh abc", "bash -c 'git commit -m x'",
    "bash -lc 'git status'", "sh ./build.sh --git", "git checkout bash", "git log --grep sh",
    "echo hi | bash", "fish -c 'git commit -m x'",
)
FENCE_REFLOG_BLOCKED = (
    "git reflog drop", "git reflog drop --all", "git reflog HEAD", "git reflog refs/heads/main", "git reflog foo",
    "git reflog expire --all", "git reflog delete HEAD@{1}", "git reflog expire --expire=now --all",
)
FENCE_REFLOG_OK = (
    "git reflog", "git reflog show", "git reflog show -n 3", "git reflog exists refs/heads/main", "git reflog list",
    "git reflog -n 5", "git reflog show --all",
)
FENCE_REWRITE_ANYWHERE = (
    "git filter-branch --all", "git filter-branch -f --tree-filter 'rm x' HEAD", "git fast-import --force",
    "git fast-import --force < dump", "git maintenance run", "git maintenance start", "git maintenance stop",
    "git maintenance register", "git maintenance unregister", "git maintenance run --task=gc",
)
FENCE_PERSIST_ENV_BLOCKED = (
    "export PAGER='sh -c x'", "export EDITOR=vim", "export VISUAL=x", "PAGER=x", "export GIT_EDITOR",
    "export GIT_EDITOR=vim", "declare -x PAGER=x", "export PAGER=x; ls", "bash -c 'export PAGER=x'",
    "export EDITOR='git reset --hard'", "env PAGER=x", "export 'PAGER=x'",
)
FENCE_PERSIST_ENV_OK = (
    "export PAGER=cat", "export EDITOR=true", "export FOO=bar", "echo PAGER=x", "unset PAGER", "export PAGER=",
    "grep -rn PAGER= src", "ls", "export GIT_PAGER=cat",
)
FENCE_CONFIG_FILE_READS = (
    "git config -f .gitmodules submodule.x.url", "git config --file .gitmodules --get submodule.x.url",
    "git config --file=.gitmodules submodule.x.url", "git config -f .gitmodules --list",
    "git config --file .gitmodules submodule.x.path", "git config -f .gitmodules get submodule.x.url",
    "git config -f.gitmodules submodule.x.url",
)
FENCE_CONFIG_FILE_WRITES = (
    "git config -f .gitmodules submodule.x.url http://x", "git config --file .git/config core.fsmonitor x",
    "git config -f x --add a b", "git config --file=.git/config a b", "git config -f x --unset a",
    "git config -f.git/config a b",
)
FENCE_EXEC_CONFIG_OK = (
    "git -c user.name=a log", "git -c color.ui=always diff", "git -c core.quotepath=false status",
    "git -c diff.renames=true diff", "git -c core.autocrlf=false status", "git --config-env=user.name=NAME log",
)
FENCE_ENV_EXPORTS = (
    "export GIT_DIR=@B/.git", "export GIT_WORK_TREE=@B", "GIT_DIR=@B/.git", "GIT_WORK_TREE=@B; git status",
    "declare -x GIT_DIR=@B/.git", "typeset -x GIT_DIR=x", "env GIT_DIR=@B/.git", "export GIT_COMMON_DIR=@B/.git",
    "export GIT_INDEX_FILE=x", "export GIT_CONFIG_COUNT=1", "export GIT_CONFIG_KEY_0=diff.external",
    "GIT_CONFIG_PARAMETERS=x git log", "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=diff.external "
    "GIT_CONFIG_VALUE_0='git reset --hard;:' git diff HEAD", "set -a; GIT_DIR=@B/.git", "set -o allexport; git status",
    "set -ea; git status", "export GIT_DIR", "readonly GIT_DIR=@B/.git", "export GIT_DIR=@B/.git GIT_WORK_TREE=@B",
    "bash -c 'export GIT_DIR=@B/.git'", "export GIT_PAGER='git reset --hard;:'",
    "export GIT_EDITOR=x", "export GIT_DIR=@B/.git\ngit status", "git status; export GIT_WORK_TREE=@B",
    "GIT_DIR=@B/.git; git log", "FOO=1 GIT_DIR=@B/.git",
)
FENCE_ENV_OK = (
    "unset GIT_DIR", "unset GIT_WORK_TREE GIT_DIR", "env -u GIT_DIR git log", "GIT_DIR=@B/.git git log -1",
    "env GIT_DIR=@B/.git git log -1", "GIT_PAGER=cat git log", "PAGER=cat git log", "git rev-parse --git-dir",
    "echo export GIT_DIR=x", "export GIT_AUTHOR_NAME=a", "GIT_AUTHOR_NAME=a git log", "git var GIT_DIR",
    "GIT_EDITOR=true git log", "set -e; git status", "set -euo pipefail; git status",
)
FENCE_READONLY_EXTRA = (
    "git for-each-ref", "git for-each-ref --format='%(refname)' refs/heads", "git show-ref", "git show-ref --heads",
    "git ls-remote origin", "git ls-remote --heads origin", "git cherry main", "git range-diff a...b",
    "git name-rev HEAD", "git check-ignore -v x", "git check-attr -a x", "git var GIT_AUTHOR_IDENT", "git version",
    "git help log", "git count-objects -v", "git verify-commit HEAD", "git whatchanged -3", "git show-branch",
    "git tag", "git tag -l", "git tag --list 'v*'", "git tag --contains HEAD", "git tag --points-at HEAD", "git tag -n",
    "git tag -n5 -l", "git tag -l --sort=-creatordate", "git remote show origin", "git remote show -n origin",
    "git symbolic-ref HEAD", "git symbolic-ref -q HEAD", "git symbolic-ref --short HEAD", "git config user.name",
    "git config --global user.name", "git config get user.name", "git config list", "git config --get-all x",
    "git config --type=bool core.bare", "git notes list", "git notes", "git notes show HEAD", "git replace -l",
    "git replace --list", "git remote -v", "git remote get-url origin", "git branch -vv", "git branch -a",
)
FENCE_TAG_WRITES = ("git tag v1", "git tag -a v1 -m x", "git tag -s v1", "git tag v1 HEAD", "git tag -m x v1")
FENCE_SHARED_WRITES = (
    "git remote add up https://example.com/x.git", "git remote remove up", "git remote rm up", "git remote rename a b",
    "git remote set-url origin x", "git remote set-url --add origin x", "git remote set-head origin main",
    "git remote set-branches origin main", "git remote prune origin", "git branch -u origin/main",
    "git branch --set-upstream-to=origin/main", "git branch --set-upstream-to origin/main",
    "git branch --unset-upstream", "git branch --edit-description", "git branch -vu origin/main",
    "git tag -f v1", "git tag --force v1", "git tag -fa v1 -m x", "git notes add -m x", "git notes append -m x",
    "git notes remove HEAD", "git notes edit", "git notes prune", "git notes merge x", "git notes copy a b",
    "git replace a b", "git replace -d a", "git replace --graft a b", "git replace -f a b", "git replace -l -d a",
    "git symbolic-ref -d HEAD", "git symbolic-ref -m r HEAD refs/heads/x", "git symbolic-ref",
    "git symbolic-ref HEAD refs/heads/x", "git symbolic-ref --short HEAD refs/heads/x", "git config -e",
    "git config --edit", "git config --add x y", "git config --unset x", "git config --replace-all a b",
    "git config --rename-section a b", "git config --remove-section a", "git config user.name x",
    "git config get user.name x", "git config --unset-all x", "git config --list --edit", "git config get",
    "git tag -d v1", "git ls-remote --upload-pack='git reset --hard' .", "git ls-remote --exec=x origin",
)
FENCE_TEXT_ARGS = (
    "grep -rn git README.md", "grep -n git README.md", "grep -rn git src", "grep git docs/", "rg git", "rg -n git src",
    "egrep git x", "fgrep git x", "ag git", "echo git", "echo git reset --hard", "printf 'git %s' x", "printf git",
    "cat git.txt", "ls git", "wc -l git", "head git", "tail git", "env FOO=1 grep -rn git .", "sudo grep -rn git .",
    "time grep git x", "nohup cat git.txt", "command grep git x", "exec cat git", "! grep -q git README",
    "/usr/bin/grep -rn git .", "grep -rn eval git src", "echo bash -c 'git reset --hard'", "grep -c git x | wc -l",
)
FENCE_TEXT_ARGS_BLOCKED = (
    "echo x | git reset", "grep x; git reset", "cat f && git merge", "echo $(git reset)", "echo `git reset`",
    "find . -exec git reset --hard {} \\;", "find . -name x -exec git reset --hard \\;", "xargs git reset",
    "echo x | xargs git reset", "sh -c 'echo x; git reset'", "grep x | xargs git merge", "rg --pre git x .",
    "env grep x ; git reset", "echo hi && git merge x", "cat git.txt | git apply", "sudo -u root git reset",
    "sed -n p git reset", "awk 1 git reset", "python git reset", "ssh host git reset", "env git reset", "grep x\ngit reset",
    "sudo git reset", "time git reset", "nohup git reset", "command git reset", "exec git reset", "! git reset",
)


class BaseFenceTests(unittest.TestCase):
    VERDICT = {None: "allow", "base-checkout": "block", "rerun": "block", "no-workdir": "nowd"}

    @classmethod
    def setUpClass(cls):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git executable not found: the base-checkout fence fixture needs a real "
                                    "repository with a linked worktree")
        cls._tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._tmp.cleanup)
        root = Path(cls._tmp.name)
        base = root / "base"
        base.mkdir()
        cls.B = base.as_posix()
        _git(cls.B, "init", "-q")
        _git(cls.B, "config", "user.name", "t")
        _git(cls.B, "config", "user.email", "t@example.com")
        _git(cls.B, "config", "commit.gpgsign", "false")
        (base / "f.txt").write_text("x\n", encoding="utf-8")
        _git(cls.B, "add", "f.txt")
        _git(cls.B, "commit", "-q", "-m", "init")
        cls.SHA = _git(cls.B, "rev-parse", "HEAD")
        _git(cls.B, "worktree", "add", "-q", ".worktrees/w1", "-b", "feature/w1")
        cls.W = (base / ".worktrees" / "w1").as_posix()
        cls.BSUB = (base / "sub").as_posix()
        cls.WSUB = (Path(cls.W) / "src").as_posix()
        cls.OUT = (root / "plain").as_posix()
        cls.LOST = (base / ".worktrees" / "lost").as_posix()
        for path in (cls.BSUB, cls.WSUB, cls.OUT, cls.LOST):
            os.makedirs(path)

    def setUp(self):
        self.guard = _load("forge_guard_fence_under_test", PLUGIN_DIR / "guard.py")
        self.where = {"B": self.B, "W": self.W, "BSUB": self.BSUB, "WSUB": self.WSUB, "OUT": self.OUT,
                      "LOST": self.LOST, "REL": "."}

    def sub(self, text):
        for key, value in (("@WSUB", self.WSUB), ("@BSUB", self.BSUB), ("@LOST", self.LOST), ("@OUT", self.OUT),
                           ("@SHA", self.SHA), ("@B", self.B), ("@W", self.W)):
            text = text.replace(key, value)
        return text

    def fence(self, command, where="W", cwd=None, tool="terminal", args=None):
        call = dict(args or {})
        call.setdefault("command", self.sub(command))
        if where is not None:
            call["workdir"] = self.where.get(where, where)
        session = self.where.get(cwd) if cwd else None
        return self.guard.check_base_fence(tool, call, "t1", resolver=lambda p, t: str(Path(self.B) / p),
                                           root_fn=lambda t: session)

    def verdict(self, command, where="W", cwd=None):
        hit = self.fence(command, where, cwd)
        return self.VERDICT[hit[0] if hit else None]

    def rows(self, table):
        for command, where, expected in table:
            with self.subTest(command=command, where=where):
                self.assertEqual(self.verdict(command, where), expected)

    def test_constants_and_base_detection(self):
        self.assertEqual(self.guard.BASE_FENCE_NO_WORKDIR, "no-workdir")
        self.assertEqual(self.guard.BASE_FENCE_BLOCKED, "base-checkout")
        for path, expected in ((self.B, True), (self.BSUB, True), (self.W, False), (self.WSUB, False),
                               (self.OUT, False), (self.LOST, True)):
            with self.subTest(path=path):
                self.assertIs(self.guard.is_base_checkout(path), expected)
        self.assertIs(self.guard.is_base_checkout(""), False)
        self.assertIs(self.guard.is_base_checkout(None), False)

    def test_writers_allowed_in_secondary_worktree(self):
        self.rows([(c, "W", "allow") for c in FENCE_WRITERS] + [(c, "WSUB", "allow") for c in FENCE_WRITERS[:4]])

    def test_writers_blocked_in_base_checkout(self):
        self.rows([(c, "B", "block") for c in FENCE_WRITERS] + [(c, "BSUB", "block") for c in FENCE_WRITERS[:4]])

    def test_readonly_commands_allowed_in_base_checkout(self):
        self.rows([(c, "B", "allow") for c in FENCE_READONLY_AT_BASE] + [(c, "W", "allow") for c in FENCE_READONLY_AT_BASE])

    def test_readonly_commands_need_no_workdir(self):
        self.rows([(c, None, "allow") for c in FENCE_READONLY_AT_BASE])
        for cwd in ("B", "W"):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.verdict("git status", None, cwd=cwd), "allow")

    def test_ref_and_history_commands_blocked_everywhere(self):
        self.rows([(c, "B", "block") for c in FENCE_ANYWHERE] + [(c, "W", "block") for c in FENCE_ANYWHERE])

    def test_detached_worktree_under_dot_worktrees_is_allowed(self):
        self.rows([(c, "B", "allow") for c in FENCE_WORKTREE_ADD_OK] + [(c, "W", "allow") for c in FENCE_WORKTREE_ADD_OK])

    def test_dash_c_chain(self):
        self.rows([
            ("git -C @B reset --hard", "W", "block"), ("git -C @W reset --hard", "B", "allow"),
            ("git -C @B log -1", "W", "allow"), ("git -C ../.. reset --hard", "W", "block"),
            ("git -C .. -C .. reset --hard", "W", "block"), ("git -C @W -C @B reset --hard", "W", "block"),
            ("git -C @B -C .worktrees/w1 reset --hard", "B", "allow"),
            ("git -C $X reset --hard", "W", "block"), ("git -C \"$(pwd)/..\" reset --hard", "W", "block"),
            ("git -C `pwd` reset --hard", "W", "block"), ("git -C ~ reset --hard", "W", "block"),
            ("git -C '*' reset --hard", "W", "block"), ("git -C . reset --hard", "B", "block"),
            ("git -C @WSUB reset --hard", "B", "allow"), ("git -C @OUT merge x", "B", "allow"),
        ])

    def test_dash_c_msys_drive_path(self):
        if os.name != "nt":
            self.skipTest("MSYS drive paths (/c/...) only exist on Windows")
        drive, rest = self.B[0].lower(), self.B[2:]
        self.assertEqual(self.verdict(f"git -C /{drive}{rest} reset --hard", "W"), "block")
        self.assertEqual(self.verdict(f"git -C /{drive}{rest}/.worktrees/w1 reset --hard", "B"), "allow")

    def test_git_dir_work_tree_and_env_redirects(self):
        self.rows([
            ("GIT_DIR=@B/.git git reset --hard", "W", "block"), ("GIT_DIR=@B/.git git log -1", "W", "allow"),
            ("GIT_WORK_TREE=@B git reset --hard", "W", "block"), ("GIT_COMMON_DIR=@B/.git git commit -m x", "W", "block"),
            ("GIT_INDEX_FILE=x git add a", "W", "block"), ("export GIT_WORK_TREE=@B\ngit reset --hard", "W", "block"),
            ("export GIT_DIR=@B/.git; git merge x", "W", "block"), ("env GIT_DIR=@B/.git git merge x", "W", "block"),
            ("env -C @B git reset --hard", "W", "block"), ("env --chdir=@B git reset --hard", "W", "block"),
            ("git --git-dir=@B/.git reset --hard", "W", "block"), ("git --work-tree=@B reset --hard", "W", "block"),
            ("git --git-dir @B/.git log", "W", "allow"), ("GIT_CONFIG_COUNT=1 git merge x", "W", "block"),
            ("git -c core.worktree=@B reset --hard", "W", "block"), ("git -c user.name=a commit -m x", "W", "allow"),
            ("git -c user.name=a commit -m x", "B", "block"),
        ])

    def test_cd_with_mutating_git_is_blocked(self):
        self.rows([
            ("cd @B && git merge x", "W", "block"), ("cd @B; git reset --hard", "W", "block"),
            ("pushd @B && git reset --hard", "W", "block"), ("popd; git commit -m x", "W", "block"),
            ("cd .. && git commit -m x", "W", "block"), ("{ cd @B; git merge x; }", "W", "block"),
            ("if true; then cd @B; fi; git reset --hard", "W", "block"), ("bash -c 'cd @B && git merge x'", "W", "block"),
            ("cd src && git status", "W", "allow"), ("cd src && npm test", "W", "allow"),
            ("git commit -m 'fix cd script'", "W", "allow"),
        ])

    def test_shell_wrappers_and_obfuscation_blocked_in_base(self):
        self.rows([(c, "B", "block") for c in FENCE_BYPASS_AT_BASE])

    def test_shell_wrappers_do_not_overblock_in_worktree(self):
        self.rows([(c, "W", "allow") for c in FENCE_BYPASS_AT_WORKTREE_OK])

    def test_wrapped_anywhere_commands_blocked_in_worktree(self):
        self.rows([
            ("bash -c 'git branch -D x'", "W", "block"), ("sudo git update-ref -d refs/heads/x", "W", "block"),
            ("echo hi\ngit gc", "W", "block"), ("eval \"git push . HEAD:x\"", "W", "block"),
            ("git commit -m 'x' && git stash drop", "W", "block"), ("env -S 'git stash pop'", "W", "block"),
        ])

    def test_missing_workdir_and_unknown_cwd(self):
        for cwd in ("B", "W", None):
            with self.subTest(cwd=cwd):
                for command in ("git merge x", "git reset --hard", "git commit -m x", "git checkout -b x"):
                    hit = self.fence(command, None, cwd=cwd)
                    self.assertEqual(hit[0], "no-workdir", command)
                self.assertIsNone(self.fence("git status", None, cwd=cwd))
                self.assertIsNone(self.fence("git log -1 | tail -2", None, cwd=cwd))
                self.assertIsNone(self.fence("ls -la", None, cwd=cwd))
                self.assertIsNone(self.fence("npm test", None, cwd=cwd))
                self.assertIsNone(self.fence("cd src && npm test", None, cwd=cwd))

    def test_unresolvable_explicit_workdir_asks_for_a_new_workdir(self):
        hit = self.guard.check_base_fence("terminal", {"command": "git merge x", "workdir": "rel"}, "t",
                                          resolver=lambda p, t: None, root_fn=lambda t: self.B)
        self.assertEqual(hit[0], "no-workdir")
        self.assertIsNone(self.guard.check_base_fence("terminal", {"command": "git status", "workdir": "rel"}, "t",
                                                      resolver=lambda p, t: None, root_fn=lambda t: self.B))

    def test_workdir_locations(self):
        self.rows([
            ("git reset --hard", "REL", "block"), ("git reset --hard", "BSUB", "block"),
            ("git reset --hard", "WSUB", "allow"), ("git reset --hard", "LOST", "block"),
            ("git status", "LOST", "allow"), ("git init", "OUT", "allow"), ("git merge x", "OUT", "allow"),
            ("git clone https://example.com/x.git y", "OUT", "allow"),
        ])

    def test_worktree_that_lost_its_git_file_is_treated_as_base(self):
        gone = Path(self.B) / ".worktrees" / "gone"
        gone.mkdir()
        self.addCleanup(shutil.rmtree, str(gone), True)
        self.assertEqual(self.verdict("git reset --hard", gone.as_posix()), "block")

    def test_two_messages_are_distinct_kinds(self):
        no_wd = self.fence("git merge x", None, cwd="W")
        located = self.fence("git merge x", "B")
        self.assertEqual((no_wd[0], located[0]), ("no-workdir", "base-checkout"))
        self.assertNotEqual(no_wd[1], located[1])
        self.assertIn("git merge", located[1])

    def test_process_input_is_fenced_without_a_workdir(self):
        for tool in ("process_manage", "process"):
            for cwd in ("B", "W"):
                with self.subTest(tool=tool, cwd=cwd):
                    hit = self.fence("", None, cwd=cwd, tool=tool,
                                     args={"action": "submit", "session_id": "p", "data": "git reset --hard"})
                    self.assertEqual(hit[0], "base-checkout")
                    for data in ("git status", "ls", "npm test", ""):
                        self.assertIsNone(self.fence("", None, cwd=cwd, tool=tool,
                                                     args={"action": "submit", "session_id": "p", "data": data}))
                    self.assertIsNone(self.fence("", None, cwd=cwd, tool=tool,
                                                 args={"action": "poll", "session_id": "p", "data": "git reset --hard"}))

    def test_out_of_scope_tools_and_malformed_args(self):
        self.assertIsNone(self.guard.check_base_fence("write_file", {"path": "x", "content": "git reset --hard"}, "t"))
        self.assertIsNone(self.guard.check_base_fence("execute_code", {"code": "git reset"}, "t"))
        self.assertIsNone(self.guard.check_base_fence("terminal", None, "t"))
        self.assertIsNone(self.guard.check_base_fence("terminal", {"command": None}, "t"))
        self.assertIsNone(self.guard.check_base_fence("terminal", {"command": 5}, "t"))
        self.assertIsNone(self.guard.check_base_fence("terminal", {}, "t"))

    def test_commands_without_git_never_touch_the_filesystem(self):
        boom = mock.Mock(side_effect=AssertionError("touched"))
        with mock.patch.object(self.guard, "find_repo_root", boom), \
                mock.patch.object(self.guard, "_split_segments", boom):
            for command in ("ls -la", "npm test", "cd x && make", "echo hi\nrm -rf build"):
                with self.subTest(command=command):
                    self.assertIsNone(self.fence(command, "B"))
        with mock.patch.object(self.guard, "find_repo_root", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.fence("git merge x", "B")

    def test_unreadable_git_text_fails_closed(self):
        self.assertEqual(self.verdict("bash -c \"bash -c \\\"bash -c 'git status'\\\"\"", "W"), "block")
        self.assertEqual(self.verdict("bash -c", "W"), "allow")

    def grid(self, commands, expected, wheres):
        for command in commands:
            for where in wheres:
                with self.subTest(command=command, where=where):
                    self.assertEqual(self.verdict(command, where), expected)

    def test_f1_exec_config_and_pager_blocked_at_base_and_without_workdir(self):
        self.grid(FENCE_EXEC_CONFIG, "block", ("B", None))

    def test_f1_exec_config_is_not_checked_in_a_secondary_worktree(self):
        self.grid(FENCE_EXEC_CONFIG, "allow", ("W",))

    def test_f1_always_blocked_config_and_env_in_every_directory(self):
        self.grid(FENCE_EXEC_ALWAYS, "block", ("B", "W", None))

    def test_rev2_inline_exec_env_blocked_at_base_and_without_workdir_only(self):
        self.grid(FENCE_EXEC_ENV_INLINE, "block", ("B", None))
        self.grid(FENCE_EXEC_ENV_INLINE, "allow", ("W",))

    def test_rev2_harmless_config_and_env_allowed_at_base(self):
        self.grid(FENCE_BASE_CONFIG_OK, "allow", ("B", "W", None))

    def test_rev2_worktree_regressions_stay_allowed(self):
        self.grid(FENCE_REGRESSION_AT_WORKTREE, "allow", ("W",))

    def test_rev2_exec_checks_follow_the_resolved_destination(self):
        self.rows([
            ("git -C @B -c core.pager=x log", "W", "block"), ("git -C @W -c core.pager=x log", "B", "allow"),
            ("git -C $X -c core.pager=x log", "W", "block"), ("PAGER=x git -C @B log", "W", "block"),
            ("PAGER=x git -C @W log", "B", "allow"), ("git -C @B -c color.ui=always log", "W", "allow"),
            ("git -C @W -c core.sshCommand=x push origin w", "B", "allow"),
            ("git -C @B -c core.sshCommand=x push origin w", "W", "block"),
            ("git -c core.pager=x -C @B log", "W", "block"),
        ])

    def test_rev2_exec_checks_apply_to_process_input(self):
        for data, expected in (("git -c core.pager=x log", "base-checkout"), ("PAGER=x git log", "base-checkout"),
                               ("git -c color.ui=always log", None), ("git log", None)):
            with self.subTest(data=data):
                hit = self.fence("", None, cwd="W", tool="process_manage",
                                 args={"action": "submit", "session_id": "p", "data": data})
                self.assertEqual(hit[0] if hit else None, expected)

    def test_r1_remote_helpers_and_upload_pack_blocked_everywhere(self):
        self.grid(FENCE_REMOTE_EXEC, "block", ("B", "W", None))

    def test_r1_ordinary_remote_commands_still_work(self):
        self.grid(FENCE_REMOTE_OK_ANYWHERE, "allow", ("B", "W", None))
        self.grid(FENCE_REMOTE_OK_AT_WORKTREE, "allow", ("W",))

    def test_r2_shell_reading_stdin_that_mentions_git_is_blocked(self):
        self.grid(FENCE_STDIN_SHELL, "block", ("B", "W", None))

    def test_r2_shells_with_a_script_or_command_text_are_not_stdin_shells(self):
        self.grid(FENCE_STDIN_SHELL_OK_AT_WORKTREE, "allow", ("W",))
        self.assertEqual(self.verdict("fish -c 'git commit -m x'", "B"), "block")
        self.assertEqual(self.verdict("ash -c 'git reset --hard'", "B"), "block")

    def test_r2_stdin_shell_is_a_blocked_kind_not_a_rerun(self):
        self.assertEqual(self.fence("bash <<< 'git reset --hard'", "W")[0], "base-checkout")

    def test_r3_reflog_only_reads_are_allowed(self):
        self.grid(FENCE_REFLOG_BLOCKED, "block", ("B", "W", None))
        self.grid(FENCE_REFLOG_OK, "allow", ("B", "W", None))

    def test_r4_history_rewriting_commands_blocked_everywhere(self):
        self.grid(FENCE_REWRITE_ANYWHERE, "block", ("B", "W", None))
        self.assertEqual(self.verdict("git rebase --update-refs main", "W"), "allow")
        self.assertEqual(self.verdict("git fast-import", "W"), "allow")

    def test_rev2_standalone_pager_editor_exports_are_blocked(self):
        self.grid(FENCE_PERSIST_ENV_BLOCKED, "block", ("B", "W", None))
        self.grid(FENCE_PERSIST_ENV_OK, "allow", ("B", "W", None))
        hit = self.fence("", None, tool="process_manage",
                         args={"action": "submit", "session_id": "p", "data": "export PAGER=less"})
        self.assertEqual(hit[0], "base-checkout")

    def test_rev2_standalone_export_check_never_touches_the_filesystem_for_other_commands(self):
        boom = mock.Mock(side_effect=AssertionError("touched"))
        with mock.patch.object(self.guard, "find_repo_root", boom), \
                mock.patch.object(self.guard, "_split_segments", boom):
            for command in ("ls -la", "export FOO=bar", "unset PAGER", "echo hi"):
                with self.subTest(command=command):
                    self.assertIsNone(self.fence(command, "B"))

    def test_rev2_ag_with_pager_is_not_a_pure_read(self):
        self.assertTrue(self.guard._fence_pure_read(["ag", "git"]))
        self.assertFalse(self.guard._fence_pure_read(["ag", "--pager", "x", "git"]))
        self.assertFalse(self.guard._fence_pure_read(["ag", "--pager=x", "git"]))
        self.assertFalse(self.guard._fence_pure_read(["rg", "--pre", "x", "git"]))
        self.assertFalse(self.guard._fence_pure_read(["rg", "--hostname-bin=x", "git"]))
        self.assertEqual(self.verdict("ag git", "B"), "allow")
        self.assertEqual(self.verdict("ag --pager git reset x", "B"), "block")
        self.assertEqual(self.verdict("ag --pager git reset x", "W"), "allow")

    def test_rev2_config_file_reads_allowed_writes_blocked(self):
        self.grid(FENCE_CONFIG_FILE_READS, "allow", ("B", "W", None))
        self.grid(FENCE_CONFIG_FILE_WRITES, "block", ("B", "W", None))

    def test_rev2_rerun_kind_for_cd_env_chdir_git_dir_and_dash_c_variables(self):
        for command, where in (
                ("cd @B && git merge x", "W"), ("pushd @B && git reset --hard", "W"), ("cd .. && git commit -m x", "W"),
                ("env -C @B git reset --hard", "W"), ("env --chdir=@B git reset --hard", "W"),
                ("GIT_DIR=@B/.git git reset --hard", "W"), ("GIT_WORK_TREE=@B git reset --hard", "W"),
                ("GIT_INDEX_FILE=x git add a", "W"), ("git -C $X reset --hard", "W"), ("git -C `pwd` merge x", "W"),
                ("git -C ~ reset --hard", "W"), ("git --git-dir=@B/.git reset --hard", "W"),
                ("git --work-tree=@B reset --hard", "W"), ("bash -c 'cd @B && git merge x'", "W"),
                ("{ cd @B; git merge x; }", "W"), ("cd @B && git merge x", None), ("GIT_DIR=x git reset --hard", None)):
            with self.subTest(command=command, where=where):
                hit = self.fence(command, where)
                self.assertIsNotNone(hit)
                self.assertEqual(hit[0], "rerun")
        self.assertEqual(self.guard.BASE_FENCE_RERUN, "rerun")

    def test_rev2_blocked_kind_only_for_base_destinations_and_block_everywhere_commands(self):
        for command, where in (
                ("git -C @B reset --hard", "W"), ("git reset --hard", "B"), ("git merge x", "B"),
                ("git -C . reset --hard", "B"), ("git branch -D x", "W"), ("git reflog expire --all", "W"),
                ("git -c protocol.ext.allow=always fetch x", "W"), ("export GIT_DIR=@B/.git", "W"),
                ("git -c core.pager=x log", "B"), ("git fetch --upload-pack=x origin", "W"),
                ("git filter-branch --all", "W")):
            with self.subTest(command=command, where=where):
                hit = self.fence(command, where)
                self.assertIsNotNone(hit)
                self.assertEqual(hit[0], "base-checkout")
        self.assertEqual(self.fence("git merge x", None, cwd="W")[0], "no-workdir")

    def test_rev2_input_limits_fail_closed_before_parsing(self):
        boom = mock.Mock(side_effect=AssertionError("parsed"))
        edge = "git status # " + "x" * (64 * 1024 - len("git status # "))
        self.assertEqual(len(edge), 64 * 1024)
        self.assertEqual(self.verdict(edge, "W"), "allow")
        with mock.patch.object(self.guard, "_split_segments", boom):
            for command in (edge + "x", "git status # " + "x" * 70000, "git log " + "(" * 2001,
                            "echo " + "(" * 2001 + " git log"):
                for where in ("B", "W", None):
                    with self.subTest(length=len(command), where=where):
                        hit = self.fence(command, where)
                        self.assertIsNotNone(hit)
                        self.assertEqual(hit[0], "rerun")
                        self.assertIn("chia nhỏ", hit[1])
        self.assertEqual(self.verdict("git log " + "(" * 2000, "W"), "allow")
        with mock.patch.object(self.guard, "_split_segments", boom):
            self.assertIsNone(self.fence("ls " + "x" * 70000, "B"))
            self.assertIsNone(self.fence("echo " + "(" * 3000, "B"))

    def test_f1_harmless_config_overrides_still_allowed(self):
        self.grid(FENCE_EXEC_CONFIG_OK, "allow", ("B", "W", None))
        self.assertEqual(self.verdict("git -c user.name=a commit -m x", "W"), "allow")

    def test_f2_git_env_exports_blocked_without_any_mutating_git(self):
        self.grid(FENCE_ENV_EXPORTS, "block", ("B", "W", None))

    def test_f2_git_env_exports_blocked_for_process_input(self):
        for data in ("export GIT_DIR=@B/.git", "export GIT_WORK_TREE=@B", "GIT_CONFIG_COUNT=1 git log"):
            with self.subTest(data=data):
                hit = self.fence("", None, tool="process_manage",
                                 args={"action": "submit", "session_id": "p", "data": self.sub(data)})
                self.assertIsNotNone(hit)
                self.assertEqual(hit[0], "base-checkout")

    def test_f2_unset_and_inline_read_only_env_stay_allowed(self):
        self.grid(FENCE_ENV_OK, "allow", ("B", "W", None))
        self.assertEqual(self.verdict("GIT_EDITOR=true git commit -m x", "W"), "allow")
        self.assertEqual(self.verdict("GIT_SEQUENCE_EDITOR=: git rebase main", "W"), "allow")
        self.assertEqual(self.verdict("GIT_AUTHOR_NAME=a git commit -m x", "W"), "allow")

    def test_f2_exported_git_dir_cannot_survive_into_a_later_reset(self):
        self.assertEqual(self.verdict("export GIT_DIR=@B/.git", "W"), "block")
        self.assertEqual(self.verdict("export GIT_WORK_TREE=@B", "W"), "block")
        self.assertEqual(self.verdict("git reset --hard", "W"), "allow")

    def test_f3_more_read_only_commands_allowed(self):
        self.grid(FENCE_READONLY_EXTRA, "allow", ("B", "W", None))

    def test_f3_tag_creation_is_a_write(self):
        self.grid(FENCE_TAG_WRITES, "block", ("B",))
        self.grid(FENCE_TAG_WRITES, "allow", ("W",))

    def test_f6_shared_ref_and_config_writes_blocked_everywhere(self):
        self.grid(FENCE_SHARED_WRITES, "block", ("B", "W", None))

    def test_f6_update_refs_rebase_is_not_blocked(self):
        self.assertEqual(self.verdict("git rebase --update-refs main", "W"), "allow")
        self.assertEqual(self.verdict("git rebase --update-refs main", "B"), "block")

    def test_f4_git_as_a_plain_argument_of_read_only_tools_is_data(self):
        self.grid(FENCE_TEXT_ARGS, "allow", ("B", "W", None))

    def test_f4_real_git_commands_in_other_segments_still_blocked(self):
        self.grid(FENCE_TEXT_ARGS_BLOCKED, "block", ("B",))
        for command in ("echo x | git reset", "grep x; git reset", "xargs git reset", "$(git reset)"):
            with self.subTest(command=command):
                self.assertEqual(self.verdict(command, None), "nowd")

    def test_f5_link_to_secondary_worktree_cannot_reach_base_with_dash_c(self):
        link = os.path.join(self._tmp.name, "linkw")
        try:
            if os.name == "nt":
                proc = subprocess.run(["cmd.exe", "/c", "mklink", "/J", link, os.path.normpath(self.W)],
                                      capture_output=True)
                if proc.returncode != 0:
                    self.skipTest("cannot create a directory junction here: " + proc.stderr.decode("utf-8", "replace"))
            else:
                os.symlink(self.W, link, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"cannot create a link to the secondary worktree here: {exc}")

        def drop():
            try:
                os.unlink(link)
            except OSError:
                os.rmdir(link)

        self.addCleanup(drop)
        self.assertTrue(os.path.samefile(link, self.W))
        for command in ("git -C ../.. reset --hard", "git -C .. -C .. reset --hard", "git -C ../../ merge x",
                        "git -C ../.. -C .worktrees/w1 -C ../.. reset --hard"):
            with self.subTest(command=command):
                self.assertEqual(self.verdict(command, link), "block")
        self.assertEqual(self.verdict("git reset --hard", link), "allow")
        self.assertEqual(self.verdict("git -C src reset --hard", link), "allow")
        self.assertEqual(self.verdict("git -C . merge x", link), "allow")


class BaseFenceWiringTests(PluginCase):
    WRITE_TOOLS = ("write_file", "patch", "terminal", "process", "execute_code")

    def setUp(self):
        super().setUp()
        self.B = _make_repo(self.base, "basecheckout").replace(chr(92), "/")
        self.W = _make_repo(self.base, "wt", worktree_style=True).replace(chr(92), "/")
        self.plain = str(self.base / "plain").replace(chr(92), "/")
        os.makedirs(self.plain)
        self.guard = self.plugin._load_guard()
        self.session = None
        patcher = mock.patch.object(self.guard, "_default_root_fn", lambda t: self.session)
        patcher.start()
        self.addCleanup(patcher.stop)

    def policy(self, **extra):
        data = {"agent": "worker-x", "edit": "allow", "shell": "allow", "guard": True, "base_fence": True}
        data.update(extra)
        self.write_policy(data)

    def term(self, command, workdir=None):
        args = {"command": command}
        if workdir:
            args["workdir"] = workdir
        return self.call("terminal", args)

    def test_base_checkout_blocked_with_location_message(self):
        self.policy()
        res = self.term("git merge --ff-only feature/x", self.B)
        self.assertBlocked(res, "[forge-permissions] worker-x: base-checkout fence:",
                           "Không thử cách vòng; trả blocker bắt đầu bằng guard: cho Forge")
        self.assertNotIn("chạy lại đúng lệnh", res["message"])

    def test_secondary_worktree_commands_pass_the_guard_too(self):
        self.policy()
        for command in ("git merge --ff-only feature/x", "git reset --hard HEAD", "git commit -m ok",
                        "git add src/a.py", "git checkout -b feature/y", "git status"):
            with self.subTest(command=command):
                self.assertIsNone(self.term(command, self.W))

    def test_rerun_message_differs_from_the_other_two(self):
        self.policy()
        self.session = self.W
        rerun = self.term("cd " + self.B + " && git merge x", self.W)
        self.assertBlocked(rerun, "[forge-permissions] worker-x: base-checkout fence: chạy lại với workdir=",
                           "chạy git đứng riêng")
        self.assertNotIn("guard:", rerun["message"])
        self.assertNotIn("chạy lại đúng lệnh", rerun["message"])
        missing = self.term("git merge x")
        located = self.term("git merge x", self.B)
        self.assertEqual(len({rerun["message"], missing["message"], located["message"]}), 3)
        for command in ("env -C " + self.B + " git reset --hard", "GIT_DIR=" + self.B + "/.git git reset --hard",
                        "git -C $X merge x", "git log " + "(" * 2001):
            with self.subTest(command=command):
                self.assertBlocked(self.term(command, self.W), "chạy lại với workdir=")

    def test_stdin_shell_and_exec_config_at_base_use_the_blocked_message(self):
        self.policy()
        for command, where in (("echo 'git reset --hard' | bash", self.W), ("bash <<< 'git reset --hard'", self.B),
                               ("git -c core.pager=x log", self.B), ("git reflog drop", self.W)):
            with self.subTest(command=command):
                res = self.term(command, where)
                self.assertBlocked(res, "base-checkout fence:", "trả blocker bắt đầu bằng guard: cho Forge")
                self.assertNotIn("chạy lại với workdir=", res["message"])

    def test_worktree_regressions_pass_the_hook(self):
        self.policy(guard=False)
        for command in ("GIT_SEQUENCE_EDITOR=\"sed -i s/pick/squash/\" git rebase -i HEAD~3", "PAGER=less git log",
                        "git -c core.sshCommand=\"ssh -i k\" push origin w", "git -c core.pager=cat log",
                        "git -c credential.helper= push origin w", "git -c core.editor=true rebase --continue"):
            with self.subTest(command=command):
                self.assertIsNone(self.term(command, self.W))

    def test_missing_workdir_message_differs_from_location_message(self):
        self.policy()
        self.session = self.W
        missing = self.term("git merge x")
        located = self.term("git merge x", self.B)
        self.assertBlocked(missing, "[forge-permissions] worker-x: base-checkout fence: chạy lại đúng lệnh với workdir=")
        self.assertNotIn("guard:", missing["message"])
        self.assertNotEqual(missing["message"], located["message"])
        self.assertIsNone(self.term("git status"))

    def test_invalid_base_fence_type_blocks_every_edit_and_shell_call(self):
        for label, value in (("string", "yes"), ("true_string", "true"), ("int", 1), ("zero", 0), ("null", None),
                             ("list", []), ("dict", {})):
            with self.subTest(label):
                self.write_policy({"agent": "a", "base_fence": value})
                for tool in self.WRITE_TOOLS:
                    self.assertBlocked(self.call(tool, {"command": "ls", "path": "x"}),
                                       "forge-permissions.json unreadable")
                self.assertBlocked(self.call("process_manage", {"action": "submit", "data": "ls"}), "unreadable")
                self.assertIsNone(self.call("read_file", {"path": "x"}))
        self.write_policy({"agent": "a", "base_fence": False})
        self.assertIsNone(self.term("git merge x", self.B))

    def test_fence_exception_blocks_the_hook(self):
        self.policy(guard=False)
        with mock.patch.object(self.guard, "check_base_fence", side_effect=RuntimeError("boom")):
            self.assertBlocked(self.term("git status", self.B), "RuntimeError", "edit/shell blocked")
            self.assertBlocked(self.call("process_manage", {"action": "submit", "data": "git status"}), "RuntimeError")
            self.assertIsNone(self.call("process_manage", {"action": "poll"}))
            self.assertIsNone(self.call("read_file", {"path": "x"}))

    def test_fence_import_failure_blocks_the_hook(self):
        self.policy(guard=False)
        self.plugin._guard_module = None
        with mock.patch.object(self.plugin.importlib.util, "spec_from_file_location", side_effect=OSError("no guard.py")):
            self.assertBlocked(self.term("ls", self.B), "OSError")

    def test_unknown_cwd_still_runs_ordinary_commands(self):
        self.policy(guard=False)
        self.session = None
        self.assertIsNone(self.term("ls"))
        self.assertIsNone(self.term("npm test"))
        self.assertIsNone(self.term("git status"))
        self.assertBlocked(self.term("git reset --hard"), "base-checkout fence: chạy lại đúng lệnh với workdir=")

    def test_ui_qa_profile_runs_ls_outside_a_repo(self):
        self.write_policy({"agent": "ui-qa", "edit": "deny", "shell": "allow", "mcp": ["figwright"],
                           "mcp_known": ["figwright"], "base_fence": True})
        self.assertIsNone(self.term("ls", self.plain))
        self.assertIsNone(self.term("git status", self.plain))
        self.assertIsNone(self.term("git merge x", self.plain))
        self.assertIsNone(self.term("git commit -m x", self.W))
        self.assertBlocked(self.term("git merge x", self.B), "base-checkout fence")

    def test_profiles_without_the_key_are_not_fenced(self):
        self.write_policy({"agent": "forge", "edit": "allow", "shell": "allow"})
        self.assertIsNone(self.term("git merge x", self.B))
        self.assertIsNone(self.call("process_manage", {"action": "submit", "data": "git reset --hard"}))
        self.write_policy({"agent": "agentgit", "edit": "allow", "shell": "allow", "base_fence": False})
        self.assertIsNone(self.term("git branch -D x", self.B))

    def test_fence_runs_before_the_ask_directive(self):
        self.policy(guard=False, shell="ask")
        self.assertBlocked(self.term("git merge x", self.B), "base-checkout fence")
        self.assertEqual(self.term("ls", self.B)["action"], "approve")
        self.assertEqual(self.term("git commit -m x", self.W)["action"], "approve")

    def test_directive_deny_is_reported_first(self):
        self.policy(shell="deny")
        self.assertBlocked(self.term("git merge x", self.B), "denied")

    def test_cross_review_shell_dict(self):
        self.write_policy({"agent": "cross-review", "edit": "deny",
                           "shell": {"*": "deny", "git show*": "allow", "git status*": "allow", "git log*": "allow",
                                     "git diff*": "allow"},
                           "base_fence": True})
        self.assertIsNone(self.term("git status", self.B))
        self.assertIsNone(self.term("git log -1", self.B))
        self.assertIsNone(self.term("git show HEAD", self.W))
        self.assertBlocked(self.term("git merge x", self.B), "denied")
        self.assertBlocked(self.term("git status; git reset --hard", self.B), "base-checkout fence")
        self.assertBlocked(self.term("git log -1 && git branch -D x", self.W), "base-checkout fence")
        self.assertIsNone(self.term("git status && git reset --hard", self.W))
        self.assertBlocked(self.term("ls", self.B), "denied")

    def test_process_stdin_is_fenced(self):
        self.policy()
        self.session = self.W
        for tool in ("process_manage", "process"):
            with self.subTest(tool):
                self.assertBlocked(self.call(tool, {"action": "submit", "session_id": "p", "data": "git reset --hard"}),
                                   "base-checkout fence")
                self.assertIsNone(self.call(tool, {"action": "poll", "session_id": "p"}))
                self.assertIsNone(self.call(tool, {"action": "submit", "session_id": "p", "data": "git status"}))

    def test_fence_runs_before_the_guard(self):
        self.policy()
        res = self.term("git add -A", self.B)
        self.assertBlocked(res, "base-checkout fence")
        self.assertNotIn("git-add-all", res["message"])
        self.assertBlocked(self.term("git add -A", self.W), "worker-x: git-add-all blocked")

    def test_guard_behaviour_for_workers_is_unchanged(self):
        self.policy()
        self.assertIsNone(self.call("write_file", {"path": self.W + "/a.txt"}))
        self.assertBlocked(self.call("write_file", {"path": self.plain + "/a.txt"}), "unresolved")
        self.assertBlocked(self.term("ls", self.plain), "unresolved")
        self.assertIsNone(self.term("ls", self.W))

    def test_edit_tools_are_not_fenced(self):
        self.policy(guard=False)
        self.assertIsNone(self.call("write_file", {"path": self.B + "/a.txt"}))
        self.assertIsNone(self.call("patch", {"path": self.B + "/a.txt"}))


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

    def test_deny_tools_only_for_workers_and_agentgit(self):
        for name in ("worker-low", "worker-medium", "worker-high", "agentgit"):
            self.assertEqual(self.policy(name)["deny_tools"], ["execute_code", "browser_exec"], name)
        for name in ("forge", "arbiter", "sentinel", "doc-writer"):
            self.assertNotIn("deny_tools", self.policy(name), name)
        self.assertNotIn("guard", self.policy("agentgit"))

    def test_fence_profiles_have_base_fence_true(self):
        expected = {"worker-low", "worker-medium", "worker-high", "ui-qa", "arbiter", "sentinel", "cross-review"}
        self.assertEqual(set(self.sync.FENCE_PROFILES), expected)
        for name in sorted(expected):
            self.assertIs(self.policy(name)["base_fence"], True, name)

    def test_coordinator_and_agentgit_have_no_base_fence_key(self):
        for name in ("forge", "agentgit", "doc-writer", "brainstorm", "plan-review", "context-explorer", "ux-ui"):
            self.assertNotIn("base_fence", self.policy(name), name)
        self.assertNotIn("forge", self.sync.FENCE_PROFILES)
        self.assertNotIn("agentgit", self.sync.FENCE_PROFILES)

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
