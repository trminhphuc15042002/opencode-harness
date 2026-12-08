import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import claude_agent_guard as guard  # noqa: E402
import sync_claude_code as sync  # noqa: E402

READ_ONLY = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\nvariant: medium\npermission:\n  edit: deny\n  shell: deny\n  subagent: deny\n---\nBODY LINE\n"
GIT_ONLY = (
    "---\ndescription: d\nmode: subagent\nmodel: claude-agent/haiku\nvariant: low\npermission:\n"
    '  edit: deny\n  shell:\n    "*": deny\n    "git show*": allow\n    "git diff*": allow\n---\nBODY\n'
)


# Every spelling of a network or NT device path (and padded ones, which the file tools trim) the shared rule must refuse.
NETWORK_SPELLINGS = [
    "//h/s/x", "\\\\h\\s\\x", "\\/h/s/x", "/\\h\\s\\x", "///h", "//", "\\/", "/\\",
    "\\??\\UNC\\h\\s\\x", "/??/UNC/h/s/x", "\\??/UNC/h/s/x", "/??\\UNC\\h\\s", "\\??\\C:\\x", "/??/C:/x", "\\?\\C:\\x", "/?/C:/x",
    "\\\\?\\C:\\x", "\\\\.\\C:\\x", "//?/C:/x", "//./C:/x",
    " //h/s/x", "//h/s/x ", "\t//h/s", "//h/s/x\n", " E:/p/a.ts", "E:/p/a.ts ", " x", "x\n", " ", "  ",
]
LOCAL_PATHS = ["E:/p/a.ts", "E:\\p\\a.ts", "/e/config/x", "/home/u/x", "src/a.ts", "./a", "../a", "a b/c", "C:/x//y", "\\a\\b", "a?b", "src//a.ts", "x", "**/*.md", "*.ts"]


def parse_out(text):
    fm, body = sync.split_frontmatter(text)
    return fm, body


class TranslateTest(unittest.TestCase):
    def test_read_only_agent(self):
        fm, body = sync.split_frontmatter(READ_ONLY)
        fm_out, body_out = parse_out(sync.translate("arbiter", fm, body))
        self.assertEqual(fm_out["name"], "arbiter")
        self.assertEqual(fm_out["model"], "claude-opus-5-5")
        self.assertEqual(fm_out["effort"], "medium")
        self.assertEqual(
            fm_out["disallowedTools"], "Edit, Write, NotebookEdit, Bash, PowerShell, Monitor, Agent"
        )
        self.assertNotIn("hooks", fm_out)
        self.assertTrue(body_out.rstrip().endswith("BODY LINE"))
        self.assertIn(sync.MARKER, body_out)

    def test_shell_allowlist_becomes_hook(self):
        fm, body = sync.split_frontmatter(GIT_ONLY)
        fm_out, _ = parse_out(sync.translate("cross-review", fm, body))
        self.assertNotIn("Bash", fm_out["disallowedTools"])
        cmd = fm_out["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertIn('--allow "git show*"', cmd)
        self.assertIn('--allow "git diff*"', cmd)
        self.assertEqual(fm_out["hooks"]["PreToolUse"][0]["matcher"], "Bash|PowerShell|Monitor")

    def test_unmapped_model_is_an_error(self):
        fm, body = sync.split_frontmatter(READ_ONLY.replace("claude-agent/opus", "other/x"))
        with self.assertRaises(sync.SyncError):
            sync.translate("x", fm, body)

    def test_path_scoped_edit_is_refused(self):
        text = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\npermission:\n  edit:\n    '*': ask\n---\nB\n"
        fm, body = sync.split_frontmatter(text)
        with self.assertRaises(sync.SyncError):
            sync.translate("x", fm, body)

    def test_edit_allowed_except_some_paths_becomes_a_denylist(self):
        text = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\npermission:\n  edit:\n    '*': allow\n    'a/b.md': deny\n---\nB\n"
        fm, _ = parse_out(sync.translate("x", *sync.split_frontmatter(text)))
        entries = fm["hooks"]["PreToolUse"]
        self.assertEqual([e["matcher"] for e in entries], ["Edit|Write|NotebookEdit"])
        self.assertIn('path-denylist --deny "a/b.md"', entries[0]["hooks"][0]["command"])
        self.assertNotIn("disallowedTools", fm)

    def test_deny_before_allow_is_refused(self):
        text = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\npermission:\n  edit:\n    '*': deny\n    'x/a': deny\n    'x/*': allow\n---\nB\n"
        with self.assertRaisesRegex(sync.SyncError, "after the allow"):
            sync.translate("x", *sync.split_frontmatter(text))

    @staticmethod
    def shell_hook(rules, name="x"):
        fm = {"description": "d", "model": "claude-agent/opus", "permission": {"shell": rules}}
        return parse_out(sync.translate(name, fm, "B"))[0]["hooks"]["PreToolUse"][0]["hooks"][0]["command"]

    def test_shell_deny_rules_become_deny_flags_before_owner(self):
        cmd = self.shell_hook({"*": "deny", "tool *": "allow", "tool x*": "allow", "*bad*": "deny", "*worse*": "deny"})
        self.assertIn('bash-allowlist --allow "tool *" --allow "tool x*" --deny "*bad*" --deny "*worse*" --owner "x"', cmd)
        self.assertTrue(cmd.endswith('--owner "x"'))

    def test_shell_deny_rules_keep_otherwise_ask_before_owner(self):
        cmd = self.shell_hook({"*": "ask", "tool *": "allow", "*bad*": "deny"})
        self.assertIn('--allow "tool *" --deny "*bad*" --otherwise ask --owner "x"', cmd)

    def test_shell_deny_rule_before_allow_rule_is_refused(self):
        fm = {"description": "d", "model": "claude-agent/opus", "permission": {"shell": {"*": "deny", "*bad*": "deny", "tool *": "allow"}}}
        with self.assertRaisesRegex(sync.SyncError, "after the allow"):
            sync.translate("x", fm, "B")

    def test_shell_rules_other_than_allow_and_deny_are_still_refused(self):
        fm = {"description": "d", "model": "claude-agent/opus", "permission": {"shell": {"*": "deny", "a *": "ask"}}}
        with self.assertRaises(sync.SyncError):
            sync.translate("x", fm, "B")

    def test_hook_patterns_that_break_the_command_line_are_refused(self):
        for bad in ('a"b', "a$b", "a`b", "a\\", "tool \\"):
            for action in ("allow", "deny"):
                rules = {"*": "deny", "ok *": "allow"}
                rules[bad] = action
                fm = {"description": "d", "model": "claude-agent/opus", "permission": {"shell": rules}}
                with self.subTest(pattern=bad, action=action):
                    with self.assertRaisesRegex(sync.SyncError, "pattern"):
                        sync.translate("x", fm, "B")
        fm = {"description": "d", "model": "claude-agent/opus", "permission": {"edit": {"*": "deny", "a$b": "allow"}}}
        with self.assertRaisesRegex(sync.SyncError, "pattern"):
            sync.translate("x", fm, "B")

    def test_hook_patterns_with_inner_backslash_question_mark_and_star_are_kept(self):
        cmd = self.shell_hook({"*": "deny", "tool ?E:\\a\\b? *": "allow", "*a.py* *-o*": "deny"})
        self.assertIn('--allow "tool ?E:\\a\\b? *" --deny "*a.py* *-o*"', cmd)

    @staticmethod
    def with_tools(rules, **perm):
        fm = {"description": "d", "model": "claude-agent/opus", "permission": {"tools": rules, **perm}}
        return parse_out(sync.translate("x", fm, "B"))[0]

    def test_tools_map_becomes_the_tools_allowlist_in_order(self):
        fm = self.with_tools({"*": "deny", "Read": "allow", "Bash": "allow", "mcp__srv__*": "allow", "mcp__srv__one": "allow"}, edit="deny", subagent="deny")
        self.assertEqual(fm["tools"], "Read, Bash, mcp__srv__*, mcp__srv__one")
        self.assertEqual(fm["disallowedTools"], "Edit, Write, NotebookEdit, Agent")
        self.assertEqual(list(fm)[:5], ["name", "description", "model", "tools", "disallowedTools"])
        self.assertNotIn("tools", parse_out(sync.translate("x", {"description": "d", "model": "claude-agent/opus"}, "B"))[0])

    def test_tools_rule_that_cannot_be_a_safe_allowlist_is_refused(self):
        bad_rules = [
            ("a list", ["Read"]), ("allow by default", {"*": "allow", "Read": "allow"}), ("no default", {"Read": "allow"}), ("nothing allowed", {"*": "deny"}),
            ("a deny rule", {"*": "deny", "Read": "allow", "Bash": "deny"}), ("ask", {"*": "deny", "Read": "ask"}),
        ]
        for label, rules in bad_rules:
            with self.subTest(label), self.assertRaises(sync.SyncError):
                self.with_tools(rules)
        for entry in ("mcp__*", "mcp__x", "mcp__x__", "mcp__x__a*", "read", "Bash(git *)", "Re*", "a b", "Read,Write", "mcp__x__*,Bash", ""):
            with self.subTest(entry=entry), self.assertRaisesRegex(sync.SyncError, "tools entry"):
                self.with_tools({"*": "deny", entry: "allow"})

    def test_tools_allowlist_cannot_name_a_tool_that_another_permission_denies(self):
        for perm, tool in (({"shell": "deny"}, "Bash"), ({"shell": "deny"}, "Monitor"), ({"edit": "deny"}, "Write"), ({"subagent": "deny"}, "Agent"), ({"webfetch": "deny"}, "WebFetch")):
            with self.subTest(tool=tool), self.assertRaisesRegex(sync.SyncError, "denies"):
                self.with_tools({"*": "deny", tool: "allow"}, **perm)
        self.assertEqual(self.with_tools({"*": "deny", "Read": "allow"}, shell="deny")["tools"], "Read")

    def test_only_reviewers_may_write_their_verdict_files(self):
        for name, text in sync.build(REPO / "agents").items():
            fm, _ = parse_out(text)
            with self.subTest(agent=name):
                blocked = "Edit" in (fm.get("disallowedTools") or "") or 'path-denylist --deny "**/.forge/ui-qa.md"' in str(fm.get("hooks"))
                self.assertTrue(blocked)

    def test_real_agents_all_translate(self):
        files = sync.build(REPO / "agents")
        self.assertEqual(len(files), 15)
        for name, text in files.items():
            fm, _ = parse_out(text)
            self.assertEqual(fm["name"] + ".md", name)
            self.assertTrue(fm["model"].startswith("claude-"))
        for ro in ("arbiter.md", "brainstorm.md", "context-explorer.md", "sentinel.md"):
            self.assertIn("Edit", parse_out(files[ro])[0]["disallowedTools"], ro)
        self.assertIn("hooks", parse_out(files["cross-review.md"])[0])
        self.assertNotIn("Edit", parse_out(files["worker-low.md"])[0].get("disallowedTools", ""))

    def test_forge_limits_become_three_hooks(self):
        fm, _ = parse_out(sync.build(REPO / "agents")["forge.md"])
        self.assertNotIn("disallowedTools", fm)  # Forge keeps Agent, Edit, Bash; hooks narrow them
        entries = fm["hooks"]["PreToolUse"]
        edits = [e["hooks"][0]["command"] for e in entries if e["matcher"] == "Edit|Write|NotebookEdit"]
        by_matcher = {e["matcher"]: e["hooks"][0]["command"] for e in entries}
        self.assertEqual(set(by_matcher), {"Edit|Write|NotebookEdit", "Bash|PowerShell|Monitor", "Agent|Task"})
        self.assertEqual(len(edits), 2)
        self.assertIn('path-allowlist --allow ".forge/*"', edits[0])
        self.assertIn('path-denylist --deny "**/.forge/ui-qa.md" --deny "**/.forge/arbiter.md" --deny "**/.forge/sentinel.md" --deny "**/.forge/checks.md"', edits[1])
        self.assertIn("--otherwise ask", by_matcher["Bash|PowerShell|Monitor"])
        agents = by_matcher["Agent|Task"]
        for name in ("worker-low", "arbiter", "ui-qa", "sentinel"):
            self.assertIn(f'--allow "{name}"', agents)
        for name in ("forge", "general", "explore"):
            self.assertNotIn(f'--allow "{name}"', agents)

    def test_every_tool_that_carries_a_shell_command_is_hooked_or_denied(self):
        self.assertEqual(sync.SHELL_TOOLS, ["Bash", "PowerShell", "Monitor"])
        hooked = denied = 0
        for name, text in sync.build(REPO / "agents").items():
            fm, _ = parse_out(text)
            with self.subTest(agent=name):
                tools = (fm.get("disallowedTools") or "").split(", ")
                if "Bash" in tools:
                    denied += 1
                    self.assertIn("PowerShell", tools)
                    self.assertIn("Monitor", tools)
                for entry in (fm.get("hooks") or {}).get("PreToolUse", []):
                    if "bash-allowlist" in entry["hooks"][0]["command"]:
                        hooked += 1
                        self.assertEqual(entry["matcher"], "Bash|PowerShell|Monitor")
        self.assertGreater(denied, 3)
        self.assertGreaterEqual(hooked, 3)

    def test_adapter_has_no_not_installed_line_now_that_external_skills_are_linked(self):
        for name, text in sync.build(REPO / "agents").items():
            with self.subTest(agent=name):
                _, body = parse_out(text)
                self.assertNotIn("Not installed here", body)

    def test_adapter_lists_skills_that_are_not_installed_for_claude_code(self):
        fm, body = sync.split_frontmatter(READ_ONLY)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "skills").mkdir()
            (repo / "skills" / "external-skills.json").write_text(json.dumps(
                {"p": {"provider": "pkg", "runtimes": {"opencode": "installed", "claude-code": "not installed"}, "skills": ["systematic-debugging"]}}),
                encoding="utf-8")
            text = sync.translate("x", fm, body, repo)
            self.assertIn("Not installed here (OpenCode only, `skills/external-skills.json`)", text)
            self.assertIn("`systematic-debugging`", text)
            self.assertIn("skill not loaded (OpenCode only)", text)
            self.assertEqual(text.count("Not installed here"), 1)

    def test_adapter_line_is_omitted_when_every_skill_is_installed_or_there_is_no_manifest(self):
        fm, body = sync.split_frontmatter(READ_ONLY)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            self.assertNotIn("Not installed here", sync.translate("x", fm, body, repo))
            (repo / "skills").mkdir()
            manifest = repo / "skills" / "external-skills.json"
            manifest.write_text(json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "installed", "claude-code": "installed"}, "skills": ["a-skill"]}}), encoding="utf-8")
            self.assertNotIn("Not installed here", sync.translate("x", fm, body, repo))
            manifest.write_text(json.dumps({"p": {"provider": "pkg", "runtimes": {"opencode": "installed", "claude-code": "not installed"}, "skills": ["a-skill", "b-skill"]},
                                            "q": {"provider": "pkg", "runtimes": {"claude-code": "installed"}, "skills": ["c-skill"]}}), encoding="utf-8")
            text = sync.translate("x", fm, body, repo)
            self.assertIn("`a-skill`, `b-skill`", text)
            self.assertNotIn("c-skill", text)

    def test_body_is_verbatim(self):
        src = (REPO / "agents" / "arbiter.md").read_text(encoding="utf-8")
        _, body = sync.split_frontmatter(src)
        out = sync.build(REPO / "agents")["arbiter.md"]
        self.assertTrue(out.endswith(body.lstrip("\n")))


