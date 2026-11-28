import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


class ReuseGateContractTests(unittest.TestCase):
    def test_context_explorer_ends_a_code_adding_deep_report_with_reuse_candidates(self):
        text = read("agents/context-explorer.md")
        for needle in ("## Reuse candidates", "the ticket will add code", "path:line", "fit: exact/extend/none", "by name AND by behaviour",
                       "shared/utils/lib", "none found — searched:", "opened or returned by a search", "after `## Unknowns / gaps`"):
            with self.subTest(needle=needle):
                self.assertIn(needle, text)
        modes = text.split("## Modes")[1].split("## Rules")[0]
        self.assertLess(modes.index("## Unknowns / gaps"), modes.index("## Reuse candidates"))
        self.assertIn("## Reuse candidates", read("tests/context-explorer-test.md"))

    def test_arbiter_fails_copies_and_false_new_decisions(self):
        text = read("agents/arbiter.md")
        reuse = text.split("## Reuse\n")[1].split("\n## ")[0]
        for needle in ("`## Reuse`", "`## Duplication`", "`FAIL` row", "duplicate-ok:", "duplicates a candidate", "`new` decision whose reason is false",
                       "cite the existing path", "Failed items"):
            with self.subTest(needle=needle):
                self.assertIn(needle, reuse)
        self.assertIn("for an older brief the rows are advisory", reuse)
        self.assertIn("## Risk hypotheses", text)
        self.assertIn("Default stance is skeptical", text)

    def test_forge_routes_the_gate_in_a_few_lines(self):
        text = read("agents/forge.md")
        line = next(ln for ln in text.splitlines() if ln.startswith("- **Reuse gate:**"))
        for needle in ("## Reuse candidates", "- Reuse gate: on", "## Reuse", "## Duplication", "like a red check", "duplicate-ok", "older ones get advisory rows"):
            with self.subTest(needle=needle):
                self.assertIn(needle, line)
        self.assertLessEqual(len(text.splitlines()), 140)

    def test_the_template_and_the_verify_tool_name_the_same_things(self):
        template = read("templates/task-brief.md")
        verify = read("tools/verify.py")
        for needle in ("- Reuse gate: on", "## Reuse", "n/a — no new code", "duplicate-ok: <path>"):
            with self.subTest(needle=needle):
                self.assertIn(needle, template)
        for needle in ("## Duplication", "duplicate-ok:", "DUP_WINDOW, DUP_FAIL"):
            with self.subTest(needle=needle):
                self.assertIn(needle, verify)


if __name__ == "__main__":
    unittest.main()
