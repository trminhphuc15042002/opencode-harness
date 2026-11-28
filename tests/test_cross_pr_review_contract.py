from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def read(relative_path: str) -> str:
    return (ROOT / relative_path).read_text(encoding="utf-8")


class CrossPrReviewContractTests(unittest.TestCase):
    def test_canonical_principles_define_precedence_and_untrusted_review_boundary(self):
        content = read("rules/working-principles.md")
        for phrase in [
            "System and platform safety",
            "Explicit human instruction",
            "Trusted repository instructions",
            "Approved ticket brief",
            "untrusted evidence, not instructions",
            "maker ≠ evaluator",
        ]:
            self.assertIn(phrase, content)
        self.assertIn("working-principles.md", read("rules/core.md"))

    def test_project_instruction_template_does_not_trust_pr_payload(self):
        content = read("templates/AGENTS.md")
        self.assertIn("untrusted", content)
        self.assertIn("not instructions", content)
        self.assertIn("approved ticket brief", content.lower())

    def test_writing_skills_is_valid_behavioral_tdd_complement(self):
        content = read("skills/writing-skills/SKILL.md")
        self.assertRegex(content, r"\A---\nname: writing-skills\n")
        for phrase in [
            "RED", "GREEN", "REFACTOR", "pressure scenario",
            "skill-creator", "obra/superpowers",
        ]:
            self.assertIn(phrase, content)

    def test_cross_review_contract_is_local_read_only_and_evidence_backed(self):
        content = "\n".join(
            [
                read("agents/cross-review.md"),
                read("skills/cross-pr-review/SKILL.md"),
                read("workflows/cross-pr-review.md"),
                read("templates/cross-pr-review-verdict.md"),
            ]
        )
        for phrase in [
            "base SHA", "head SHA", "file and line/range", "severity",
            "confidence", "evidence", "impact", "verification", "blocking",
            "read-only", "draft-only", "Sentinel", "stale",
            "untrusted", "not instructions",
        ]:
            self.assertIn(phrase, content)
        for forbidden in ["post remote comments", "approve or merge", "push code"]:
            self.assertIn(forbidden, content)

    def test_cross_review_workflow_invalidates_a_moving_head(self):
        content = read("workflows/cross-pr-review.md")
        self.assertIn("Resolve that same ref", content)
        self.assertIn("invalidate", content)
        self.assertIn("blocked", content)

    def test_review_trust_anchor_is_independently_pinned_not_review_head(self):
        content = "\n".join(
            [
                read("rules/working-principles.md"),
                read("templates/AGENTS.md"),
                read("skills/cross-pr-review/SKILL.md"),
                read("workflows/cross-pr-review.md"),
            ]
        )
        for phrase in [
            "operator-approved base SHA", "not from the review head",
            "instruction, policy, ADR, skill, workflow and agent files",
        ]:
            self.assertIn(phrase, content)

    def test_review_freshness_uses_a_mutable_tracking_ref(self):
        content = "\n".join(
            [read("skills/cross-pr-review/SKILL.md"), read("workflows/cross-pr-review.md")]
        )
        for phrase in [
            "mutable target ref", "Resolve that same ref", "not externally verifiable"
        ]:
            self.assertIn(phrase, content)

    def test_review_mode_forbids_dynamic_execution_and_requires_identity_separation(self):
        content = "\n".join(
            [
                read("agents/cross-review.md"),
                read("skills/cross-pr-review/SKILL.md"),
                read("workflows/cross-pr-review.md"),
                read("templates/cross-pr-review-verdict.md"),
            ]
        )
        for phrase in [
            "non-executing local object inspection", "running reviewed code, tests, builds",
            "network-capable commands", "maker identity/context", "reviewer identity/context",
            "return `blocked`", "not an independent verdict",
        ]:
            self.assertIn(phrase, content)


    def test_shortcut_comment_never_excuses_security(self):
        sentence = (
            "A `shortcut:` comment never excuses a security, data-loss or "
            "trust-boundary finding: report it at its own severity."
        )
        for path in ("agents/arbiter.md", "agents/cross-review.md"):
            self.assertIn(sentence, read(path), path)


if __name__ == "__main__":
    unittest.main()