class NativeAgentTest(unittest.TestCase):
    def write(self, d, name, text):
        p = Path(d) / f"{name}.md"
        p.write_text(text, encoding="utf-8")
        return p

    def test_copies_frontmatter_and_body_with_marker(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "pook", "---\nname: pook\ndescription: d\nmodel: claude-opus-5-5\nhooks:\n  PreToolUse:\n  - matcher: Bash\n    hooks:\n    - type: command\n      command: python x.py\n---\n\n# Body\n")
            out = sync.build_native(Path(d), set())["pook.md"]
            fm, body = sync.split_frontmatter(out)
            self.assertEqual(fm["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "python x.py")
            self.assertIn(sync.MARKER, out)
            self.assertTrue(body.rstrip().endswith("# Body"))

    def test_rejects_wrong_name_missing_description_and_clash(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "pook", "---\nname: other\ndescription: d\n---\nb\n")
            with self.assertRaises(sync.SyncError):
                sync.build_native(Path(d), set())
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "pook", "---\nname: pook\n---\nb\n")
            with self.assertRaises(sync.SyncError):
                sync.build_native(Path(d), set())
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "arbiter", "---\nname: arbiter\ndescription: d\n---\nb\n")
            with self.assertRaises(sync.SyncError):
                sync.build_native(Path(d), {"arbiter.md"})

    def test_missing_folder_is_empty(self):
        self.assertEqual(sync.build_native(Path(tempfile.gettempdir()) / "no-such-native-dir", set()), {})

    def test_repo_pook_builds(self):
        files = sync.build_native(REPO / "claude-code" / "agents", set(sync.build(REPO / "agents")))
        fm, _ = sync.split_frontmatter(files["pook.md"])
        self.assertEqual(fm["name"], "pook")
        commands = [h["command"] for e in fm["hooks"]["PreToolUse"] for h in e["hooks"]]
        self.assertTrue(any("pook_guard.py" in c for c in commands))


