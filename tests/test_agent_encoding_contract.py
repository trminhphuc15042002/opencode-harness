from pathlib import Path
import re
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]


class AgentEncodingContractTests(unittest.TestCase):
    def test_agentgit_uses_haiku(self):
        text = (ROOT / "agents" / "agentgit.md").read_text(encoding="utf-8")
        self.assertIn("\nmodel: claude-agent/haiku\n", text)

    def test_read_only_roles_deny_edits(self):
        for name in ("arbiter", "sentinel", "cross-review", "brainstorm", "brainstorm-low", "context-explorer", "plan-review", "ui-qa", "ux-ui"):
            with self.subTest(agent=name):
                text = (ROOT / "agents" / f"{name}.md").read_text(encoding="utf-8")
                frontmatter = text.split("\n---", 1)[0]
                self.assertIn("\n  edit: deny", frontmatter)

    def test_forge_may_only_edit_its_own_forge_directory(self):
        # Forge writes briefs and verdict files under .forge/ but never product code, so its
        # edit rule is path-scoped: deny everything, allow only paths inside a .forge directory.
        text = (ROOT / "agents" / "forge.md").read_text(encoding="utf-8")
        frontmatter = text.split("\n---", 1)[0]
        edit = yaml.safe_load(frontmatter)["permission"]["edit"]
        self.assertIsInstance(edit, dict)
        self.assertEqual(edit.get("*"), "deny")
        allowed = [pattern for pattern, action in edit.items() if action == "allow"]
        self.assertTrue(allowed)
        for pattern in allowed:
            with self.subTest(pattern=pattern):
                self.assertRegex(pattern, r"^(\*\*/)?\.forge/\*$")
        self.assertEqual({action for action in edit.values()}, {"deny", "allow"})

    def test_ux_ui_reads_user_invoked_pick_ui_library_as_a_file(self):
        # pick-ui-library sets disable-model-invocation, so the skill tool cannot load it for ux-ui.
        skill = (ROOT / "skills" / "pick-ui-library" / "SKILL.md").read_text(encoding="utf-8")
        text = (ROOT / "agents" / "ux-ui.md").read_text(encoding="utf-8")
        if "\ndisable-model-invocation: true\n" in skill:
            self.assertIn("read `E:\\config_harmess\\skills\\pick-ui-library\\SKILL.md` directly", text)

    def test_permissions_use_opencode_v2_tool_names(self):
        # OpenCode v2 silently ignores the v1 keys `bash`/`task`; the tools are `shell`/`subagent`.
        for path in sorted((ROOT / "agents").glob("*.md")):
            frontmatter = path.read_text(encoding="utf-8").split("\n---", 1)[0]
            with self.subTest(agent=path.stem):
                self.assertNotRegex(frontmatter, r"(?m)^  (bash|task):")
        for name in ("brainstorm", "brainstorm-low", "context-explorer", "doc-writer", "plan-review"):
            with self.subTest(agent=name):
                frontmatter = (ROOT / "agents" / f"{name}.md").read_text(encoding="utf-8").split("\n---", 1)[0]
                self.assertIn("\n  shell: deny", frontmatter)
                self.assertIn("\n  subagent: deny", frontmatter)

    def test_agents_and_workflows_have_no_known_mojibake(self):
        # UTF-8 decoded as CP437 or Windows-1252, then saved as UTF-8.
        broken = re.compile(r"\u0393[\u00c7\u00e5]|\u00df[\u2551\u2557]|\u00e2\u20ac|\ufffd")
        for directory in ("agents", "workflows"):
            for path in sorted((ROOT / directory).glob("*.md")):
                with self.subTest(path=str(path.relative_to(ROOT))):
                    text = path.read_text(encoding="utf-8")
                    self.assertIsNone(broken.search(text))


if __name__ == "__main__":
    unittest.main()
