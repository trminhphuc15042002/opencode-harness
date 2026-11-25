import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forge_gate", ROOT / "tools" / "forge_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

TASK = """# T-1 — demo
## Intent
- AC1: list shows totals

## Mandate
{gate}- Difficulty: {difficulty}
- Files/area (allowed path globs): `src/**`, `tests/**`
- Out of scope: anything not needed by an AC above
- Protected changes allowed: {allow}
- UI: {ui}
{waiver}- Review route: arbiter

## Goal
"""


class ForgeGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"],
                     ["config", "core.autocrlf", "false"]):
            self.git(*args)
        self.write("src/app.py", "x = 1\n")
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        path = Path(self.repo, rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def task(self, allow="none", ui="no", waiver="", gate="", difficulty="standard"):
        self.write(".forge/task.md", TASK.format(allow=allow, ui=ui, waiver=waiver, gate=gate, difficulty=difficulty))
        Path(self.repo, ".git", "info", "exclude").write_text(".forge/\n", encoding="utf-8")

    def rules(self, head="HEAD", **kw):
        return sorted({f[0] for f in gate.run(self.repo, self.base, head, **kw)})

    def v2(self, **kw):
        self.task(gate="- Gate: v2\n", **kw)

    def verdict(self, sha, word="approve", name="arbiter", encoding="utf-8"):
        Path(self.repo, ".forge", f"{name}.md").write_text(f"Verdict: {word}\nSHA: {sha}\n", encoding=encoding)

    def test_missing_task_fails_closed(self):
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(self.rules(), ["no-task"])

    def test_mandate_without_files_area_fails(self):
        self.write(".forge/task.md", "## Mandate\n- Difficulty: trivial\n- Out of scope: x\n")
        Path(self.repo, ".git", "info", "exclude").write_text(".forge/\n", encoding="utf-8")
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertIn("no-scope", self.rules())

    def test_in_scope_change_passes(self):
        self.task()
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(self.rules(), [])

    def test_path_outside_files_area_is_out_of_scope(self):
        self.task()
        self.write("lib/extra.py", "y = 1\n")
        self.commit("drive-by")
        self.assertEqual(self.rules(), ["out-of-scope"])

    def test_sensitive_paths_need_explicit_allowance(self):
        self.task()
        self.write("src/db/migrations/0001_add.sql", "create table a();\n")
        self.write("src/Dockerfile", "FROM node\n")
        self.write("src/compose.yaml", "services: {}\n")
        self.write("src/docs/adr/ADR-002.md", "# adr\n")
        self.commit("infra")
        found = [f for f in gate.run(self.repo, self.base, "HEAD") if f[0] == "sensitive-path"]
        self.assertEqual(len({f[1] for f in found}), 4)

    def test_allowed_sensitive_path_passes(self):
        self.task(allow="src/db/migrations/0001_add.sql")
        self.write("src/db/migrations/0001_add.sql", "create table a();\n")
        self.commit("migration")
        self.assertEqual(self.rules(), [])

    def test_ui_change_without_ui_qa_is_blocked(self):
        self.task()
        self.write("src/page.tsx", "export default 1\n")
        self.commit("ui")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_ui_qa_pass_at_head_passes(self):
        self.task(ui="yes — Figma: file nodes 1:2")
        self.write("src/page.tsx", "export default 1\n")
        head = self.commit("ui")
        self.write(".forge/ui-qa.md", f"Verdict: pass\nSHA: {head}\n")
        self.assertEqual(self.rules(), [])

    def test_ui_qa_on_older_sha_is_stale(self):
        self.task()
        self.write("src/page.tsx", "export default 1\n")
        old = self.commit("ui")
        self.write(".forge/ui-qa.md", f"Verdict: pass\nSHA: {old[:8]}\n")
        self.write("src/page.tsx", "export default 2\n")
        self.commit("ui fix")
        self.assertEqual(self.rules(), ["ui-qa-stale"])

    def test_ui_qa_fail_verdict_blocks(self):
        self.task()
        self.write("src/page.tsx", "export default 1\n")
        head = self.commit("ui")
        self.write(".forge/ui-qa.md", f"Verdict: fail\nSHA: {head}\n")
        self.assertEqual(self.rules(), ["ui-qa-not-pass"])

    def test_declared_ui_needs_ui_qa_even_without_ui_files(self):
        self.task(ui="yes — Figma: file nodes 1:2")
        self.write("src/app.py", "x = 2\n")
        self.commit("logic for a UI ticket")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_human_waiver_skips_ui_gate(self):
        self.task(waiver="- UI gate waived: all — anh Phúc 2026-11-20 text-only change\n")
        self.write("src/page.tsx", "export default 1\n")
        self.commit("ui")
        self.assertEqual(self.rules(), [])

    def test_ui_test_files_do_not_trigger_ui_gate(self):
        self.task()
        self.write("tests/page.test.tsx", "it('x', () => {})\n")
        self.commit("test only")
        self.assertEqual(self.rules(), [])

    def test_ui_without_figma_still_needs_ui_qa(self):
        self.task(ui="yes — no Figma: ref.png")
        self.write("src/ui/theme.ts", "export const c = 1\n")
        self.commit("theme")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_any_ui_value_other_than_no_counts_as_ui(self):
        self.task(ui="no Figma: ref.png")
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_missing_ui_line_fails_closed(self):
        self.write(".forge/task.md", "## Mandate\n- Files/area (allowed path globs): src/**\n")
        Path(self.repo, ".git", "info", "exclude").write_text(".forge/\n", encoding="utf-8")
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertIn("no-ui-line", self.rules())

    def test_similar_label_does_not_shadow_the_ui_line(self):
        self.task(ui="yes — Figma: file nodes 1:2")
        task = Path(self.repo, ".forge/task.md")
        task.write_text(task.read_text(encoding="utf-8").replace("- UI: yes", "- UI/UX notes: no\n- UI: yes"), encoding="utf-8")
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_style_config_files_trigger_ui_gate(self):
        self.task()
        self.write("src/tailwind.config.ts", "export default {}\n")
        self.commit("tokens")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_brace_glob_is_rejected_with_a_clear_rule(self):
        self.task()
        task = Path(self.repo, ".forge/task.md")
        task.write_text(task.read_text(encoding="utf-8").replace("`src/**`, `tests/**`", "src/{a,b}/**"), encoding="utf-8")
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertIn("bad-scope", self.rules())

    def test_more_migration_and_container_paths_are_sensitive(self):
        self.task()
        self.write("src/alembic/versions/001_add.py", "x = 1\n")
        self.write("src/my dir/Containerfile", "FROM x\n")
        self.commit("infra")
        found = [f for f in gate.run(self.repo, self.base, "HEAD") if f[0] == "sensitive-path"]
        self.assertEqual(len(found), 2)

    def test_moved_baseline_branch_uses_merge_base(self):
        self.task()
        self.git("branch", "-M", "main")
        self.git("checkout", "-q", "-b", "ticket")
        self.write("src/app.py", "x = 2\n")
        self.commit("ticket work")
        self.git("checkout", "-q", "main")
        self.write("Dockerfile", "FROM node\n")
        self.commit("someone else's infra on main")
        self.git("checkout", "-q", "ticket")
        self.assertEqual(sorted({f[0] for f in gate.run(self.repo, "main", "HEAD")}), [])

    # --- waivers (NACC-73: a partial waiver switched the whole UI gate off)
    def test_partial_waiver_in_the_old_form_keeps_the_gate_on(self):
        self.task(ui="yes — Figma: file nodes 1:2", waiver="- UI gate waived: anh Phuc 2026-11-25 chi cho (1) lech Figma o Field dung "
                  "chung; (2) muc (h). KHONG mien chu placeholder\n")
        self.write("src/page.tsx", "export default 1\n")
        old = self.commit("ui")
        self.verdict(old, "pass", "ui-qa")
        self.write("src/page.tsx", "export default 2 // comment\n")
        self.commit("after ui-qa")
        self.assertEqual(self.rules(), ["ui-qa-stale", "waiver-format"])

    def test_item_waiver_keeps_the_gate_on(self):
        self.task(ui="yes — Figma: file nodes 1:2", waiver="- UI items waived: anh Phúc 2026-11-25 màu dòng phụ, ticket sau\n")
        self.write("src/page.tsx", "export default 1\n")
        self.commit("ui")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_waivers_without_a_date_or_with_template_placeholders_are_refused(self):
        for line in ("- UI gate waived: all — anh Phúc no date", "- UI gate waived: all — <who> <YYYY-MM-DD> <reason>",
                     "- UI gate waived: all 2026-11-25", "- UI gate waived:", "- UI items waived: placeholder",
                     "- Delta accepted: anh Phúc 2026-11-25 because"):
            with self.subTest(line=line):
                self.task(ui="yes", waiver=line + "\n")
                self.assertIn("waiver-format", self.rules())
                self.assertIn("ui-qa-missing", self.rules())

    def test_waiver_outside_the_mandate_does_not_count(self):
        self.task(ui="yes")
        path = Path(self.repo, ".forge/task.md")
        path.write_text(path.read_text(encoding="utf-8") + "- UI gate waived: all — anh Phúc 2026-11-25 x\n", encoding="utf-8")
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    # --- arbiter verdict
    def change(self, text="x = 2\n", path="src/app.py"):
        self.write(path, text)
        return self.commit("change")

    def test_arbiter_verdict_is_needed_for_gate_v2_only(self):
        self.change()
        self.task()
        self.assertEqual(self.rules(), [])
        self.v2()
        self.assertEqual(self.rules(), ["arbiter-missing"])

    def test_arbiter_approve_at_head_passes(self):
        self.v2()
        self.verdict(self.change())
        self.assertEqual(self.rules(), [])

    def test_arbiter_verdict_must_be_exactly_approve(self):
        self.v2()
        head = self.change()
        for word in ("request changes", "blocked", "approve with nits", "**approve**", ""):
            with self.subTest(word=word):
                self.verdict(head, word)
                self.assertEqual(self.rules(), ["arbiter-not-approve"])

    def test_code_after_approval_is_stale_even_a_comment(self):
        self.v2()
        self.verdict(self.change())
        self.change("x = 2  # note\n")
        self.assertEqual(self.rules(), ["arbiter-stale"])

    def test_docs_after_approval_pass_but_other_markdown_does_not(self):
        self.v2()
        task = Path(self.repo, ".forge/task.md")
        task.write_text(task.read_text(encoding="utf-8").replace("`src/**`", "`**`"), encoding="utf-8")
        self.verdict(self.change())
        self.change("# tc\n", "docs/test-cases.md")
        self.change("# tc\n", "docs/deep/x.md")
        self.change("# r\n", "README.md")
        self.assertEqual(self.rules(), [])
        for path in ("AGENTS.md", "agents/forge.md", "src/skills/x/SKILL.md", "src/docs.md"):
            with self.subTest(path=path):
                self.change("# behaviour\n", path)
                self.assertEqual(self.rules(), ["arbiter-stale"])
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_code_renamed_into_docs_is_stale(self):
        self.v2()
        self.verdict(self.change())
        self.write("docs/x.md", "")
        self.git("rm", "-q", "src/app.py")
        self.commit("remove code")
        self.assertIn("arbiter-stale", self.rules())

    def test_tests_after_review_are_fine_for_ui_qa_but_not_for_arbiter(self):
        self.v2(ui="yes")
        head = self.change("export default 1\n", "src/page.tsx")
        self.verdict(head)
        self.verdict(head, "pass", "ui-qa")
        self.change("it('x', () => { expect(1).toBe(1) })\n", "tests/page.test.tsx")
        self.assertEqual(self.rules(), ["arbiter-stale"])

    def test_verdict_from_a_rebased_or_unknown_commit_is_stale(self):
        self.v2()
        old = self.change()
        self.git("commit", "-q", "--amend", "-m", "rebased")
        for sha in (old, "0" * 40, "abc1234"):
            with self.subTest(sha=sha):
                self.verdict(sha)
                self.assertEqual(self.rules(), ["arbiter-stale"])

    def test_verdict_without_sha_is_stale(self):
        self.v2()
        self.change()
        self.write(".forge/arbiter.md", "Verdict: approve\n")
        self.assertEqual(self.rules(), ["arbiter-stale"])

    def test_human_accepted_delta_counts_for_that_head_only_and_never_replaces_a_verdict(self):
        self.change()
        reviewed = self.git("rev-parse", "HEAD")
        head = self.change("x = 3\n")
        line = f"- Delta accepted: anh Phúc 2026-11-25 {head[:10]} chỉ sửa comment\n"
        self.v2(waiver=line)
        self.assertEqual(self.rules(), ["arbiter-missing"])
        self.verdict(reviewed, "request changes")
        self.assertEqual(self.rules(), ["arbiter-not-approve"])
        self.verdict(reviewed)
        self.assertEqual(self.rules(), [])
        self.change("x = 4\n")
        self.assertEqual(self.rules(), ["arbiter-stale"])

    def test_trivial_needs_no_arbiter_for_one_plain_file_only(self):
        self.v2(difficulty="trivial")
        self.change()
        self.assertEqual(self.rules(), [])
        self.change("y = 1\n", "src/other.py")
        self.assertEqual(self.rules(), ["arbiter-missing"])

    def test_trivial_rename_or_sensitive_file_needs_arbiter(self):
        self.v2(difficulty="trivial", allow="src/db/migrations/0001_add.sql")
        self.change("create table a();\n", "src/db/migrations/0001_add.sql")
        self.assertEqual(self.rules(), ["arbiter-missing"])
        self.git("reset", "-q", "--hard", self.base)
        self.git("mv", "src/app.py", "src/app2.py")
        self.commit("rename")
        self.assertEqual(self.rules(), ["arbiter-missing"])

    def test_unfilled_difficulty_is_not_trivial(self):
        self.v2(difficulty="trivial|standard|moderate|hard|critical")
        self.change()
        self.assertEqual(self.rules(), ["arbiter-missing"])

    def test_unknown_gate_version_is_a_finding(self):
        self.task(gate="- Gate: v3\n")
        self.change()
        self.assertEqual(self.rules(), ["arbiter-missing", "bad-gate"])

    def test_verdict_files_with_a_bom_are_read(self):
        self.v2()
        head = self.change()
        for encoding in ("utf-8-sig", "utf-16"):
            with self.subTest(encoding=encoding):
                self.verdict(head, encoding=encoding)
                self.assertEqual(self.rules(), [])

    def test_task_file_with_a_bom_is_read(self):
        self.task()
        path = Path(self.repo, ".forge/task.md")
        path.write_text(path.read_text(encoding="utf-8"), encoding="utf-16")
        self.change()
        self.assertEqual(self.rules(), [])

    def test_pre_review_skips_verdicts_only_and_prints_no_push_permission(self):
        self.v2(ui="yes")
        self.change("export default 1\n", "src/page.tsx")
        self.assertEqual(self.rules(pre_review=True), [])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gate.main(["--repo", self.repo, "--pre-review", self.base, "HEAD"])
        self.assertEqual((code, out.getvalue().split()), (0, ["FORGE_GATE_PRE_REVIEW_PASS"]))
        self.change("y = 1\n", "lib/extra.py")
        self.assertEqual(self.rules(pre_review=True), ["out-of-scope"])

    def test_template_brief_is_gate_v2_and_has_no_active_waiver(self):
        task = gate.parse_task((ROOT / "templates" / "task-brief.md").read_text(encoding="utf-8"))
        self.assertEqual((task["gate"], task["ui_waived"], task["bad_waivers"], task["deltas"]), ("v2", False, [], []))

    def test_cli_exit_codes(self):
        self.task()
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(gate.main(["--repo", self.repo, self.base, "HEAD"]), 0)
        self.write("lib/extra.py", "y = 1\n")
        self.commit("drive-by")
        self.assertEqual(gate.main(["--repo", self.repo, self.base, "HEAD"]), 1)
        self.assertEqual(gate.main(["--repo", self.repo, "nope", "HEAD"]), 2)


if __name__ == "__main__":
    unittest.main()
