from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "impeccable"


class ImpeccableIntegrationTests(unittest.TestCase):
    def test_pinned_skill_and_engine(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("version: 4.6.0\n", text)
        self.assertNotIn("Bash(npx impeccable *)", text)
        self.assertEqual((SKILL / "scripts" / "VERSION").read_text().strip(), "0.1.15")
        self.assertTrue((SKILL / "scripts" / "impeccable.cmd").is_file())
        self.assertFalse((SKILL / "scripts" / "context.mjs").exists())

    def test_ux_ui_preserves_role_and_uses_windows_launcher(self):
        text = (ROOT / "agents" / "ux-ui.md").read_text(encoding="utf-8")
        self.assertIn('scripts\\impeccable.cmd" context', text)
        self.assertIn("cwd set to the target project", text)
        self.assertIn("once per session", text)
        self.assertIn("read existing PRODUCT.md and DESIGN.md directly", text)
        self.assertIn("Never write production code", text)
        self.assertIn("Browser verification stays with ui-qa", text)


if __name__ == "__main__":
    unittest.main()
