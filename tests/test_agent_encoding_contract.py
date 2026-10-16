from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class AgentEncodingContractTests(unittest.TestCase):
    def test_agentgit_uses_official_flash_api_id(self):
        text = (ROOT / "agents" / "agentgit.md").read_text(encoding="utf-8")
        self.assertIn("\nmodel: 9router/ds/deepseek-flash\n", text)
        self.assertNotIn("model: 9router/ds/deepseek-v4.1-flash", text)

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
