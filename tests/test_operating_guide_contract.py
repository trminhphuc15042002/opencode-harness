from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "OPERATING-GUIDE.md"


class OperatingGuideContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = GUIDE.read_text(encoding="utf-8")

    def test_required_operator_topics_are_present(self):
        required = [
            "# Forge Harness — Hướng Dẫn Vận Hành",
            "## 1. Cách đọc guide và trạng thái triển khai",
            "## 4. Cấu hình Hermes đã xác minh",
            "## 5. Roles, profiles và model routing",
            "## 6. Skills",
            "## 7. MCP, toolsets, plugins và tooling",
            "## 8. Flow ticket → worktree → delivery",
            "## 9. Context continuity: `/compact`, handoff, checkpoint và Git",
            "## 11. Learning, memory và OpenChamber Notes",
            "## 14. Git-Bash cookbook an toàn",
            "## 15. Troubleshooting",
        ]
        for marker in required:
            with self.subTest(marker=marker):
                self.assertIn(marker, self.content)

    def test_distinguishes_integrated_main_from_runtime_activation(self):
        for marker in [
            "MAIN — đang có trên `main`",
            "MAIN — integrated by HARNESS-5",
            "HARNESS-1",
            "HARNESS-2",
            "HARNESS-3",
            "HARNESS-4",
            "runtime activation",
            "Historical TestBench capacity blocker accepted by named human decision",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, self.content)

    def test_contains_mermaid_visuals_not_text_flow_blocks(self):
        self.assertGreaterEqual(self.content.count("```mermaid"), 2)
        self.assertNotIn("```text\nHuly/Jira ticket", self.content)
        self.assertNotIn("```text\nTicket →", self.content)

    def test_links_to_existing_canonical_docs(self):
        links = re.findall(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]+)?\)", self.content)
        relative_docs = [link for link in links if link.endswith(".md") and not link.startswith(("http://", "https://"))]
        self.assertGreaterEqual(len(relative_docs), 10)
        for link in relative_docs:
            with self.subTest(link=link):
                self.assertTrue((ROOT / link).is_file(), link)

    def test_default_recipes_are_local_and_secret_safe(self):
        forbidden = [
            "git push",
            "git merge",
            "hermes plugins enable",
            "hermes mcp install",
            "BEGIN PRIVATE KEY",
        ]
        lowered = self.content.lower()
        for item in forbidden:
            with self.subTest(item=item):
                self.assertNotIn(item.lower(), lowered)
        self.assertIsNone(re.search(r"\bsk-[A-Za-z0-9_-]{20,}\b", self.content))
        self.assertIn("secret", lowered)
        self.assertIn("không tự động ghi", lowered)


if __name__ == "__main__":
    unittest.main()
