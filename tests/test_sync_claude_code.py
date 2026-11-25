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
        text = "---\ndescription: d\nmode: subagent\nmodel: claude-agent/opus\npermission:\n  edit:\n    '*': deny\n---\nB\n"
        fm, body = sync.split_frontmatter(text)
        with self.assertRaises(sync.SyncError):
            sync.translate("x", fm, body)

    def test_real_agents_all_translate(self):
        files = sync.build(REPO / "agents", include_forge=False)
        self.assertEqual(len(files), 14)
        self.assertNotIn("forge.md", files)
        for name, text in files.items():
            fm, _ = parse_out(text)
            self.assertEqual(fm["name"] + ".md", name)
            self.assertTrue(fm["model"].startswith("claude-"))
        for ro in ("arbiter.md", "brainstorm.md", "context-explorer.md", "sentinel.md"):
            self.assertIn("Edit", parse_out(files[ro])[0]["disallowedTools"], ro)
        self.assertIn("hooks", parse_out(files["cross-review.md"])[0])
        self.assertNotIn("Edit", parse_out(files["worker-low.md"])[0].get("disallowedTools", ""))

    def test_body_is_verbatim(self):
        src = (REPO / "agents" / "arbiter.md").read_text(encoding="utf-8")
        _, body = sync.split_frontmatter(src)
        out = sync.build(REPO / "agents", False)["arbiter.md"]
        self.assertTrue(out.endswith(body.lstrip("\n")))


class CliTest(unittest.TestCase):
    def run_cli(self, out, *extra):
        return subprocess.run(
            [sys.executable, str(REPO / "tools" / "sync_claude_code.py"), "--out", str(out), *extra],
            capture_output=True, text=True, encoding="utf-8",
        )

    def test_write_then_check_then_drift(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "agents"
            self.assertEqual(self.run_cli(out).returncode, 0)
            self.assertEqual(len(list(out.glob("*.md"))), 14)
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


class GuardTest(unittest.TestCase):
    ALLOW = ["git show*", "git diff*", "git log*"]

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
