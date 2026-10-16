from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class ForgeRuntimeContractTests(unittest.TestCase):
    def test_forge_role_has_adaptive_route_notice_contract(self):
        content = read("agents/forge.md")
        for marker in [
            "## Route notice",
            "Difficulty: <trivial|standard|moderate|hard|critical>",
            "Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>",
            "Worker: <worker (trivial)|worker-low (standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>",
            "No fallback worker",
            "human approval",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_routing_policy_has_short_user_visible_notice_and_no_fallback(self):
        content = read("workflows/routing.md")
        for marker in [
            "## Route notice",
            "Difficulty:",
            "Planning:",
            "Worker:",
            "No automatic or temporary fallback worker",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_fullstack_skill_requires_notice_and_plan_gate(self):
        content = read("skills/forge-fullstack/SKILL.md")
        for marker in [
            "Route notice",
            "human-approved",
            "No fallback worker",
            "brainstorm",
            "xai/grok-4.7",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)

    def test_worker_skill_requires_the_same_one_line_route_notice(self):
        content = read("skills/worker-dispatch/SKILL.md")
        for marker in [
            "Route notice",
            "Difficulty: <trivial|standard|moderate|hard|critical>",
            "Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>",
            "Worker: <worker (trivial)|worker-low (standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>",
            "No fallback worker",
        ]:
            with self.subTest(marker=marker):
                self.assertIn(marker, content)


if __name__ == "__main__":
    unittest.main()
