from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class CrossReviewProfileContractTests(unittest.TestCase):
    def test_role_documents_real_profile_and_invocation(self):
        content = read("agents/cross-review.md")
        for marker in [
            "## Runtime profile",
            "`cross-review`",
            "`hermes -p cross-review`",
            "not a slash command",
            "`cross-pr-review`",
            "configuration-isolated",
            "policy-restricted reviewer",
            "not an OS/process/filesystem sandbox",
            "necessarily sends supplied review content to `openai-codex`",
            "pinned local snapshot",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_operating_guide_lists_profile_and_required_intake(self):
        content = read("OPERATING-GUIDE.md")
        for marker in [
            "`cross-review`",
            "gpt-5.6-sol",
            "openai-codex",
            "base SHA",
            "head SHA",
            "mutable target ref",
            "maker identity/context",
            "reviewer identity/context",
            "read-only",
            "draft-only",
            "không phải slash command",
            "policy-restricted reviewer",
            "không phải technical read-only sandbox",
            "model provider `openai-codex`",
            "CodeGraph/MCP không configured mặc định",
            "mọi non-CLI platform chỉ expose `todo`",
            "python tools/verify_cross_review_profile.py",
            "effective CLI surface",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_skill_preserves_non_executing_and_remote_mutation_boundaries(self):
        content = read("skills/cross-pr-review/SKILL.md")
        for marker in [
            "non-executing local object inspection",
            "Do not execute reviewed content",
            "maker and reviewer identities/contexts differ",
            "mark report `stale`",
            "Do not use this skill to approve/merge",
            "--no-ext-diff",
            "--no-textconv",
            "Do not use pipelines",
            "external executables such as `nl`",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)


if __name__ == "__main__":
    unittest.main()
