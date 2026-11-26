import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
            fm_out["disallowedTools"], "Edit, Write, NotebookEdit, Bash, PowerShell, Agent"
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
        self.assertEqual(fm_out["hooks"]["PreToolUse"][0]["matcher"], "Bash|PowerShell")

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

    def test_shell_deny_rules_stay_unsupported(self):
        text = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\npermission:\n  shell:\n    '*': ask\n    'rm *': deny\n---\nB\n"
        with self.assertRaises(sync.SyncError):
            sync.translate("x", *sync.split_frontmatter(text))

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
        self.assertEqual(set(by_matcher), {"Edit|Write|NotebookEdit", "Bash|PowerShell", "Agent|Task"})
        self.assertEqual(len(edits), 2)
        self.assertIn('path-allowlist --allow ".forge/*"', edits[0])
        self.assertIn('path-denylist --deny "**/.forge/ui-qa.md" --deny "**/.forge/arbiter.md" --deny "**/.forge/checks.md"', edits[1])
        self.assertIn("--otherwise ask", by_matcher["Bash|PowerShell"])
        agents = by_matcher["Agent|Task"]
        for name in ("worker-low", "arbiter", "ui-qa", "sentinel"):
            self.assertIn(f'--allow "{name}"', agents)
        for name in ("forge", "general", "explore"):
            self.assertNotIn(f'--allow "{name}"', agents)

    def test_body_is_verbatim(self):
        src = (REPO / "agents" / "arbiter.md").read_text(encoding="utf-8")
        _, body = sync.split_frontmatter(src)
        out = sync.build(REPO / "agents")["arbiter.md"]
        self.assertTrue(out.endswith(body.lstrip("\n")))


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
            self.assertEqual(len(list(out.glob("*.md"))), 15)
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


if __name__ == "__main__":
    unittest.main()
