import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class UiUxProMaxIntegrationTests(unittest.TestCase):
    def test_pinned_revision_matches_agent_contract(self):
        manifest = json.loads((ROOT / "skills" / "ui-ux-pro-max.upstream.json").read_text(encoding="utf-8"))
        text = (ROOT / "agents" / "ux-ui.md").read_text(encoding="utf-8")
        self.assertEqual(len(manifest["revision"]), 40)
        self.assertIn(manifest["revision"], text)
        self.assertIn('scripts/search.py "', text)
        self.assertIn("Fetch stack guidance separately", text)
        self.assertIn("Do not combine `--stack` with `--design-system`", text)
        self.assertIn("Never pass `--persist`, `--force`, `--page` or `--output-dir`", text)
        self.assertIn("E:\\config_harmess\\skills\\ui-ux-pro-max", text)
        self.assertIn("Skill selection", text)
        self.assertIn("never `reference/critique.md`", text)
        self.assertIn("no `concept-seed`", text)
        self.assertIn("Existing approved tokens win", text)
        self.assertIn("keep `-o` out of query words", text)
        self.assertNotIn('"<skill-base-dir>\\scripts\\search.py"', text)
        self.assertNotIn('"E:\\config_harmess\\skills\\ui-ux-pro-max\\scripts\\search.py"', text)
        self.assertIn("no quotes around the path", text)
        self.assertIn("no `;`, `&`, `|`, `*`, `?`, `[`, `]` or `$` inside it", text)


if __name__ == "__main__":
    unittest.main()