class CliTest(unittest.TestCase):
    def run_cli(self, out, *extra):
        # Always agents-only here: the other parts must never touch the real ~/.claude.
        return subprocess.run(
            [sys.executable, str(REPO / "tools" / "sync_claude_code.py"), "--only", "agents", "--out", str(out), *extra],
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_write_then_check_then_drift(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "agents"
            self.assertEqual(self.run_cli(out).returncode, 0)
            self.assertEqual(len(list(out.glob("*.md"))), 15 + len(list((REPO / "claude-code" / "agents").glob("*.md"))))
            self.assertEqual(self.run_cli(out, "--check").returncode, 0)
            (out / "arbiter.md").write_text((out / "arbiter.md").read_text(encoding="utf-8") + "x", encoding="utf-8")
            r = self.run_cli(out, "--check")
            self.assertEqual(r.returncode, 1)
            self.assertIn("drifted", r.stderr)

    def test_never_overwrites_or_removes_unowned_files(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "arbiter.md").write_text("mine", encoding="utf-8")
            (out / "other.md").write_text("mine too", encoding="utf-8")
            r = self.run_cli(out)
            self.assertEqual(r.returncode, 1)
            self.assertEqual((out / "arbiter.md").read_text(encoding="utf-8"), "mine")
            self.assertEqual((out / "other.md").read_text(encoding="utf-8"), "mine too")

    def test_removes_stale_generated_file(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            self.assertEqual(self.run_cli(out).returncode, 0)
            stale = out / "gone.md"
            stale.write_text(f"x {sync.MARKER}", encoding="utf-8")
            self.assertEqual(self.run_cli(out).returncode, 0)
            self.assertFalse(stale.exists())


class ClaudeDirTest(unittest.TestCase):
    """CLAUDE.md and skill links, always against a temp --claude-dir."""

    def run_cli(self, claude, skills, opencode, *extra):
        return subprocess.run(
            [sys.executable, str(REPO / "tools" / "sync_claude_code.py"), "--claude-dir", str(claude),
             "--skills-source", str(skills), "--rules-file", str(opencode / "AGENTS.md"), "--only", "claude-md",
             "--only", "skills", *extra],
            capture_output=True, text=True, encoding="utf-8",
        )

    def make(self, root):
        skills = root / "skills"
        for name in ("alpha", "beta"):
            (skills / name).mkdir(parents=True)
            (skills / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
        (skills / "no-skill-md").mkdir()
        (skills / "synced").mkdir()
        (skills / "synced" / "SKILL.md").write_text("x", encoding="utf-8")
        opencode = root / "opencode"
        opencode.mkdir()
        (opencode / "AGENTS.md").write_text("rules", encoding="utf-8")
        return root / "claude", skills, opencode

    def test_creates_claude_md_and_skill_links(self):
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            r = self.run_cli(claude, skills, oc)
            self.assertEqual(r.returncode, 0, r.stderr)
            md = (claude / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn(sync.CLAUDE_MD_MARK, md)
            self.assertIn("@" + (oc / "AGENTS.md").as_posix(), md)
            self.assertEqual(sorted(p.name for p in (claude / "skills").iterdir()), ["alpha", "beta"])
            self.assertTrue((claude / "skills" / "alpha" / "SKILL.md").is_file())
            self.assertEqual(self.run_cli(claude, skills, oc, "--check").returncode, 0)

    def external(self, root: Path, skills: Path, names, status="installed", listed=None) -> Path:
        ext = root / "pkg" / "skills"
        for name in names:
            (ext / name).mkdir(parents=True)
            (ext / name / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")
        (skills / "external-skills.json").write_text(json.dumps({"pkg": {
            "provider": "pkg", "runtimes": {"opencode": "installed", "claude-code": status},
            "claude_code_skills_dir": str(ext), "skills": list(names if listed is None else listed)}}), encoding="utf-8")
        return ext

    def test_links_external_skills_marked_installed_and_drops_them_when_unlisted(self):
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            self.external(Path(d), skills, ["gamma", "delta"])
            r = self.run_cli(claude, skills, oc)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(sorted(p.name for p in (claude / "skills").iterdir()), ["alpha", "beta", "delta", "gamma"])
            self.assertTrue((claude / "skills" / "gamma" / "SKILL.md").is_file())
            self.assertEqual(self.run_cli(claude, skills, oc, "--check").returncode, 0)
            self.external(Path(d) / "second", skills, [], listed=[])
            (skills / "external-skills.json").write_text(json.dumps({"pkg": {
                "provider": "pkg", "runtimes": {"claude-code": "installed"},
                "claude_code_skills_dir": str(Path(d) / "pkg" / "skills"), "skills": ["gamma"]}}), encoding="utf-8")
            self.assertEqual(self.run_cli(claude, skills, oc, "--check").returncode, 1)
            self.assertEqual(self.run_cli(claude, skills, oc).returncode, 0)
            self.assertEqual(sorted(p.name for p in (claude / "skills").iterdir()), ["alpha", "beta", "gamma"])
            self.assertTrue((Path(d) / "pkg" / "skills" / "delta" / "SKILL.md").is_file())

    def test_external_skills_not_installed_for_claude_code_are_not_linked(self):
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            self.external(Path(d), skills, ["gamma"], status="not installed")
            self.assertEqual(self.run_cli(claude, skills, oc).returncode, 0)
            self.assertEqual(sorted(p.name for p in (claude / "skills").iterdir()), ["alpha", "beta"])

    def test_external_skill_problems_are_reported_and_nothing_is_linked_for_them(self):
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            self.external(Path(d), skills, ["gamma", "alpha"], listed=["gamma", "absent", "../escape", "alpha"])
            r = self.run_cli(claude, skills, oc)
            self.assertEqual(r.returncode, 1)
            self.assertIn("missing source", r.stderr)
            self.assertIn("invalid skill name", r.stderr)
            self.assertIn("collides", r.stderr)
            self.assertEqual(sorted(p.name for p in (claude / "skills").iterdir()), ["alpha", "beta", "gamma"])
            self.assertEqual(sync._link_target(claude / "skills" / "alpha"), Path(os.path.realpath(skills / "alpha")))
            (skills / "external-skills.json").write_text(json.dumps({"pkg": {
                "provider": "pkg", "runtimes": {"claude-code": "installed"}, "skills": ["gamma"]}}), encoding="utf-8")
            r = self.run_cli(claude, skills, oc, "--check")
            self.assertEqual(r.returncode, 1)
            self.assertIn("no claude_code_skills_dir", r.stderr)

    def test_never_touches_foreign_files(self):
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            (claude / "skills" / "alpha").mkdir(parents=True)
            (claude / "skills" / "alpha" / "mine.txt").write_text("keep", encoding="utf-8")
            (claude / "skills" / "synced").mkdir()
            (claude / "CLAUDE.md").write_text("my own rules", encoding="utf-8")
            r = self.run_cli(claude, skills, oc)
            self.assertEqual(r.returncode, 1)
            self.assertEqual((claude / "CLAUDE.md").read_text(encoding="utf-8"), "my own rules")
            self.assertTrue((claude / "skills" / "alpha" / "mine.txt").exists())
            self.assertTrue((claude / "skills" / "synced").is_dir())
            self.assertTrue((claude / "skills" / "beta" / "SKILL.md").is_file())

    def test_removes_stale_link_only_when_ours(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            claude, skills, oc = self.make(Path(d))
            self.assertEqual(self.run_cli(claude, skills, oc).returncode, 0)
            shutil.rmtree(skills / "beta")
            other = Path(d) / "elsewhere"
            other.mkdir()
            (other / "SKILL.md").write_text("x", encoding="utf-8")
            sync._make_link(claude / "skills" / "foreign", other)
            r = self.run_cli(claude, skills, oc)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((claude / "skills" / "beta").exists())
            self.assertTrue((claude / "skills" / "foreign").exists())
            self.assertTrue((claude / "skills" / "alpha").exists())

class McpTest(unittest.TestCase):
    CFG = {"mcp": {
        "codegraph": {"type": "local", "command": ["C:\\n\\codegraph.cmd", "serve", "--mcp"], "enabled": True},
        "miro": {"type": "remote", "url": "https://mcp.miro.com/"},
        "off": {"type": "local", "command": ["x"], "enabled": False},
        "servers": {
            "figwright": {"type": "local", "command": ["node", "a.js"], "disabled": False},
            "hindsight": {"type": "remote", "url": "http://127.0.0.1:9177/mcp/pookchill/", "disabled": False},
            "muted": {"type": "remote", "url": "http://x", "disabled": True},
        },
    }}

    def test_parse_flattens_groups_and_skips_disabled(self):
        servers = sync.parse_mcp(self.CFG)
        self.assertEqual(sorted(servers), ["codegraph", "figwright", "hindsight", "miro"])
        self.assertEqual(servers["codegraph"], {"command": "cmd", "args": ["/c", "C:\\n\\codegraph.cmd", "serve", "--mcp"]})
        self.assertEqual(servers["figwright"], {"command": "node", "args": ["a.js"]})
        self.assertEqual(servers["miro"], {"url": "https://mcp.miro.com/"})

    def test_add_args(self):
        self.assertEqual(sync.mcp_add_args("miro", {"url": "https://m/"}),
                         ["mcp", "add", "--scope", "user", "--transport", "http", "miro", "https://m/"])
        self.assertEqual(sync.mcp_add_args("fig", {"command": "node", "args": ["a.js"]}),
                         ["mcp", "add", "--scope", "user", "fig", "--", "node", "a.js"])

    def test_adds_only_missing_servers(self):
        with tempfile.TemporaryDirectory() as d:
            cj = Path(d) / ".claude.json"
            cj.write_text(json.dumps({"mcpServers": {"miro": {"type": "http"}, "mine": {}}}), encoding="utf-8")
            calls = []

            class R:
                returncode = 0
                stdout = stderr = ""

            problems = sync.sync_mcp(sync.parse_mcp(self.CFG), cj, False, run=lambda a: calls.append(a) or R())
            self.assertEqual(problems, [])
            added = sorted(a[6] if a[4] == "--transport" else a[4] for a in calls)
            self.assertEqual(added, ["codegraph", "figwright", "hindsight"])
            self.assertTrue(all("remove" not in a for a in calls))

    def test_check_reports_missing_without_running(self):
        with tempfile.TemporaryDirectory() as d:
            cj = Path(d) / ".claude.json"
            cj.write_text("{}", encoding="utf-8")
            problems = sync.sync_mcp(sync.parse_mcp(self.CFG), cj, True, run=lambda a: self.fail("must not run"))
            self.assertEqual(len(problems), 4)



class GuardModesTest(unittest.TestCase):
    def test_path_allowlist(self):
        pats = [".forge/*", "**/.forge/*"]
        cwd = str(Path(tempfile.gettempdir()) / "ticket")
        ok = lambda p: guard.path_allowed(p, cwd, pats)[0]  # noqa: E731
        self.assertTrue(ok(".forge/task.md"))
        self.assertTrue(ok(str(Path(cwd) / ".forge" / "ui-qa.md")))
        self.assertTrue(ok("sub/.forge/x.md"))
        # a ticket worktree outside the session directory: only its .forge notes
        elsewhere = Path(tempfile.gettempdir()) / "elsewhere"
        self.assertTrue(ok("../other/.forge/x"))
        self.assertTrue(ok(str(elsewhere / ".forge" / "x")))
        for bad in ("src/app.ts", ".forge/../src/app.ts", "", ".forgery/x", "../other/src/x",
                    str(elsewhere / ".forge" / ".." / "src" / "x"), str(elsewhere / "src" / "x")):
            self.assertFalse(ok(bad), bad)
        self.assertFalse(guard.path_allowed("../other/.forge/x", cwd, [".forge/*"])[0])  # only **/ reaches outside

    def test_path_allowlist_refuses_a_link_named_forge_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "src").mkdir()
            Path(tmp, "session").mkdir()
            Path(tmp, "wt").mkdir()
            sync._make_link(Path(tmp, "wt", ".forge"), Path(tmp, "src"))
            ok, _ = guard.path_allowed(str(Path(tmp, "wt", ".forge", "a.ts")), str(Path(tmp, "session")), ["**/.forge/*"])
            self.assertFalse(ok)

    def test_path_denylist(self):
        pats = ["**/.forge/ui-qa.md", ".forge/arbiter.md"]
        cwd = str(Path(tempfile.gettempdir()) / "ticket")
        code = lambda p: guard.evaluate("path-denylist", {"cwd": cwd, "tool_input": {"file_path": p}}, [], deny=pats)[0]  # noqa: E731
        for bad in (".forge/ui-qa.md", ".forge/arbiter.md", "x/.forge/arbiter.md", ".forge/../.forge/ui-qa.md", ".FORGE/UI-QA.MD",
                    str(Path(tempfile.gettempdir()) / "other" / ".forge" / "arbiter.md"), ".forge\\ui-qa.md", ".forge/ui-qa.md.",
                    ".forge/ui-qa.md::$DATA", ""):
            self.assertEqual(code(bad), 2, bad)
        for ok in (".forge/task.md", "src/app.ts", ".forge/arbiter-brief.md", "docs/arbiter.md", "my.forge/arbiter.md"):
            self.assertEqual(code(ok), 0, ok)

    def test_path_denylist_sees_through_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".forge").mkdir()
            sync._make_link(Path(tmp, "alias"), Path(tmp, ".forge"))
            ev = {"cwd": tmp, "tool_input": {"file_path": "alias/arbiter.md"}}
            self.assertEqual(guard.evaluate("path-denylist", ev, [], deny=["**/.forge/arbiter.md"])[0], 2)

    def test_path_denylist_command_line(self):
        script = REPO / "tools" / "claude_agent_guard.py"
        run = lambda path: subprocess.run([sys.executable, str(script), "path-denylist", "--deny", "**/.forge/arbiter.md"], text=True,  # noqa: E731
                                          capture_output=True, input=json.dumps({"cwd": ".", "tool_input": {"file_path": path}})).returncode
        self.assertEqual((run(".forge/arbiter.md"), run(".forge/task.md")), (2, 0))

    def test_agent_allowlist(self):
        allow = ["worker-low", "arbiter"]
        self.assertTrue(guard.agent_allowed("arbiter", allow)[0])
        for bad in ("general", "Explore", "forge", "", None):
            self.assertFalse(guard.agent_allowed(bad, allow)[0], bad)

    def test_evaluate_ask_mode(self):
        allow = ["git status*", "git diff*"]
        code, out, _ = guard.evaluate("bash-allowlist", {"tool_input": {"command": "git status"}}, allow, "ask")
        self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["permissionDecision"]), (0, "allow"))
        code, out, _ = guard.evaluate("bash-allowlist", {"tool_input": {"command": "npm test"}}, allow, "ask")
        self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["permissionDecision"]), (0, "ask"))
        code, out, _ = guard.evaluate("bash-allowlist", {"tool_input": {"command": "git status; rm x"}}, allow, "ask")
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "ask")
        code, _, err = guard.evaluate("bash-allowlist", {"tool_input": {"command": "npm test"}}, allow, "deny")
        self.assertEqual(code, 2)
        self.assertIn("Blocked", err)

    def test_evaluate_edit_and_agent_events(self):
        cwd = str(Path(tempfile.gettempdir()) / "t")
        ev = lambda path: {"cwd": cwd, "tool_input": {"file_path": path}}  # noqa: E731
        self.assertEqual(guard.evaluate("path-allowlist", ev(".forge/a"), [".forge/*"])[0], 0)
        self.assertEqual(guard.evaluate("path-allowlist", ev("src/a"), [".forge/*"])[0], 2)
        self.assertEqual(guard.evaluate("agent-allowlist", {"tool_input": {"subagent_type": "arbiter"}}, ["arbiter"])[0], 0)
        self.assertEqual(guard.evaluate("agent-allowlist", {"tool_input": {}}, ["arbiter"])[0], 2)

    def test_owner_hook_skips_other_agents_subagent_calls(self):
        cwd = str(Path(tempfile.gettempdir()) / "t")
        edit = {"cwd": cwd, "tool_input": {"file_path": "src/a.ts"}}
        shell = {"tool_input": {"command": "git commit -m x"}}
        sub = {"agent_id": "a1", "agent_type": "worker-high"}
        # forge's hooks also fire for the worker it spawned: they must not apply to it
        self.assertEqual(guard.evaluate("path-allowlist", {**edit, **sub}, [".forge/*"], owner="forge")[0], 0)
        self.assertEqual(guard.evaluate("bash-allowlist", {**shell, **sub}, ["git status*"], owner="forge")[0], 0)
        # the subagent's own hook, forge itself, and events without agent fields stay guarded
        self.assertEqual(guard.evaluate("path-allowlist", {**edit, **sub}, [".forge/*"], owner="worker-high")[0], 2)
        self.assertEqual(guard.evaluate("path-allowlist", {**edit, "agent_type": "forge"}, [".forge/*"], owner="forge")[0], 2)
        self.assertEqual(guard.evaluate("path-allowlist", {**edit, "agent_id": "a1"}, [".forge/*"], owner="forge")[0], 2)
        self.assertEqual(guard.evaluate("path-allowlist", {**edit, **sub}, [".forge/*"])[0], 2)

    def test_every_generated_hook_names_its_owner(self):
        for name, text in sync.build(REPO / "agents").items():
            for entry in (parse_out(text)[0].get("hooks") or {}).get("PreToolUse", []):
                self.assertTrue(entry["hooks"][0]["command"].endswith(f'--owner "{name[:-3]}"'), name)


