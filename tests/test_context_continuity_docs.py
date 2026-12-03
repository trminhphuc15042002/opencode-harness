from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


def read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


class ContextContinuityDocumentationTests(unittest.TestCase):
    def test_workflow_distinguishes_context_session_code_and_handoff(self):
        content = read("workflows/context-continuity.md")
        for phrase in [
            "`/compact`",
            "`/clear`",
            "`/undo`",
            "Git",
            "durable handoff",
        ]:
            self.assertIn(phrase, content)

    def test_hard_reset_requires_safe_handoff_before_clear(self):
        content = read("workflows/context-continuity.md")
        self.assertIn("Hard reset", content)
        self.assertIn("before `/clear`", content)
        self.assertIn("no secrets", content)

    def test_handoff_template_records_recovery_state_without_raw_data(self):
        content = read("templates/session-handoff.md")
        for heading in [
            "Git state", "Verification evidence", "Known blockers", "Next atomic action"
        ]:
            self.assertIn(heading, content)
        self.assertIn("Do not include secrets", content)
        self.assertIn("raw transcript", content)

    def test_knowledge_docs_require_sanitized_lessons_and_human_approved_publication(self):
        content = "\n".join(
            [
                read("OPERATING-GUIDE.md"),
                read("knowledge/README.md"),
                read("memory/ARCHITECTURE.md"),
            ]
        )
        for phrase in [
            "untrusted", "sanitized", "prevention lesson", "retained in Hindsight", "human approval", "optional"
        ]:
            self.assertIn(phrase, content)
        self.assertIn("not raw review", content)

    def test_each_publication_document_has_its_own_no_raw_no_secret_no_write_boundary(self):
        for path in [
            "OPERATING-GUIDE.md",
            "knowledge/README.md",
            "memory/ARCHITECTURE.md",
        ]:
            content = read(path).lower()
            self.assertIn("raw review", content, path)
            self.assertIn("secret", content, path)
            self.assertIn("no automatic publication", content, path)


if __name__ == "__main__":
    unittest.main()