class GuardTest(unittest.TestCase):
    ALLOW = ["git show*", "git diff*", "git log*"]

    def test_powershell_expressions_are_refused(self):
        ev = lambda tool, cmd: guard.evaluate("bash-allowlist", {"tool_name": tool, "tool_input": {"command": cmd}}, self.ALLOW)[0]  # noqa: E731
        for cmd in ("git show (Set-Content z 1)", "git show @(x)", "git show $x", 'git show "$(x)"', "git show {x}", "git log -1 \"it's\" (Remove-Item x) \"it's\"",
                    "git diff \"'\" (New-Item p -Force) \"'\"", "git show 'open", "git show # '\ngit show (x) # '", "git diff main ,--output=x", "git show \u2018a\u2019 x", 'git show "a`" (x) "'):
            self.assertEqual(ev("PowerShell", cmd), 2, cmd)
        for cmd in ("git show abc", "git log --format='%h (%an)'", "git diff a..b -- 'src/(app)/x.tsx'", 'git show "a (b)"', "git log --grep=\"it's fine\""):
            self.assertEqual(ev("PowerShell", cmd), 0, cmd)
        self.assertEqual(ev("Bash", "git show HEAD@{1}"), 0)

    def test_git_options_that_write_or_run_are_refused(self):
        for cmd in ("git diff --output=.forge/arbiter.md", "git diff --output x", "git log --outp=x", "git diff --ext-diff", "git show --ext x", 'git diff "--output=x"',
                    "git diff '--output=x'", 'git diff --"output"=x', 'git diff --o"utput=x"', "git diff \\--output=x", "git diff {--output=x,HEAD}",
                    "git diff $'--output=x'", 'git diff --"ext-diff"'):
            self.assertFalse(guard.command_allowed(cmd, self.ALLOW)[0], cmd)
        self.assertTrue(guard.command_allowed("git log --oneline --one-option", self.ALLOW)[0])

    def test_allows_listed_commands(self):
        for cmd in ("git show abc", "git diff a..b -- file", "git log --oneline"):
            self.assertTrue(guard.command_allowed(cmd, self.ALLOW)[0], cmd)

    def test_blocks_unlisted_and_chained(self):
        for cmd in (
            "git push", "rm -rf x", "git show a; rm x", "git show a && git push",
            "git show a | sh", "git show $(whoami)", "git show `id`", "git show a > f",
            "git show a\ngit push", "", "git show a & calc",
        ):
            self.assertFalse(guard.command_allowed(cmd, self.ALLOW)[0], cmd)

    def bash(self, command, allow, deny=(), otherwise="deny", tool="Bash"):
        return guard.evaluate("bash-allowlist", {"tool_name": tool, "tool_input": {"command": command}}, allow, otherwise, list(deny))

    STRICT_ALLOW = ["cd *", "tool *", "tool * --mode *", "run a b", "tool * --design-system -f markdown"]
    STRICT_DENY = ["*--mode bad*", "*tool* *-o*"]

    def strict(self, command, otherwise="deny", tool="Bash", allow=None, deny=None):
        return self.bash(command, self.STRICT_ALLOW if allow is None else allow, self.STRICT_DENY if deny is None else deny, otherwise, tool)

    def test_strict_hook_allows_a_command_that_matches_a_template_token_for_token(self):
        for cmd in ("tool x", 'tool "a b"', "tool x --mode fast", "cd x && tool y", "run a b", 'cd "E:/my project" && tool x --mode fast',
                    "tool x --design-system -f markdown", "tool  x", "tool x &&  cd y"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd)[0], 0)
                code, out, _ = self.strict(cmd, "ask")
                self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["permissionDecision"]), (0, "allow"))

    def test_strict_hook_deny_pattern_wins_over_a_matching_template(self):
        self.assertEqual(self.strict("tool x --mode fast")[0], 0)
        for cmd in ("tool x --mode bad", 'tool x --mode ba""d', 'tool x --mo""de bad', 'tool x "--mode" bad', 'tool x --mode "bad"', "cd y && tool x --mode bad",
                    "tool x --mode  bad", "tool pop-over"):
            with self.subTest(cmd=cmd):
                code, _, err = self.strict(cmd)
                self.assertEqual(code, 2)
                self.assertIn("not permitted for this role", err)
                self.assertNotIn("written only by its reviewer", err)
                self.assertEqual(self.strict(cmd, "ask")[0], 2)

    def test_strict_hook_matches_deny_patterns_per_piece_never_on_the_whole_command(self):
        allow = ["tool *", "cd *"]
        self.assertEqual(self.strict("tool x && cd y", allow=allow, deny=["*tool x && cd*"])[0], 0)
        self.assertEqual(self.strict("tool x && cd y", allow=allow, deny=["*tool x*"])[0], 2)

    def test_strict_hook_has_no_free_flag_and_a_star_is_one_token_not_starting_with_a_dash(self):
        for cmd in ("tool", "tool -x", "tool --x", "tool x extra", "tool x --mode", "tool x --mode -y", "tool x --mode fast extra", 'tool ""', "tool x --other y",
                    "tool x --Mode fast", "run a c", "RUN a b", "run a", "run a b c", "tool x --design-system", "tool x --design-system -f json",
                    "tool x --design-system -f markdown --persist", "cd", "cd -x", "cd --", "tool=1 tool x", "x tool y"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd)[0], 2)
                self.assertEqual(self.strict(cmd, "ask")[0], 2)

    def test_strict_hook_accepts_only_the_positive_character_set(self):
        for ch in "$`'\\~*?[]{}()!%^<>|;#+@\t\r\n\x0b\x0c\u00a0\u2028\uff06\u2013\u0441\u00e9\x00":
            cmd = f"tool a{ch}b"
            with self.subTest(char=ch):
                code, _, err = self.strict(cmd)
                self.assertEqual(code, 2)
                self.assertIn("not permitted for this role", err)
                self.assertEqual(self.strict(cmd, "ask")[0], 2)
        for ch in "_./:=,-":
            self.assertEqual(self.strict(f"tool a{ch}b")[0], 0, ch)
        self.assertEqual(self.strict("")[0], 2)
        self.assertEqual(self.strict("   ")[0], 2)

    def test_strict_hook_splits_only_on_and_and_with_a_space_each_side(self):
        for cmd in ("cd x;cd y", "cd x|cd y", "cd x & cd y", "cd x&&cd y", "cd x &&cd y", "cd x&& cd y", "cd x &&", "cd x && ", "&& cd x", "cd x && && cd y",
                    "cd x &&& cd y", "cd x || cd y", "cd x\ncd y", "cd x\r\ncd y", 'tool "x && cd " --mode fast', 'tool "x & cd " --mode fast', "tool x &"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd)[0], 2)

    def test_strict_hook_refuses_an_unbalanced_quote_and_reads_quotes_like_the_shell(self):
        for cmd in ('tool "a', 'tool a"', 'tool "a" "b', 'tool "a && cd b"', 'cd x && tool "a'):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd)[0], 2)
        self.assertEqual(self.strict('tool "a""b"')[0], 0)
        self.assertEqual(self.strict('tool a"b c"d')[0], 0)

    def test_strict_hook_refuses_quoted_text_passed_to_a_batch_file(self):
        allow = ["E:/x/run.cmd go *", "E:/x/run.bat go *", "E:/X/RUN.CMD go *", "cd *"]
        self.assertEqual(self.strict("E:/x/run.cmd go a", allow=allow)[0], 0)
        for cmd in ('E:/x/run.cmd go "a"', 'E:/x/run.bat go "a b"', 'E:/X/RUN.CMD go "a"', 'cd "q" && E:/x/run.cmd go "a"'):
            with self.subTest(cmd=cmd):
                code, _, err = self.strict(cmd, allow=allow)
                self.assertEqual(code, 2)
                self.assertIn("batch file", err)
        self.assertEqual(self.strict('cd "q" && E:/x/run.cmd go a', allow=allow)[0], 0)

    def test_strict_hook_refuses_any_token_that_starts_with_two_slashes(self):
        loose = ["cd *", "tool * *", "tool * --repo *"]
        self.assertEqual(self.strict("tool E:/ok E:/ok/x", allow=loose)[0], 0)
        self.assertEqual(self.strict("tool a//b --repo E:/ok//x", allow=loose)[0], 0)
        for cmd in ("cd //evil/share", 'cd "//evil/share"', "cd //evil/share && tool x", "cd //evil/share && cd E:/ok", "cd E:/ok && cd //evil/share",
                    "tool x --repo //host/share/x", 'tool x --repo "//host/share/x"', "tool E:/ok //evil/x", "tool //evil/x E:/ok", "cd ///x", "cd //", "tool x //"):
            for otherwise in ("deny", "ask"):
                with self.subTest(cmd=cmd, otherwise=otherwise):
                    code, _, err = self.strict(cmd, otherwise, allow=loose)
                    self.assertEqual(code, 2)
                    self.assertIn("network path", err)
        for cmd in ("cd \\\\evil\\share", 'cd "\\\\evil\\share"', "cd \\/h/s", "cd /\\h\\s", 'cd "\\/h/s"', "tool \\/h/s E:/ok", "tool /\\h\\s E:/ok"):
            for otherwise in ("deny", "ask"):
                self.assertEqual(self.strict(cmd, otherwise, allow=loose)[0], 2, cmd)

    def test_the_shared_rule_refuses_every_network_nt_and_padded_spelling_and_no_local_path(self):
        for bad in NETWORK_SPELLINGS:
            self.assertTrue(guard.is_network_path(bad), repr(bad))
        for fine in ("", "/", "\\", "/a//b", "E://a", "E:\\\\a", "a/\\b", "./\\a", "x", *LOCAL_PATHS):
            self.assertFalse(guard.is_network_path(fine), repr(fine))

    def test_strict_hook_refuses_a_file_url_token_or_token_part(self):
        loose = ["tool *", "tool * *", "tool * --target *"]
        for cmd in ("tool file://h/s/x", "tool file:x", "tool FILE:///x", "tool File:C:/x", "tool a,file:x", "tool a=file://h/s", 'tool "file:x"', "tool x --target file:x",
                    "tool x --target a,File://h/s"):
            for otherwise in ("deny", "ask"):
                with self.subTest(cmd=cmd, otherwise=otherwise):
                    code, _, err = self.strict(cmd, otherwise, allow=loose)
                    self.assertEqual(code, 2)
                    self.assertIn("file: URL", err)
        for cmd in ("tool profile:x", "tool a,profile:x", "tool x --target src/file.ts", "tool x --target src/file:x", "tool file", "tool a-file:x"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd, allow=loose)[0], 0, cmd)

    def test_strict_hook_refuses_nt_and_padded_spellings_and_the_parts_of_a_token(self):
        loose = ["tool *", "tool * *", "tool * --repo *", "tool * --target *"]
        for cmd in ('tool " //h/s/x"', 'tool "//h/s/x "', 'tool "x "', 'tool " x"', "tool a,//h/s", "tool a=//h/s", 'tool "a, //h/s"', "tool x --repo=//h/s",
                    "tool x --target a,//h/s", "tool x --target a=b,//h/s", "tool /??/UNC/h/s/x", "tool /??/C:/x", "tool //?/C:/x", "tool //./C:/x", "tool x --repo /??/UNC/h/s",
                    "tool \\??\\UNC\\h\\s\\x", "tool x --target \\\\?\\C:\\x"):
            for otherwise in ("deny", "ask"):
                with self.subTest(cmd=cmd, otherwise=otherwise):
                    self.assertEqual(self.strict(cmd, otherwise, allow=loose)[0], 2)
        for cmd in ('tool " //h/s/x"', 'tool "x "', "tool a,//h/s", "tool a=//h/s", 'tool "a, //h/s"', "tool x --target a,//h/s"):
            code, _, err = self.strict(cmd, allow=loose)
            self.assertEqual(code, 2, cmd)
            self.assertIn("network path", err)
        for cmd in ('tool "fintech dashboard, analytics"', "tool a,b", "tool x --target src/app.tsx", "tool x --repo E:/p", "tool x --target a=b", "tool a//b,c", "tool E:/p/x"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.strict(cmd, allow=loose)[0], 0, cmd)

    PLAIN_CD = ["cd *", "git show*", "git diff*"]
    CD_DODGES = ["cd -- //h/s", "cd -P //h/s", "cd \\//h/s", "cd /'/h/s'", "cd \\/\\h\\s", "cd $'//h/s'", "cd \\/h/s", "cd FileSystem::\\\\h\\s",
                 "cd FileSystem::/h/s", "cd //h/s", "cd \\\\h\\s", "cd /\\h\\s", 'cd "//h/s"', 'cd "\\/h/s"', "cd '//h/s'", "cd ///h", "cd  //h/s", "cd\t//h/s",
                 "cd -L x", "cd -e x", "cd -@ x", "cd --", "cd -", "cd x y", "cd", "cd ~", "cd $HOME", "cd x*", "cd [a]", "cd ?", 'cd " //h/s"', 'cd "x "', 'cd ""',
                 "cd C::/x", "cd Microsoft.PowerShell.Core\\FileSystem::\\\\h\\s", "cd 'x'", "cd x'", "cd \"x", "cd () ( calc.exe )", "cd {a,b}", "cd x\\y"]

    def test_a_hook_that_allows_cd_takes_one_plain_path_and_refuses_every_dodge(self):
        for tool in ("Bash", "PowerShell"):
            for cmd in self.CD_DODGES:
                for tail in ("", " && git show a"):
                    for otherwise in ("deny", "ask"):
                        with self.subTest(tool=tool, cmd=cmd + tail, otherwise=otherwise):
                            code, out, err = self.bash(cmd + tail, self.PLAIN_CD, otherwise=otherwise, tool=tool)
                            self.assertEqual((code, out), (2, ""))
                            self.assertIn("Blocked by agent policy", err)
        for cmd in ("git show a && cd //h/s", "git show a && cd \\/h/s"):
            self.assertEqual(self.bash(cmd, self.PLAIN_CD, otherwise="ask")[0], 2, cmd)
        for cmd in ('cd "C:/x" && git show a', "cd C:/x//y && git show a", "cd x", 'cd "E:/my repo" && git diff a b', "cd ./a-b_c.d/e:f", "cd /tmp/x", "cd x && cd y"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.bash(cmd, self.PLAIN_CD)[0], 0, cmd)

    def test_a_hook_that_does_not_allow_cd_keeps_asking_about_any_cd(self):
        for cmd in ("cd E:\\proj", "cd //h/s", "cd -P x"):
            code, out, _ = self.bash(cmd, ["git status*"], otherwise="ask")
            self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["permissionDecision"]), (0, "ask"), cmd)

    def test_path_allowlist_refuses_a_network_path_before_resolving_it(self):
        cwd = str(Path(tempfile.gettempdir()) / "ticket")
        pats = [".forge/*", "**/.forge/*"]
        bad_paths = ("//evil/share/.forge/x", "//evil/share/anything/.forge/x", "\\\\evil\\share\\.forge\\x", "///x/.forge/a", "\\/h/s/.forge/x", "/\\h\\s\\.forge\\x",
                     "\\??\\UNC\\h\\s\\.forge\\x", "/??/UNC/h/s/.forge/x", "\\??/UNC/h/s/.forge/x", "\\??\\C:\\x\\.forge\\a", "/??/C:/x/.forge/a", " .forge/a", ".forge/a ",
                     " //h/s/.forge/x", "\\\\?\\C:\\x\\.forge\\a", "\\\\.\\C:\\x\\.forge\\a", *NETWORK_SPELLINGS)
        for bad in bad_paths:
            with self.subTest(path=bad):
                with mock.patch.object(guard.os.path, "normpath", side_effect=AssertionError("resolved")), \
                        mock.patch.object(guard.os.path, "realpath", side_effect=AssertionError("resolved")):
                    ok, reason = guard.path_allowed(bad, cwd, pats)
                self.assertFalse(ok)
                self.assertIn("network path", reason)
                code, _, err = guard.evaluate("path-allowlist", {"cwd": cwd, "tool_input": {"file_path": bad}}, pats)
                self.assertEqual(code, 2)
                self.assertIn("network path", err)
        self.assertTrue(guard.path_allowed(".forge/a", cwd, pats)[0])
        self.assertTrue(guard.path_allowed(str(Path(cwd, "x") / ".forge" / "a"), cwd, pats)[0])

    def test_path_no_network_refuses_a_network_path_in_every_field_a_read_tool_takes(self):
        def run(tool, tool_input, owner=""):
            return guard.evaluate("path-no-network", {"tool_name": tool, "tool_input": tool_input}, [], owner=owner)
        for path in NETWORK_SPELLINGS:
            for tool, key in (("Read", "file_path"), ("Read", "path"), ("Grep", "path"), ("Grep", "glob"), ("Glob", "path"), ("Glob", "pattern"), ("Read", "notebook_path")):
                with self.subTest(tool=tool, key=key, path=path):
                    code, _, err = run(tool, {"pattern": "x", key: path})
                    self.assertEqual(code, 2)
                    self.assertIn("network path", err)
        for local in LOCAL_PATHS:
            for tool, key in (("Read", "file_path"), ("Grep", "path"), ("Glob", "path"), ("Glob", "pattern"), ("Grep", "glob")):
                with self.subTest(tool=tool, key=key, local=local):
                    self.assertEqual(run(tool, {key: local})[0], 0)
        for tool, tool_input in (("Read", {"file_path": "E:/p/a.ts"}), ("Read", {"file_path": "src//a.ts"}), ("Grep", {"pattern": "//host/x", "path": "src"}),
                                 ("Grep", {"pattern": "\\\\h"}), ("Glob", {"pattern": "**/*.md"}), ("Glob", {"pattern": "src/**", "path": "E:/p"}), ("Grep", {}), ("Read", {})):
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(run(tool, tool_input)[0], 0)
        for tool_input in ({"file_path": 5}, {"path": ["//h/s"]}, {"glob": {}}):
            self.assertEqual(run("Read", tool_input)[0], 2, tool_input)
        self.assertEqual(guard.evaluate("path-no-network", {"agent_id": "a", "agent_type": "forge", "tool_name": "Read", "tool_input": {"file_path": "//h/s"}}, [], owner="ux-ui")[0], 0)

    def test_path_no_network_exits_2_on_a_payload_it_cannot_read_and_takes_no_patterns(self):
        script = REPO / "tools" / "claude_agent_guard.py"
        for payload in ("null", "[]", '"x"', "", "{", '{"tool_input": "x"}', '{"tool_input": 5}', '{"tool_input": {"file_path": 5}}'):
            with self.subTest(payload=payload):
                r = subprocess.run([sys.executable, str(script), "path-no-network", "--owner", "x"], input=payload, capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stderr)
        ok = subprocess.run([sys.executable, str(script), "path-no-network", "--owner", "x"], text=True, capture_output=True,
                            input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": "E:/p/a"}}))
        bad = subprocess.run([sys.executable, str(script), "path-no-network", "--owner", "x"], text=True, capture_output=True,
                             input=json.dumps({"tool_name": "Glob", "tool_input": {"pattern": "\\/h/s/*"}}))
        self.assertEqual((ok.returncode, bad.returncode), (0, 2))

    def test_strict_hook_accepts_only_the_bash_tool(self):
        self.assertEqual(self.strict("tool x", tool="Bash")[0], 0)
        for tool in ("PowerShell", "Monitor", "bash", "BASH", "", "Task", "Edit", None, 5):
            with self.subTest(tool=tool):
                code, _, err = self.strict("tool x", tool=tool)
                self.assertEqual(code, 2)
                self.assertIn("only through Bash", err)
                self.assertEqual(self.strict("tool x", "ask", tool)[0], 2)
        code, _, _ = guard.evaluate("bash-allowlist", {"tool_input": {"command": "tool x"}}, self.STRICT_ALLOW, "deny", self.STRICT_DENY)
        self.assertEqual(code, 2)
        code, _, _ = guard.evaluate("bash-allowlist", {"tool_name": "Monitor", "tool_input": {}}, self.STRICT_ALLOW, "deny", self.STRICT_DENY)
        self.assertEqual(code, 2)
        self.assertEqual(self.bash("tool x", ["tool *"], [], "deny", "Monitor")[0], 0)

    def test_function_definitions_are_refused_with_and_without_deny_patterns(self):
        allow = ["cd *", "git *"]
        for cmd in ("cd () ( calc.exe ) && cd x", "cd() ( calc.exe ); cd x", "cd ( ) ( calc.exe )\ncd x", "function cd { calc.exe; } ; cd x", "function cd ( calc.exe )",
                    "git () ( calc.exe ) && git x"):
            for deny in ([], ["*never*"]):
                for otherwise in ("deny", "ask"):
                    with self.subTest(cmd=cmd, deny=deny, otherwise=otherwise):
                        self.assertEqual(self.bash(cmd, allow, deny, otherwise)[0], 2)
        self.assertEqual(self.bash("cd x && git log", allow)[0], 0)
        self.assertEqual(self.bash("git log --format=(x)", allow)[0], 0)

    def test_function_refusal_skips_a_piece_cut_inside_quotes(self):
        allow = ["python *", "cd *"]
        for cmd in ('python -c "import x; f()"', "python -c 'import x; f()'"):
            code, out, _ = self.bash(cmd, allow, [], "ask")
            self.assertEqual((code, json.loads(out)["hookSpecificOutput"]["permissionDecision"]), (0, "ask"), cmd)
            code, _, err = self.bash(cmd, allow, [], "deny")
            self.assertEqual(code, 2)
            self.assertNotIn("defines a shell function", err)
        self.assertEqual(self.bash("cd () ( calc.exe ) && cd x", allow, [], "ask")[0], 2)
        self.assertEqual(self.bash("cd () ( calc.exe ) && cd x", allow, [], "deny")[0], 2)

    def test_every_mode_exits_2_on_a_payload_it_cannot_read(self):
        script = REPO / "tools" / "claude_agent_guard.py"
        modes = (("bash-allowlist", "--allow", "tool *"), ("bash-allowlist", "--deny", "*x*"), ("path-allowlist", "--allow", ".forge/*"),
                 ("path-denylist", "--deny", ".forge/a"), ("agent-allowlist", "--allow", "arbiter"))
        payloads = ("null", "[]", '"x"', "5", "true", '{"tool_input": "x"}', '{"tool_input": []}', '{"tool_input": 5}', '{"tool_input": {"command": ["a"]}}',
                    '{"tool_input": {"file_path": 5}}', '{"tool_input": {"subagent_type": []}}', '{"agent_id": 5, "agent_type": [], "tool_input": 5}', "", "{", "\xff", '{"tool_input": {"command": "\\ud800 x"}}')
        for mode in modes:
            for payload in payloads:
                with self.subTest(mode=mode, payload=payload):
                    r = subprocess.run([sys.executable, str(script), *mode, "--owner", "x"], input=payload, capture_output=True, text=True)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertTrue(r.stderr.strip())

    def test_hook_command_line_takes_deny_patterns(self):
        def run(command, tool="Bash"):
            event = {"tool_input": {"command": command}}
            if tool:
                event["tool_name"] = tool
            return subprocess.run([sys.executable, str(REPO / "tools" / "claude_agent_guard.py"), "bash-allowlist", "--allow", "tool *", "--deny", "*--bad*",
                                   "--otherwise", "ask", "--owner", "x"], input=json.dumps(event), capture_output=True, text=True)
        self.assertEqual(run("tool a").returncode, 0)
        blocked = run('tool "a')
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("not permitted for this role", blocked.stderr)
        self.assertEqual(run("tool a --bad").returncode, 2)
        self.assertEqual(run("tool a", "").returncode, 2)
        self.assertEqual(run("tool a", "Monitor").returncode, 2)

    def test_hook_exit_codes(self):
        def run(event):
            return subprocess.run(
                [sys.executable, str(REPO / "tools" / "claude_agent_guard.py"), "bash-allowlist", "--allow", "git show*"],
                input=json.dumps(event), capture_output=True, text=True,
            )
        self.assertEqual(run({"tool_input": {"command": "git show HEAD"}}).returncode, 0)
        blocked = run({"tool_input": {"command": "git push"}})
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("Blocked", blocked.stderr)
        self.assertEqual(run({"tool_input": {}}).returncode, 2)


ENV = "IMPECCABLE_NO_TELEMETRY=1 DO_NOT_TRACK=1 IMPECCABLE_NO_UPDATE_CHECK=1 IMPECCABLE_NO_TASTE=1 IMPECCABLE_NO_SWITCH_SYNC=1"
LAUNCHER = "E:/config_harmess/skills/impeccable/scripts/impeccable.cmd"
CONTEXT = f"{ENV} {LAUNCHER} context"
SEARCH = "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py"
RECALL = "python E:/config_harmess/tools/recall.py"
OLD_SEARCH = r'python -B "E:\config_harmess\skills\ui-ux-pro-max\scripts\search.py"'
OLD_LAUNCHER = r'"E:\config_harmess\skills\impeccable\scripts\impeccable.cmd"'
SEPARATORS = (";", "&&", "||", "|", "&", "\n")
WRITE_FLAGS = ("--persist", "-o .", "--page home", "--force")


def hook_flags(command):
    argv = shlex.split(command)
    assert argv[2] == "bash-allowlist", argv[:3]
    flags = {"--allow": [], "--deny": [], "--otherwise": ["deny"], "--owner": [""]}
    for flag, value in zip(argv[3::2], argv[4::2]):
        flags[flag].append(value)
    return argv, flags


def quoted_separator_rows():
    rows = []
    for quote in ('"', "'"):
        for sep in SEPARATORS:
            for flag in WRITE_FLAGS:
                rows.append(f"{SEARCH} {quote}x{sep} cd {quote} {flag}")
                rows.append(f"{SEARCH} {quote}x{sep}cd {quote} {flag}")
            rows.append(f"{CONTEXT} --target {quote}x{sep}cd {quote} detect")
            rows.append(f"{CONTEXT} --target {quote}x{sep} cd {quote}")
    return rows


class UxUiShellPolicyTest(unittest.TestCase):
    """The real ux-ui frontmatter, translated to its hook, run against the commands the role may and may not issue."""

    ALLOWED = [
        CONTEXT,
        CONTEXT + " --target src/app.tsx",
        CONTEXT + " --target E:/p/src/app.tsx",
        'cd "E:/p" && ' + CONTEXT,
        "cd E:/p && " + CONTEXT + " --target src/app.tsx",
        "cd x && cd y",
        'cd "E:/my project"',
        "cd x",
        SEARCH + ' "fintech dashboard" --design-system -f markdown',
        SEARCH + ' "saas analytics" --domain ux',
        SEARCH + ' "time series comparison" --domain chart',
        SEARCH + " fintech --stack nextjs",
        RECALL + ' --repo E:/p --rules "quy tac thiet ke"',
        "cd E:/p && " + RECALL + ' --repo E:/p --rules "ui tokens"',
        'python  -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py "x" --domain ux',
        'cd E:/p &&  ' + SEARCH + ' "x" --stack react',
        SEARCH + ' "fintech dashboard, analytics" --domain ux', CONTEXT + " --target src/a,b.tsx", CONTEXT + " --target src//app.tsx",
    ]
    SHELL_ROWS = [
        "cd x;cd y", "cd x|cd y", "cd x & cd y", "cd x&&cd y", "cd x\ncd y", "cd x\r\ncd y",
        SEARCH + ' "x && cd " --domain ux', SEARCH + ' "x --domain ux', SEARCH + " 'x' --domain ux", SEARCH + " x\\ y --domain ux",
        SEARCH + ' "x"" --persist ""y" --domain ux',
        "cd () ( calc.exe ) && cd x", "function cd { x; } && cd x", "cd () ( calc.exe )", "cd x &&", "&& cd x", "cd x && && cd y", "cd x || cd y",
    ]
    EXPANSION_FRAGMENTS = ["$HOME", "$(x)", "`x`", "${x}", "~/x", "*", "?", "[a]", "{a,b}", "!!", "<(x)", "> f", "< f", "2>&1", "#comment"]
    CMD_ROWS = [
        CONTEXT + " --target x%PROGRAMFILES:~10,1%detect", CONTEXT + " --target x%PROGRAMFILES:~10,1%--json", CONTEXT + " --target %USERPROFILE%",
        CONTEXT + " --target %0", CONTEXT + " --target x^&calc", CONTEXT + " --target !x!", CONTEXT + " --target x(y)", CONTEXT + ' --target "a b"',
        CONTEXT + ' --target "x"', CONTEXT + " --target x detect", CONTEXT + " detect", CONTEXT + " --target=x", CONTEXT + " --target -x",
        CONTEXT + " --target", 'cd "E:/p" && ' + CONTEXT + ' --target "x"', CONTEXT + " --target x%COMSPEC:~-1%y", CONTEXT + " --target -",
        CONTEXT + " --target --flag", CONTEXT + " --target E:/x/*", CONTEXT + " --target x --persist", CONTEXT + " --target x\tdetect",
        CONTEXT + " --target  x   detect",
    ]
    ARGPARSE_ROWS = [
        SEARCH + ' "x" --domain ux --pers', SEARCH + ' "x" --domain ux --pa home', SEARCH + ' "x" --domain ux --forc', SEARCH + ' "x" --domain ux -o .',
        SEARCH + ' "x" --domain ux -o.', SEARCH + ' "x" --domain ux --output-dir=x', SEARCH + ' "x" --domain ux --o x', SEARCH + ' "x" --domain ux --ou=x',
        SEARCH + ' "x" --domain=ux', SEARCH + ' "x" -d ux', SEARCH + ' "x" --dom ux', SEARCH + " --persist --domain ux", SEARCH + " -- --domain ux",
        SEARCH + ' "x" -ds -f markdown', SEARCH + ' "x" --design-system -f markdown --persist', SEARCH + ' "x" --design-system -f json',
        SEARCH + ' "x" --design-system', SEARCH + ' "x" --domain ux -n 5', SEARCH + ' "x" --stack react --json', SEARCH + ' "x"',
        SEARCH + ' "x" --domain ux --json', SEARCH + ' "x" --domain ux -p name', SEARCH + ' "x" --domain ux --full', SEARCH + ' "x" --domain -o',
        SEARCH + ' "x" --stack --persist', SEARCH + ' -x --domain ux', SEARCH + ' "-x" --domain ux', SEARCH + ' "x" --design-system -f markdown extra',
        SEARCH + ' "x" --stack react --stack vue', SEARCH + ' "x" --domain ux --domain chart',
        RECALL + " --re E:/p --ru q", RECALL + " --repo -x --rules q", RECALL + " --repo E:/p --rules -h", RECALL + " --repo E:/p",
        RECALL + " --repo E:/p --rules q --json", RECALL + " --rules q --repo E:/p", RECALL + " --repo E:/p --rules q extra",
    ]
    FLAG_ROWS = [
        SEARCH + ' "x" --persist', SEARCH + ' "x" --pers', SEARCH + ' "x" --page home', SEARCH + ' "x" --pa home',
        SEARCH + ' "x" --force', SEARCH + ' "x" --forc', SEARCH + ' "x" -o .', SEARCH + ' "x" -o.',
        SEARCH + ' "x" --output-dir=x', SEARCH + ' "x" --o x', SEARCH + ' "x" --ou x',
        SEARCH + ' "x" --p""ersist', SEARCH + """ "x" --p'ersist'""", SEARCH + r' "x" --p\ersist',
        SEARCH + ' "x" -""o .', SEARCH + """ "x" '-'o .""", SEARCH + ' "x" --fo""rce',
        SEARCH + """ "x" --p$'e'rsist""", SEARCH + r""" "x" $'\055o' .""",
        SEARCH + ' "x" --design-system --persist --page home',
        SEARCH + ' "x" --domain ux --p""ersist', SEARCH + ' "x" --domain ux --fo""rce', SEARCH + ' "x" --domain ux -""o .',
        SEARCH + ' "x"\t-o .', SEARCH + ' "x"\t--persist', SEARCH + ' "x" \t --pa home',
        SEARCH + ' "x" --pers\\\nist', SEARCH + ' "x" -\\\no .',
    ]
    PROGRAM_ROWS = [
        LAUNCHER + " detect --json --changed",
        LAUNCHER + " context",
        ENV + " " + LAUNCHER + " detect --json --changed",
        "IMPECCABLE_BIN=x " + CONTEXT,
        ENV + " IMPECCABLE_HOME=x " + LAUNCHER + " context",
        "DO_NOT_TRACK=1 " + LAUNCHER + " context",
        "IMPECCABLE_NO_TELEMETRY=1 DO_NOT_TRACK=1 IMPECCABLE_NO_UPDATE_CHECK=1 IMPECCABLE_NO_TASTE=1 " + LAUNCHER + " context",
        "DO_NOT_TRACK=1 IMPECCABLE_NO_TELEMETRY=1 IMPECCABLE_NO_UPDATE_CHECK=1 IMPECCABLE_NO_TASTE=1 IMPECCABLE_NO_SWITCH_SYNC=1 " + LAUNCHER + " context",
        "PYTHONPATH=x " + SEARCH + ' "x" --domain ux',
        "python -B other.py",
        "python -B x.py " + SEARCH,
        "node x.mjs",
        "git status",
        "cd x && PYTHON -B x.py",
        RECALL + " && rm x",
        RECALL + " --repo E:/p --rules x && rm -rf y",
        RECALL + " --repo E:/p --rules x > out.txt",
        "python E:/config_harmess/tools/other.py --repo E:/p --rules q",
        "python -B E:/config_harmess/tools/recall.py --repo E:/p --rules q",
    ]
    TRAVERSAL_ROWS = [
        r'python -B "E:\config_harmess\skills\ui-ux-pro-max\scripts\search.py\ \..\..\..\..\..\tmp\evil.py" hi',
        ENV + " " + OLD_LAUNCHER[:-1] + r'\ \..\..\..\..\tmp\evil.cmd" context',
        OLD_SEARCH + ' "x" --domain ux',
        ENV + " " + OLD_LAUNCHER + " context",
        'python -B "E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py" "x"',
        ENV + ' "E:/config_harmess/skills/impeccable/scripts/impeccable.cmd" context',
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py/../../../../tools/sync_claude_code.py",
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.pyc x --domain ux",
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py\\ ../x.py",
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/../scripts/search.py x --domain ux",
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py/../x.py x --domain ux",
        "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py\tx --domain ux",
        f"{ENV} {LAUNCHER}/../evil.cmd context",
        f"{ENV} {LAUNCHER}\\ context",
        f"{ENV} {LAUNCHER}x context",
        f"{ENV} E:/config_harmess/skills/impeccable/scripts/../scripts/impeccable.cmd context",
        f"{ENV} {LAUNCHER}\tcontext",
        f"{ENV}  {LAUNCHER} context --x",
    ]
    UNICODE_ROWS = [
        SEARCH + ' "x" --domain ux\u00a0--persist', "cd x\u2028cd y", "cd x \uff06\uff06 cd y", SEARCH + ' "x" --domain ux \u2013persist',
        "\u0441d x", "cd x\x00", "cd x\tcd y", "cd x\x0bcd y", "cd x\x0ccd y", "cd\tx", "cd x\x0b&&\x0bcd y",
        RECALL + ' --repo E:/p --rules "thi\u1ebft k\u1ebf"', SEARCH + ' "caf\u00e9" --domain ux', "cd \u202ex",
    ]
    GLOB_ROWS = [
        SEARCH + ' "x" --p[e]rsist', SEARCH + ' "x" --?utput-dir x', SEARCH + ' "x" -[o] .', SEARCH + ' "x" --per*',
        SEARCH + ' "x" -?', SEARCH + " x*", "cd *", "cd [a]", RECALL + " --repo E:/p* --rules ui",
    ]

    UNC_ROWS = [
        "cd //evil/share", 'cd "//evil/share"', "cd //evil/share && " + CONTEXT, "cd E:/p && cd //evil/share", "cd ///evil/share", "cd //",
        RECALL + " --repo //host/share/x --rules q", RECALL + ' --repo "//host/share/x" --rules "ui tokens"', "cd E:/p && " + RECALL + " --repo //evil/x --rules q",
        CONTEXT + " --target //host/share/x", 'cd "//host/x" && ' + CONTEXT + " --target src/app.tsx",
        SEARCH + ' "x" --stack //host/x', SEARCH + ' "//x" --domain ux', "cd E:/ok //evil/x", "cd //evil/x E:/ok",
        r"cd \\evil\share", r'cd "\\evil\share"', "cd \\\\evil/share",
        "cd \\/h/s", "cd /\\h\\s", 'cd "/\\h\\s"', "cd \\//h/s", RECALL + " --repo \\/h/s --rules q", RECALL + " --repo /\\h\\s --rules q",
        CONTEXT + " --target /\\h\\s", CONTEXT + " --target \\/h/s", "cd E:/p && cd /\\h\\s", "cd -- //h/s", "cd -P //h/s",
        CONTEXT + " --target a,//h/s", CONTEXT + " --target a=//h/s", CONTEXT + " --target src/a,//h/s", RECALL + " --repo E:/p,//h/s --rules q",
        RECALL + " --repo=//h/s --rules q", RECALL + ' --repo " //h/s" --rules q', RECALL + ' --repo "E:/p " --rules q', RECALL + ' --repo " E:/p" --rules q',
        RECALL + ' --repo E:/p --rules "a, //h/s"', 'cd " E:/p"', 'cd "E:/p "', 'cd "//h/s "', SEARCH + ' "x, //h/s" --domain ux', SEARCH + ' "x " --domain ux',
        RECALL + " --repo /??/UNC/h/s/x --rules q", RECALL + " --repo /??/C:/x --rules q", "cd /??/UNC/h/s", "cd /??/C:/x", RECALL + " --repo //?/C:/x --rules q",
        RECALL + " --repo //./C:/x --rules q", RECALL + " --repo \\??\\UNC\\h\\s --rules q", "cd \\??\\UNC\\h\\s",
        CONTEXT + " --target file://h/s/x", CONTEXT + " --target file:x", CONTEXT + " --target FILE:///x", CONTEXT + " --target File:C:/x", CONTEXT + " --target a,file:x",
        CONTEXT + " --target a=file://h/s", RECALL + " --repo file://h/s --rules q", "cd file://h/s", 'cd "file:x"',
    ]

    @classmethod
    def setUpClass(cls):
        fm, _ = parse_out(sync.build(REPO / "agents")["ux-ui.md"])
        (entry,) = [e for e in fm["hooks"]["PreToolUse"] if "bash-allowlist" in e["hooks"][0]["command"]]
        cls.matcher = entry["matcher"]
        cls.command = entry["hooks"][0]["command"]
        cls.argv, cls.flags = hook_flags(cls.command)
        expansions = [f'{SEARCH} "x {frag}" --domain ux' for frag in cls.EXPANSION_FRAGMENTS]
        expansions += [f"cd {frag}" for frag in cls.EXPANSION_FRAGMENTS] + [f"{CONTEXT} --target {frag}" for frag in cls.EXPANSION_FRAGMENTS]
        cls.expansion_rows = expansions
        cls.blocked = [*cls.SHELL_ROWS, *cls.expansion_rows, *cls.CMD_ROWS, *cls.ARGPARSE_ROWS, *cls.FLAG_ROWS, *cls.PROGRAM_ROWS,
                       *cls.TRAVERSAL_ROWS, *cls.UNICODE_ROWS, *cls.GLOB_ROWS, *cls.UNC_ROWS, *quoted_separator_rows()]

    def evaluate(self, command, tool="Bash"):
        return guard.evaluate("bash-allowlist", {"tool_name": tool, "tool_input": {"command": command}}, self.flags["--allow"],
                              self.flags["--otherwise"][-1], self.flags["--deny"], self.flags["--owner"][-1])

    def test_hook_covers_every_shell_tool_and_has_deny_flags_before_owner(self):
        self.assertEqual(self.matcher, "Bash|PowerShell|Monitor")
        self.assertEqual(len(self.flags["--allow"]), 7)
        self.assertEqual(len(self.flags["--deny"]), 6)
        self.assertEqual(self.flags["--owner"][-1], "ux-ui")
        self.assertTrue(self.command.endswith('--owner "ux-ui"'))
        self.assertLess(self.command.index("--deny"), self.command.index("--owner"))

    def test_no_pattern_of_the_role_has_a_wildcard_that_can_stand_for_a_quote_or_a_path_separator(self):
        for pattern in [*self.flags["--allow"], *self.flags["--deny"]]:
            with self.subTest(pattern=pattern):
                self.assertNotIn("?", pattern)
                self.assertNotIn('"', pattern)
                self.assertNotIn("[", pattern)
        for pattern in self.flags["--allow"]:
            with self.subTest(allow=pattern):
                self.assertTrue(all(token == "*" or "*" not in token for token in pattern.split(" ")))
                self.assertNotIn("  ", pattern)

    def test_frontmatter_shell_map_is_the_agreed_one(self):
        text = (REPO / "agents" / "ux-ui.md").read_text(encoding="utf-8")
        fm, _ = sync.split_frontmatter(text)
        self.assertEqual(fm["permission"]["edit"], "deny")
        self.assertEqual(fm["permission"]["subagent"], "deny")
        shell = fm["permission"]["shell"]
        self.assertEqual(list(shell)[0], "*")
        self.assertEqual(shell["*"], "deny")
        self.assertEqual(list(shell.values()), ["deny"] + ["allow"] * 7 + ["deny"] * 6)
        self.assertEqual([k for k, v in shell.items() if v == "deny"][1:],
                         ["*search.py* *--pe*", "*search.py* *--pa*", "*search.py* *--forc*", "*search.py* *-o*",
                          "*impeccable.cmd* context --target * *", "*impeccable.cmd* context --target -*"])
        script = "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py"
        self.assertEqual([k for k, v in shell.items() if v == "allow"], [
            "cd *", "python E:/config_harmess/tools/recall.py --repo * --rules *", CONTEXT, CONTEXT + " --target *",
            script + " * --design-system -f markdown", script + " * --domain *", script + " * --stack *"])

    def test_allowed_commands_exit_0(self):
        for command in self.ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(self.evaluate(command)[0], 0, self.evaluate(command)[2])

    def test_blocked_commands_exit_2(self):
        for command in self.blocked:
            with self.subTest(command=command):
                self.assertEqual(self.evaluate(command)[0], 2)

    def test_the_table_covers_every_layer(self):
        self.assertGreaterEqual(len(quoted_separator_rows()), 6 * 2 * (4 * 2 + 2))
        self.assertGreaterEqual(len(self.expansion_rows), 45)
        self.assertGreaterEqual(len(self.blocked), 300)

    def test_no_command_is_allowed_through_any_other_shell_tool(self):
        for tool in ("PowerShell", "Monitor", "Task", "", "bash"):
            for command in self.ALLOWED:
                with self.subTest(tool=tool, command=command):
                    code, _, err = self.evaluate(command, tool)
                    self.assertEqual(code, 2)
                    self.assertIn("only through Bash", err)
        code, _, _ = guard.evaluate("bash-allowlist", {"tool_name": "Monitor", "tool_input": {"description": "x"}}, self.flags["--allow"], "deny",
                                    self.flags["--deny"], "ux-ui")
        self.assertEqual(code, 2)

    def test_real_hook_command_agrees_through_a_subprocess(self):
        argv = [sys.executable, *self.argv[1:]]

        def run(command, tool="Bash"):
            return subprocess.run(argv, input=json.dumps({"tool_name": tool, "tool_input": {"command": command}}), capture_output=True, text=True)
        for command in (CONTEXT, CONTEXT + " --target src/app.tsx", SEARCH + ' "fintech dashboard" --design-system -f markdown', "cd x && " + CONTEXT,
                        RECALL + ' --repo E:/p --rules "ui tokens"', SEARCH + " fintech --stack nextjs"):
            with self.subTest(command=command):
                self.assertEqual(run(command).returncode, 0)
        sample = [SEARCH + ' "x" --p""ersist', SEARCH + ' "x" --persist', CONTEXT + " --target x detect", "git status",
                  SEARCH + ' "x; cd " --persist', SEARCH + " 'x && cd ' -o .", SEARCH + ' "x | cd " --page home', SEARCH + ' "x\ncd " --force',
                  CONTEXT + ' --target "x;cd " detect', CONTEXT + " --target 'x && cd ' detect",
                  r'python -B "E:\config_harmess\skills\ui-ux-pro-max\scripts\search.py\ \..\..\..\..\..\tmp\evil.py" hi',
                  "python -B E:/config_harmess/skills/ui-ux-pro-max/scripts/search.py/../../../../tools/sync_claude_code.py",
                  SEARCH + ' "x" --p[e]rsist', CONTEXT + " --target -x", CONTEXT + " --target x%PROGRAMFILES:~10,1%detect",
                  CONTEXT + " --target %USERPROFILE%", SEARCH + ' "x" --domain ux --pers', SEARCH + ' "x" --domain=ux']
        for command in sample:
            with self.subTest(command=command):
                self.assertEqual(run(command).returncode, 2)
        for tool in ("PowerShell", "Monitor"):
            self.assertEqual(run(CONTEXT, tool).returncode, 2, tool)
        monitor = subprocess.run(argv, input=json.dumps({"tool_name": "Monitor", "tool_input": {"description": "d"}}), capture_output=True, text=True)
        self.assertEqual(monitor.returncode, 2)
        owned = subprocess.run(argv, input=json.dumps({"agent_id": "a1", "agent_type": "forge", "tool_input": {"command": "git status"}}),
                               capture_output=True, text=True)
        self.assertEqual(owned.returncode, 0)


# Tools that start another session, agent, thread, workflow or scheduled job (or reach one that does).
T3 = "mcp__t3-code__"
LAUNCH_TOOLS = [
    *(T3 + n for n in ("delegate_task", "t3_thread_launch", "create_threads", "t3_thread_send", "t3_thread_send_attachments", "t3_thread_transfer",
                       "t3_worktree_handoff", "schedule_task", "run_scheduled_task_now", "t3_thread_configure", "t3_thread_interrupt", "t3_workflow_stop",
                       "t3_queue", "t3_pending_request", "pull_request_respond", "t3_project_create", "t3_project_clone")),
    "CronCreate", "CronDelete", "RemoteTrigger", "SendMessage", "SendToProject", "SendToProjectThread", "Workflow", "EnterWorktree", "ExitWorktree", "Agent", "Task",
    "TaskStop", "Monitor", "PowerShell", "Edit", "Write", "NotebookEdit", "mcp__hindsight__retain", "mcp__miro__board_create", "mcp__claude_ai_Claude_Docs__create",
]
UX_UI_TOOLS = ["Read", "Grep", "Glob", "Bash", "Skill", "ToolSearch", "WebFetch", "WebSearch", "mcp__figwright__*"]
REVIEW_TOOLS = ["Read", "Grep", "Glob", "Bash", "Skill", "ToolSearch"]
REVIEWERS = {"cross-review.md", "arbiter.md", "sentinel.md"}  # plan-review names codegraph and the MCP recall, so it keeps every tool (follow-up)


class UxUiToolAllowlistTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fm, _ = parse_out(sync.build(REPO / "agents")["ux-ui.md"])
        cls.tools = cls.fm["tools"].split(", ")

    def test_the_generated_agent_has_exactly_the_agreed_tools_allowlist(self):
        self.assertEqual(self.tools, UX_UI_TOOLS)
        source, _ = sync.split_frontmatter((REPO / "agents" / "ux-ui.md").read_text(encoding="utf-8"))
        self.assertEqual(list(source["permission"]["tools"].items()), [("*", "deny"), *((t, "allow") for t in UX_UI_TOOLS)])

    def test_no_tool_that_starts_a_session_agent_thread_workflow_or_scheduled_job_is_reachable(self):
        import fnmatch
        for launch in LAUNCH_TOOLS:
            for entry in self.tools:
                with self.subTest(tool=launch, entry=entry):
                    self.assertFalse(fnmatch.fnmatchcase(launch, entry), f"{entry} reaches {launch}")

    def test_every_entry_is_a_known_built_in_or_the_figwright_server_and_nothing_else(self):
        for entry in self.tools:
            self.assertTrue(entry in {"Read", "Grep", "Glob", "Bash", "Skill", "ToolSearch", "WebFetch", "WebSearch"} or entry == "mcp__figwright__*", entry)
        self.assertNotIn("*", self.tools)
        self.assertFalse([t for t in self.tools if t.startswith("mcp__") and not t.startswith("mcp__figwright__")])

    def test_the_other_limits_of_the_role_stay(self):
        self.assertEqual(self.fm["disallowedTools"], "Edit, Write, NotebookEdit, Agent")
        self.assertEqual([e["matcher"] for e in self.fm["hooks"]["PreToolUse"]], ["Bash|PowerShell|Monitor", "Read|Grep|Glob"])
        self.assertTrue({"Edit", "Write", "NotebookEdit", "Agent"}.isdisjoint(self.tools))

    def test_read_grep_and_glob_get_the_network_path_hook(self):
        entry = self.fm["hooks"]["PreToolUse"][1]
        self.assertTrue(entry["hooks"][0]["command"].endswith(' path-no-network  --owner "ux-ui"'), entry["hooks"][0]["command"])

    def test_only_the_roles_with_a_checked_contract_got_a_tools_allowlist(self):
        for name, text in sync.build(REPO / "agents").items():
            fm, _ = parse_out(text)
            with self.subTest(agent=name):
                self.assertEqual("tools" in fm, name in {"ux-ui.md", *REVIEWERS}, name)
                self.assertEqual(any(e["matcher"] == "Read|Grep|Glob" for e in (fm.get("hooks") or {}).get("PreToolUse", [])), "tools" in fm)

    def test_the_role_file_tells_the_role_which_tools_exist(self):
        text = (REPO / "agents" / "ux-ui.md").read_text(encoding="utf-8")
        self.assertIn("Start no other session, agent, thread, workflow or scheduled job", text)
        self.assertIn("`permission.tools`", text)


class ReviewerToolAllowlistTest(unittest.TestCase):
    def test_each_reviewer_has_exactly_the_six_local_tools_and_the_network_path_hook(self):
        import fnmatch
        for name in sorted(REVIEWERS):
            fm, _ = parse_out(sync.build(REPO / "agents")[name])
            with self.subTest(agent=name):
                self.assertEqual(fm["tools"].split(", "), REVIEW_TOOLS)
                source, _ = sync.split_frontmatter((REPO / "agents" / name).read_text(encoding="utf-8"))
                self.assertEqual(list(source["permission"]["tools"].items()), [("*", "deny"), *((t, "allow") for t in REVIEW_TOOLS)])
                self.assertEqual(fm["disallowedTools"], "Edit, Write, NotebookEdit, Agent")
                self.assertIn("Read|Grep|Glob", [e["matcher"] for e in fm["hooks"]["PreToolUse"]])
                for launch in LAUNCH_TOOLS:
                    for entry in REVIEW_TOOLS:
                        self.assertFalse(fnmatch.fnmatchcase(launch, entry), f"{entry} reaches {launch}")
                for tool in ("mcp__t3-code__t3_thread_launch", "mcp__t3-code__create_threads", "mcp__t3-code__delegate_task", "mcp__t3-code__schedule_task",
                             "WebFetch", "WebSearch"):
                    self.assertNotIn(tool, REVIEW_TOOLS)

    def test_arbiter_and_sentinel_record_that_they_keep_unrestricted_bash(self):
        for name in ("arbiter.md", "sentinel.md"):
            text = (REPO / "agents" / name).read_text(encoding="utf-8")
            with self.subTest(agent=name):
                self.assertIn("Accepted risk: this role keeps unrestricted Bash (it must run tests, git and python).", text)
                self.assertIn("it is not an OS or filesystem sandbox", text)
                self.assertNotIn('"cd *"', text)

    def test_the_contracts_name_no_mcp_or_web_tool_they_need(self):
        import re
        for name in sorted(REVIEWERS):
            text = (REPO / "agents" / name).read_text(encoding="utf-8")
            with self.subTest(agent=name):
                self.assertIsNone(re.search(r"mcp__|codegraph|webfetch|websearch|`recall` with|MCP `recall`", text, re.I))

    def test_plan_review_is_left_alone_because_its_contract_names_codegraph_and_the_mcp_recall(self):
        text = (REPO / "agents" / "plan-review.md").read_text(encoding="utf-8")
        self.assertIn("codegraph_explore", text)
        self.assertIn("MCP `recall`", text)
        self.assertNotIn("tools", parse_out(sync.build(REPO / "agents")["plan-review.md"])[0])


class CrossReviewShellPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fm, _ = parse_out(sync.build(REPO / "agents")["cross-review.md"])
        (entry,) = [e for e in fm["hooks"]["PreToolUse"] if "bash-allowlist" in e["hooks"][0]["command"]]
        cls.argv, cls.flags = hook_flags(entry["hooks"][0]["command"])

    def evaluate(self, command, otherwise=None, tool="Bash"):
        return guard.evaluate("bash-allowlist", {"tool_name": tool, "tool_input": {"command": command}}, self.flags["--allow"],
                              otherwise or self.flags["--otherwise"][-1], self.flags["--deny"], self.flags["--owner"][-1])

    GIT_PATH_DODGES = [
        'cd "E:/r" && git diff --no-index //h/s/a b', 'cd "E:/r" && git diff -O//h/s/o a b', 'cd "E:/r" && git rev-parse --resolve-git-dir //h/s/x',
        'cd "E:/r" && git diff \\\\h\\s\\a b', "git diff \\\\h\\s\\a b",
        "git diff --no-index a b", "git diff --no-index=x a b", "git diff -O o a b", "git diff -Oo a b", "git diff -pO o a b", "git diff --orderfile=o a b", "git diff --orderfile o a b",
        "git diff --order=o a b", "git show --orderfile o", "git rev-parse --resolve-git-dir x", "git rev-parse --resolve-git-dir=x",
        "git diff A B -- //h/s/x", "git show //h/s/x", 'git show "//h/s/x"', "git diff /\"\"/h/s", "git diff /'/h/s'", "git diff \\/\\h\\s", "git diff /\\h\\s a",
        "git diff /??/UNC/h/s/x a", "git diff \\??\\UNC\\h\\s\\x a", "git diff \\??/UNC/h/s/x a", "git diff /??/C:/x a", "git diff a?/b", "git show HEAD:a//b",
        "git log -- \\\\h\\s", 'git diff " //h/s/x" b', "git diff A B -- C:\\\\h", "git cat-file -p //h/s/x", "git ls-tree HEAD //h/s", "git merge-base //h/s a",
        "git diff --no-index \\\\h\\s\\a b", "git diff a ?\\b", "git diff -- ?/x",
    ]

    VARIABLE_DODGES = [
        "cd C:/x && git diff --stat $LOGONSERVER/C$/Windows/win.ini $LOGONSERVER/C$/Windows/system.ini", "git diff --stat $LOGONSERVER/C$/Windows/win.ini a",
        "git diff $LOGONSERVER.attacker.example/s/a b", "git show $CLAUDE_CODE_MESSAGING_SOCKET", 'git diff "$LOGONSERVER/C$/Windows/win.ini" a',
        'cd "C:/x" && git diff "$LOGONSERVER"/s/a b', "git log $HOME", "git diff a$b", "git log --format=%H$", "cd C:/x && git show $X:a", "git diff $", "git diff $'//h/s' a",
    ]
    FILTER_DODGES = [
        "git cat-file --filters HEAD:x", "git cat-file --filters=x HEAD:x", "git cat-file --textconv HEAD:x", "git cat-file --textconv=x HEAD:x", "git cat-file --text HEAD:x",
        "git cat-file --te HEAD:x", "git cat-file --tex HEAD:x", "git cat-file --textc HEAD:x", "git cat-file --textco HEAD:x", "git cat-file --textcon HEAD:x",
        "git cat-file --fi HEAD:x", "git cat-file --fil HEAD:x", "git cat-file --filt HEAD:x", "git cat-file --filter HEAD:x", "git cat-file --filte HEAD:x",
        "git show --textconv HEAD:x", "git diff --textconv A B", "git diff --text A B", "git log -p --textconv", "cd C:/x && git cat-file --filters HEAD:x",
    ]
    OUTSIDE_PATH_DODGES = [
        "git diff A B -- ../x", "git diff -- ../../x", "git diff -- a/../../x", "git diff -- a\\..\\x", "git diff -- /etc/passwd", "git diff -- E:/x", "git diff -- C:\\x",
        "git diff -- ~/x", "git show /e/x", "git show HEAD:../x", "git log -- /x", "git diff -- ..", "git ls-tree HEAD ../x", "git cat-file -p /x", "git merge-base ../x a",
    ]

    def test_a_variable_is_refused_in_every_command_of_a_hook_that_allows_cd(self):
        for tool in ("Bash", "PowerShell"):
            for command in self.VARIABLE_DODGES:
                for otherwise in ("deny", "ask"):
                    with self.subTest(tool=tool, command=command, otherwise=otherwise):
                        code, out, err = self.evaluate(command, otherwise, tool)
                        self.assertEqual((code, out), (2, ""))
                        self.assertIn("Blocked by agent policy", err)

    def test_filter_and_conversion_options_are_refused_with_their_abbreviations(self):
        for tool in ("Bash", "PowerShell"):
            for command in self.FILTER_DODGES:
                with self.subTest(tool=tool, command=command):
                    self.assertEqual(self.evaluate(command, tool=tool)[0], 2)
                    self.assertEqual(self.evaluate(command, "ask", tool)[0], 2)

    def test_an_absolute_path_or_a_dot_dot_segment_is_refused_but_a_range_and_a_tree_path_are_not(self):
        for command in self.OUTSIDE_PATH_DODGES:
            for tool in ("Bash", "PowerShell"):
                with self.subTest(tool=tool, command=command):
                    self.assertEqual(self.evaluate(command, tool=tool)[0], 2)
        for command in ("git diff A..B", "git diff A...B -- src/a.ts", "git log HEAD~3..HEAD", "git diff origin/main...HEAD", "git show HEAD:src/a.ts", "git show HEAD~1:a",
                        "git diff -- src/a..b.ts", "git log --format=%H", "git log --format=%H A..B", "git diff --no-textconv A B", "git cat-file -p abc", "git cat-file -t abc",
                        "git cat-file -s abc", "git cat-file -e abc", "git diff -- a/b/c", "git ls-tree -r HEAD src"):
            with self.subTest(command=command):
                code, _, err = self.evaluate(command)
                self.assertEqual(code, 0, err)

    def test_the_commands_the_role_file_names_contain_no_dollar_sign(self):
        import re
        found = 0
        for rel in ("agents/cross-review.md", "skills/cross-pr-review/SKILL.md", "workflows/cross-pr-review.md", "templates/cross-pr-review-verdict.md"):
            for command in re.findall(r"`(git [^`]+)`", (REPO / rel).read_text(encoding="utf-8")):
                found += 1
                with self.subTest(file=rel, command=command):
                    self.assertNotIn("$", command)
        self.assertGreater(found, 0)

    def test_git_arguments_that_open_a_path_outside_the_repository_are_refused(self):
        for tool in ("Bash", "PowerShell"):
            for command in self.GIT_PATH_DODGES:
                for full in (command, 'cd "E:/r" && ' + command):
                    with self.subTest(tool=tool, command=full):
                        self.assertEqual(self.evaluate(full, tool=tool)[0], 2)
                        self.assertEqual(self.evaluate(full, "ask", tool)[0], 2)

    def test_the_legitimate_review_commands_stay_allowed(self):
        for command in ('cd "E:/r" && git diff A B', 'cd "E:/r" && git diff A B -- src/app.ts', 'git show "HEAD:path/with spaces"', "git show HEAD:path/with spaces",
                        'cd "E:/my repo" && git show HEAD~1:README.md', "git diff --stat A B", "git diff -U3 A B", "git diff -M --name-status A..B", "git log --oneline -n 5",
                        'git log --format="%h (%an)" A..B', "git log --format=%h", "git rev-parse HEAD", "git merge-base A B", "git cat-file -p abc", "git ls-tree -r HEAD",
                        "git diff --name-only origin/main...HEAD", "git show abc:src/a.py", 'cd "C:/x" && git rev-parse HEAD && git merge-base A B'):
            for tool in ("Bash", "PowerShell"):
                with self.subTest(command=command, tool=tool):
                    code, _, err = self.evaluate(command, tool=tool)
                    self.assertEqual(code, 0, err)

    def test_a_hook_that_does_not_allow_cd_keeps_its_git_rules(self):
        for command in ("git diff --no-index a b", "git diff -O o a b", "git show //h/s/x"):
            self.assertEqual(guard.evaluate("bash-allowlist", {"tool_name": "Bash", "tool_input": {"command": command}}, ["git diff*", "git show*"])[0], 0, command)

    def test_every_cd_dodge_is_refused_by_the_real_hook(self):
        for tool in ("Bash", "PowerShell"):
            for dodge in GuardTest.CD_DODGES:
                for command in (dodge, dodge + " && git show a", "git show a && " + dodge):
                    with self.subTest(tool=tool, command=command):
                        self.assertEqual(self.evaluate(command, tool=tool)[0], 2)
                        self.assertEqual(self.evaluate(command, "ask", tool)[0], 2)

    def test_cd_comes_first_among_the_allow_rules(self):
        source, _ = sync.split_frontmatter((REPO / "agents" / "cross-review.md").read_text(encoding="utf-8"))
        shell = source["permission"]["shell"]
        self.assertEqual(list(shell)[:2], ["*", "cd *"])
        self.assertEqual([k for k, v in shell.items() if v == "allow"][0], "cd *")
        self.assertEqual(self.flags["--allow"][0], "cd *")
        self.assertEqual(len(self.flags["--allow"]), 8)
        self.assertEqual(self.flags["--deny"], [])

    def test_a_git_read_after_cd_to_the_repo_is_allowed(self):
        for command in ('cd "C:/x" && git diff A B', "cd C:/x && git log --oneline", 'cd "E:/my repo" && git show abc:src/a.py', "git show HEAD", "git diff a..b -- f",
                        'cd "C:/x" && git rev-parse HEAD && git merge-base A B', 'cd "C:/x" && git cat-file -p abc', 'cd "C:/x" && git ls-tree -r HEAD'):
            with self.subTest(command=command):
                self.assertEqual(self.evaluate(command)[0], 0, self.evaluate(command)[2])

    def test_everything_else_after_cd_is_still_refused(self):
        for command in ("cd x && rm -rf y", "cd x && git -C y show", "git show A; rm y", "cd x; rm y", "cd x && git push", "cd x && git status", "cd x || rm y",
                        "cd x && git show a | sh", 'cd x && git diff $(whoami)', "cd x && git diff `id`", "cd x && git show a > f", "cd x && git log < f",
                        "cd x && git diff --output=f", "cd x && git diff --ext-diff", "cd () ( calc.exe ) && git show a", "cd x\nrm y", "cd x & rm y",
                        "cd //evil/share && git show a", 'cd "//evil/share" && git diff a b', r"cd \\evil\share && git show a", "rm y", "python x.py", "cd x && python y.py"):
            with self.subTest(command=command):
                self.assertEqual(self.evaluate(command)[0], 2)
        for command in ("cd //evil/share && git show a", 'cd "//evil/share" && git diff a b', r"cd \\evil\share && git show a", "cd () ( calc.exe ) && git show a"):
            with self.subTest(command=command, otherwise="ask"):
                self.assertEqual(self.evaluate(command, "ask")[0], 2)  # a refusal no prompt can lift

    def test_the_role_file_tells_the_reviewer_how_to_reach_the_repo(self):
        text = (REPO / "agents" / "cross-review.md").read_text(encoding="utf-8")
        self.assertIn('prefix an allowed git command with `cd "<repo>" && `', text)
        self.assertIn("keep `<`, `>` and `$()` out of the arguments", text)
        self.assertIn("one plain path only", text)
        self.assertIn("both `/` or `\\`", text)
        self.assertIn("Accepted risk: after `cd` into a repository", text)
        self.assertIn("A textconv driver from the system git configuration can also run local helpers on the reviewed bytes", text)
        self.assertIn("creating a worktree for the review can run a Git LFS smudge filter (a network request) outside this hook", text)
        self.assertIn("It also refuses any `$` in the command", text)


if __name__ == "__main__":
    unittest.main()
