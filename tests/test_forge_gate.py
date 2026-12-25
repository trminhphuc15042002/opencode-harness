import contextlib
import datetime
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


class LastLegacyDay(datetime.date):
    """The last day a brief without a Gate line is accepted; the tests must not depend on the real clock."""

    @classmethod
    def today(cls):
        return cls(2026, 12, 10)


class ForgeGateTests(unittest.TestCase):
    def setUp(self):
        clock = mock.patch.object(gate.datetime, "date", LastLegacyDay)
        clock.start()
        self.addCleanup(clock.stop)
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
        self.change()
        self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_partial_waiver_in_the_new_syntax_keeps_the_gate_on(self):
        for value in ("all — trừ placeholder — Phúc 2026-11-25 lý do", "all — trừ placeholder Phúc 2026-11-25 lý do",
                      "all — but not placeholder, Phuc 2026-11-25 ok", "all — items 1,2 only; Phuc 2026-11-25 rest stays",
                      "all - not waived, Phuc 2026-11-25 refused", "all — Phúc 2026-11-25 chỉ cho màu", "all — Phúc 2026-11-25 except F5",
                      "all — Phúc 2026-11-25 KHÔNG MIỄN placeholder", "all — anh Phuc 2026-11-26 tru man B", "all — Phúc 2026-11-26 chỉ màn login",
                      "all — anh Phuc 2026-11-26 chi ap dung S1", "all — Phúc 2026-11-26 only the header", "all — Phúc 2026-11-26 không bao gồm A"):
            with self.subTest(value=value):
                self.task(ui="yes", waiver=f"- UI gate waived: {value}\n")
                self.assertTrue({"waiver-format", "ui-qa-missing"} <= set(self.rules()))

    def test_full_waivers_people_really_write_still_work(self):
        self.change("export default 1\n", "src/page.tsx")
        for value in ("all — anh Phúc 2026-11-20 diff chỉ gồm test và gom code",
                      "all — anh Phúc 2026-11-23 sửa nhãn tài khoản chi phí, không đổi giao diện", "all — Phúc 2026-11-26 sửa địa chỉ",
                      "all — Phúc 2026-11-26 no UI change, backend only", "all — chị Lan 2026-11-20 text-only change", "all - Phuc 2026-11-20 no design yet", "ALL – Trần Minh Phúc 2026-11-20 x"):
            with self.subTest(value=value):
                self.task(ui="yes", waiver=f"- UI gate waived: {value}\n")
                self.assertEqual(self.rules(), [])

    def test_the_finding_names_the_word_that_made_a_waiver_partial(self):
        self.task(ui="yes", waiver="- UI gate waived: all — Phúc 2026-11-25 chỉ màn login\n")
        text = [f[3] for f in gate.run(self.repo, self.base, "HEAD") if f[0] == "waiver-format"]
        self.assertIn("partial because of 'chi man'", text[0])

    def test_all_and_items_together_is_a_contradiction(self):
        self.task(ui="yes", waiver="- UI gate waived: all — Phúc 2026-11-25 x\n- UI items waived: Phúc 2026-11-25 màu\n")
        self.assertTrue({"waiver-format", "ui-qa-missing"} <= set(self.rules()))

    def test_permission_inside_a_comment_or_code_fence_grants_nothing(self):
        head = self.change()
        for wrap in ("<!--\n{}\n-->\n", "```text\n{}\n```\n", "~~~\n{}\n~~~\n", "<!-- draft\n{}\n-->\n"):
            with self.subTest(wrap=wrap):
                lines = f"- UI gate waived: all — Phúc 2026-11-25 x\n- Delta accepted: Phúc 2026-11-25 {head} x"
                self.task(ui="yes", waiver=wrap.format(lines))
                self.assertEqual(self.rules(), ["ui-qa-missing"])

    def test_an_unclosed_comment_hides_the_rest(self):
        self.change()
        self.task(waiver="<!-- \n- UI gate waived: all — Phúc 2026-11-25 x\n")
        self.assertEqual(self.rules(), [])
        self.task(ui="yes <!--")
        self.assertIn("ui-qa-missing", self.rules())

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

    # --- recorded checks
    def with_check(self):
        self.write("scripts/check.sh", "echo ok\n")
        self.base = self.commit("check")

    def checks(self, sha, word="PASS", more=""):
        Path(self.repo, ".forge", "checks.md").write_text(f"Verdict: {word}\nSHA: {sha}\nBaseline: {self.base}\n{more}", encoding="utf-8")

    def test_checks_are_needed_when_the_project_has_one_and_the_brief_is_v2(self):
        self.with_check()
        self.task()
        head = self.change()
        self.assertEqual(self.rules(), [])
        self.v2()
        self.verdict(head)
        self.assertEqual(self.rules(), ["checks-missing"])
        for word in ("FAIL", "PASSED", "pass", ""):
            with self.subTest(word=word):
                self.checks(head, word)
                self.assertEqual(self.rules(), ["checks-failed"])
        self.checks(head, more="````text\nVerdict: FAIL\nVerdict: PASS\n````\n")
        self.assertEqual(self.rules(), [])

    def test_checks_of_an_older_commit_are_stale_unless_only_docs_changed(self):
        self.with_check()
        self.v2()
        Path(self.repo, ".forge/task.md").write_text(Path(self.repo, ".forge/task.md").read_text(encoding="utf-8").replace("`src/**`", "`**`"), encoding="utf-8")
        old = self.change()
        self.checks(old)
        self.change("# tc\n", "docs/tc.md")
        self.verdict(self.git("rev-parse", "HEAD"))
        self.assertEqual(self.rules(), [])
        self.verdict(self.change("x = 9\n"))
        self.assertEqual(self.rules(), ["checks-stale"])
        self.checks("abc1234")
        self.assertEqual(self.rules(), ["checks-stale"])

    def test_checks_run_with_head_as_their_own_baseline_do_not_count(self):
        self.with_check()
        self.v2()
        head = self.change()
        self.verdict(head)
        Path(self.repo, ".forge", "checks.md").write_text(f"Verdict: PASS\nSHA: {head}\nBaseline: {head}\n", encoding="utf-8")
        self.assertEqual(self.rules(), ["checks-failed"])

    def test_no_checks_for_trivial_docs_only_pre_review_or_a_project_without_one(self):
        self.v2()
        self.verdict(self.change())
        self.assertEqual(self.rules(), [])
        self.git("reset", "-q", "--hard", self.base)
        self.with_check()
        self.v2(difficulty="trivial")
        self.change()
        self.assertEqual(self.rules(), [])
        self.v2()
        self.assertEqual(self.rules(pre_review=True), [])
        self.git("reset", "-q", "--hard", self.base)
        Path(self.repo, ".forge/task.md").write_text(Path(self.repo, ".forge/task.md").read_text(encoding="utf-8").replace("`src/**`", "`**`"), encoding="utf-8")
        self.change("# a\n", "docs/a.md")
        self.verdict(self.change("# b\n", "docs/b.md"))
        self.assertEqual(self.rules(), [])

    def test_accepted_delta_covers_the_checks_too_but_not_a_failure(self):
        self.with_check()
        old = self.change()
        head = self.change("x = 3\n")
        self.v2(waiver=f"- Delta accepted: anh Phúc 2026-11-25 {head} chỉ sửa comment\n")
        self.verdict(old)
        self.checks(old)
        self.assertEqual(self.rules(), [])
        self.checks(old, "FAIL")
        self.assertEqual(self.rules(), ["checks-failed"])

    def test_harness_owned_check_counts(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(gate, "CHECKS_DIR", Path(tmp)):
            self.v2()
            self.verdict(self.change())
            self.assertEqual(self.rules(), [])
            Path(tmp, f"{Path(self.repo).name.lower()}.sh").write_text("true\n", encoding="utf-8")
            self.assertEqual(self.rules(), ["checks-missing"])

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

    def test_a_malformed_gate_line_is_a_finding_and_still_needs_arbiter(self):
        self.change()
        for line in ("- Gate: v3", "- **Gate:** v2", "- **Gate**: v2", "- gate: v2", "* Gate: v2", "  - Gate: v2", "- Gate : v2", "-  Gate: v2",
                     "Gate: v2", "- Gate v2", "- Gate = v2", "1. Gate: v2", "- [x] Gate: v2", "- Gates: v2", "| Gate: v2 |", "- 'Gate: v2'", "<!-- - Gate: v2 -->",
                     "<!--\n- Gate: v2\n-->", "```\n- Gate: v2\n```", "- Gate:", "- Gate:\n- Gate: v2", "- Gate: v2\n- Gate: v2"):
            with self.subTest(line=line):
                self.task(gate=line + "\n")
                self.assertEqual(self.rules(), ["arbiter-missing", "bad-gate"])

    def test_a_quoted_template_or_heading_before_the_gate_line_does_not_hide_it(self):
        self.change()
        body = "- Files/area (allowed path globs): src/**\n- UI: no\n- Gate: v2\n"
        for text in ("# T\n## Context\n```\n## Mandate\n- Files/area: x\n```\n## Mandate\n" + body + "## AC\n",
                     "# T\n## Mandate\n```\n## out\n```\n" + body, "# T\n## Mandate\n<!--\n## old\n-->\n" + body,
                     "# T\n## Intent\n````md\n## Mandate\n- UI: no\n````\n## Mandate\n" + body,
                     "# T\n## Mandate\n" + body.replace("- Gate: v2\n", "") + "```\n## x\n```\n```\n- Gate: v2\n```\n"):
            with self.subTest(text=text):
                self.write(".forge/task.md", text)
                Path(self.repo, ".git", "info", "exclude").write_text(".forge/\n", encoding="utf-8")
                self.assertIn("arbiter-missing", self.rules())

    def test_words_about_gates_elsewhere_do_not_matter(self):
        self.change()
        self.task(waiver="- Review route: gate checks\n")
        path = Path(self.repo, ".forge/task.md")
        path.write_text(path.read_text(encoding="utf-8") + "## Notes\n- Gate checks run in CI\nThe gate: see above\n", encoding="utf-8")
        self.assertEqual(self.rules(), [])

    def test_a_gate_line_with_a_hint_is_a_gate_line(self):
        self.change()
        self.task(gate="- Gate (required): v2\n")
        self.assertEqual(self.rules(), ["arbiter-missing"])
        for line in ("- Gate (v2)", "- Gate - v2", "- Gate → v2", "- Gate (required) v2"):
            with self.subTest(line=line):
                self.task(gate=line + "\n")
                self.assertIn("bad-gate", self.rules())

    def test_many_blank_or_dashed_lines_are_read_quickly(self):
        import time
        start = time.monotonic()
        gate.parse_task("# T\n" + "\n" * 20000 + "-" * 4000 + "\n## Mandate\n- UI: no\n")
        self.assertLess(time.monotonic() - start, 5)

    def test_the_ui_gate_line_is_not_a_gate_line(self):
        self.change()
        self.task(waiver="- UI gate waived: all — anh Phúc 2026-11-20 x\n")
        self.assertEqual(self.rules(), [])

    def test_briefs_without_a_gate_line_stop_working_after_the_date(self):
        self.change()
        self.task()

        class Later(datetime.date):
            @classmethod
            def today(cls):
                return cls(2026, 12, 11)

        self.assertEqual(self.rules(), [])
        with mock.patch.object(gate.datetime, "date", Later):
            self.assertEqual(self.rules(), ["arbiter-missing", "no-gate"])

    # --- baseline
    def test_empty_diff_is_never_a_pass_but_is_fine_before_review(self):
        self.task()
        head = self.change()
        for base in (head, "HEAD"):
            with self.subTest(base=base):
                self.assertEqual(sorted({f[0] for f in gate.run(self.repo, base, "HEAD")}), ["empty-diff"])
        self.assertEqual(gate.run(self.repo, head, "HEAD", pre_review=True), [])

    def test_baseline_inside_the_ticket_is_refused_unless_the_brief_names_it(self):
        self.git("branch", "-M", "main")
        self.git("checkout", "-q", "-b", "ticket")
        self.task()
        inside = self.change()
        self.change("x = 3\n")
        self.assertEqual(sorted({f[0] for f in gate.run(self.repo, inside, "HEAD")}), ["bad-baseline"])
        self.assertEqual(gate.run(self.repo, inside, "HEAD", pre_review=True), [])
        self.assertEqual(gate.run(self.repo, "main", "HEAD"), [])
        path = Path(self.repo, ".forge/task.md")
        path.write_text(path.read_text(encoding="utf-8").replace("# T-1 — demo\n", f"# T-1 — demo\n- Base: feature/x {inside[:9]}\n"), encoding="utf-8")
        self.assertEqual(gate.run(self.repo, inside, "HEAD"), [])

    def test_a_branch_below_a_target_name_is_not_the_target(self):
        self.git("branch", "-M", "main")
        for ref in ("refs/heads/dev/T1", "refs/remotes/origin/develop/T1", "refs/heads/master/x"):
            with self.subTest(ref=ref):
                self.git("checkout", "-q", "--detach", self.base)
                self.task()
                inside = self.change()
                self.change("x = 3\n")
                self.git("update-ref", ref, "HEAD")
                self.assertEqual(sorted({f[0] for f in gate.run(self.repo, inside, "HEAD")}), ["bad-baseline"])
                self.git("update-ref", "-d", ref)

    def test_a_dev_branch_is_a_target_too(self):
        self.git("branch", "-M", "dev")
        self.git("checkout", "-q", "-b", "ticket")
        self.task()
        self.change()
        self.assertEqual(gate.run(self.repo, "dev", "HEAD"), [])

    # --- verdict file contract
    def test_a_file_with_two_verdicts_is_never_an_approval(self):
        self.v2()
        head = self.change()
        for text in (f"Verdict: approve\nSHA: {head}\n\nVerdict: request changes\nSHA: {head}\n",
                     f"Verdict: approve\nSHA: {head}\n## Verdict: blocked\n", f"Verdict: approve\nSHA: {head}\n- **Verdict:** request changes\n",
                     f"Verdict: approve\nSHA: {head}\nFinal verdict: request changes\n", f"Verdict: approve\nSHA: {head}\n## Verdict\n\n**request changes**\n",
                     f"Verdict: approve\nSHA: {head}\n1. Verdict: blocked\n", f"Verdict: approve\nSHA: {head}\n| Verdict: blocked |\n",
                     f"Verdict: approve\nSHA: {head}\n# Disposition: `request changes`\n",
                     f"Verdict: approve\nSHA: {head}\n## Verdict — request changes\n", f"Verdict: approve\nSHA: {head}\nVerdict: not approved\n",
                     f"Verdict: approve\nSHA: {head}\n## Round 2 verdict: blocked\n", f"Verdict: approve\nSHA: {head}\nVerdict: approve with conditions\n",
                     f"Verdict: approve\nSHA: {head}\n## Verdict\nrequest changes: F1\n"):
            with self.subTest(text=text):
                self.write(".forge/arbiter.md", text)
                self.assertEqual(self.rules(), ["arbiter-conflict"])
        self.write(".forge/arbiter.md", f"Verdict: approve\nSHA: {head}\nThe verdict of round 1 was: request changes\n**Verdict: approve**\n"
                   "# Verdict: **approve**, SHA `x`\nVerdict vẫn giữ như vòng trước\n## Verdict file\nrequest changes went to round 1\n"
                   "## Verdict\nBlocked items: none\n")
        self.assertEqual(self.rules(), [])

    def test_verdict_and_sha_must_be_the_first_two_lines(self):
        self.v2()
        head = self.change()
        for text in (f"**Verdict:** request changes\nSHA: {head}\nVerdict: approve\n", f"# Report\nVerdict: approve\nSHA: {head}\n",
                     f"SHA: {head}\nVerdict: approve\n", "", f"Verdict: approve\nReviewed\nSHA: {head}\n"):
            with self.subTest(text=text):
                self.write(".forge/arbiter.md", text)
                self.assertNotEqual(self.rules(), [])

    def test_prompt_files_under_docs_are_not_documentation(self):
        self.v2()
        task = Path(self.repo, ".forge/task.md")
        task.write_text(task.read_text(encoding="utf-8").replace("`src/**`", "`**`"), encoding="utf-8")
        self.verdict(self.change())
        for path in ("docs/CLAUDE.md", "docs/x/AGENTS.md", "docs/SKILL.md", "docs/.cursor/rules/a.md", "docs/adr/ADR-1.md", "docs/a.mdx"):
            with self.subTest(path=path):
                self.change("# x\n", path)
                self.assertIn("arbiter-stale", self.rules())
                self.git("reset", "-q", "--hard", "HEAD~1")

    def test_code_moved_into_docs_is_stale_through_its_old_path(self):
        self.v2()
        self.write("src/note.md", "same text that git sees as a rename\n" * 5)
        self.verdict(self.commit("note"))
        Path(self.repo, "docs").mkdir()
        self.git("mv", "src/note.md", "docs/note.md")
        self.commit("move")
        self.assertIn("arbiter-stale", self.rules())

    def test_a_screen_in_a_folder_called_spec_is_not_a_test(self):
        self.task()
        self.change("export default 1\n", "src/spec/Button.tsx")
        self.assertEqual(self.rules(), ["ui-qa-missing"])
        head = self.git("rev-parse", "HEAD")
        self.verdict(head, "pass", "ui-qa")
        self.change("export default 2\n", "src/spec/Other.tsx")
        self.assertEqual(self.rules(), ["ui-qa-stale"])
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.change("it('x', () => { expect(1).toBe(1) })\n", "src/spec/Other.test.tsx")
        self.assertEqual(self.rules(), [])

    def test_options_cannot_be_abbreviated(self):
        self.v2()
        self.change()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            gate.main(["--repo", self.repo, "--pre", self.base, "HEAD"])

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
        self.assertEqual((code, out.getvalue().split()), (3, ["FORGE_GATE_PRE_REVIEW_PASS"]))
        self.change("y = 1\n", "lib/extra.py")
        self.assertEqual(self.rules(pre_review=True), ["out-of-scope"])

    def test_template_brief_is_gate_v2_and_has_no_active_waiver(self):
        task = gate.parse_task((ROOT / "templates" / "task-brief.md").read_text(encoding="utf-8"))
        self.assertEqual((task["gate"], task["ui_waived"], task["bad_waivers"], task["deltas"]), (["v2"], False, [], []))

    def test_cli_exit_codes(self):
        self.task()
        self.write("src/app.py", "x = 2\n")
        self.commit("change")
        self.assertEqual(gate.main(["--repo", self.repo, self.base, "HEAD"]), 0)
        self.write("lib/extra.py", "y = 1\n")
        self.commit("drive-by")
        self.assertEqual(gate.main(["--repo", self.repo, self.base, "HEAD"]), 1)
        self.assertEqual(gate.main(["--repo", self.repo, "nope", "HEAD"]), 2)

    def test_brief_without_a_sentinel_line_is_not_checked_for_it(self):
        self.v2()
        self.verdict(self.change())
        self.assertEqual(self.rules(), [])

    def test_sentinel_no_turns_the_security_gate_off(self):
        for line in ("- Sentinel: no\n", "- Sentinel: `no`\n", "- Sentinel:   No  \n"):
            with self.subTest(line=line):
                self.v2(waiver=line)
                self.verdict(self.git("rev-parse", "HEAD"))
                self.assertNotIn("sentinel-missing", self.rules())

    def test_declared_sentinel_needs_an_approve_covering_head(self):
        self.v2(waiver="- Sentinel: yes — auth\n")
        head = self.change()
        self.verdict(head)
        self.assertEqual(self.rules(), ["sentinel-missing"])
        for word in ("request changes", "blocked", "accepted risk", "approve with notes", ""):
            with self.subTest(word=word):
                self.verdict(head, word, name="sentinel")
                self.assertEqual(self.rules(), ["sentinel-not-approve"])
        self.verdict(head, name="sentinel")
        self.assertEqual(self.rules(), [])
        self.write("src/app.py", "x = 3\n")
        newer = self.commit("code after the security review")
        self.verdict(newer)
        self.assertEqual(self.rules(), ["sentinel-stale"])
        self.write("tests/test_app.py", "def test_x():\n    assert True\n")
        self.verdict(self.commit("tests after the security review"))
        self.assertEqual(self.rules(), ["sentinel-stale"])

    def test_only_an_exact_no_turns_the_security_gate_off(self):
        for value in ("", "yes", "none", "n/a", "no auth code here", "no — docs only", "no (checked)", "not needed"):
            with self.subTest(value=value):
                self.v2(waiver=f"- Sentinel: {value}\n")
                self.verdict(self.git("rev-parse", "HEAD"))
                self.assertIn("sentinel-missing", self.rules())

    def test_accepted_risk_passes_only_with_the_humans_line(self):
        self.v2(waiver="- Sentinel: yes — secrets\n")
        head = self.change()
        self.verdict(head)
        self.verdict(head, "accepted risk", name="sentinel")
        self.assertEqual(self.rules(), ["sentinel-not-approve"])
        self.v2(waiver="- Sentinel: yes — secrets\n- Sentinel risk accepted: anh Phúc 2026-12-03 key rotation is tracked\n")
        self.assertEqual(self.rules(), [])
        Path(self.repo, ".forge", "sentinel.md").unlink()
        self.assertEqual(self.rules(), [])

    def test_malformed_risk_acceptance_is_refused_and_keeps_the_gate_on(self):
        for line in ("ok", "<who> <YYYY-MM-DD> <reason>", "anh Phúc accepted", "2026-12-03 no name", "anh Phúc 2026-12-03"):
            with self.subTest(line=line):
                self.v2(waiver=f"- Sentinel: yes — auth\n- Sentinel risk accepted: {line}\n")
                self.verdict(self.git("rev-parse", "HEAD"))
                rules = self.rules()
                self.assertIn("waiver-format", rules)
                self.assertIn("sentinel-missing", rules)

    def test_one_good_acceptance_does_not_cover_a_malformed_one(self):
        self.v2(waiver="- Sentinel: yes — auth\n- Sentinel risk accepted: anh Phúc 2026-12-03 tracked\n- Sentinel risk accepted: ok\n")
        self.verdict(self.change())
        self.assertEqual(self.rules(), ["sentinel-missing", "waiver-format"])

    def test_risk_acceptance_outside_the_mandate_or_in_a_comment_does_not_count(self):
        self.v2(waiver="- Sentinel: yes — auth\n<!-- - Sentinel risk accepted: anh Phúc 2026-12-03 tracked -->\n")
        path = Path(self.repo, ".forge/task.md")
        path.write_text(path.read_text(encoding="utf-8") + "- Sentinel risk accepted: anh Phúc 2026-12-03 tracked\n- Sentinel: no\n", encoding="utf-8")
        self.verdict(self.change())
        self.assertEqual(self.rules(), ["sentinel-missing"])

    def test_a_commented_out_no_does_not_turn_the_security_gate_off(self):
        self.v2(waiver="<!-- - Sentinel: no -->\n- Sentinel: yes — auth\n")
        self.verdict(self.change())
        self.assertEqual(self.rules(), ["sentinel-missing"])

    def test_pre_review_does_not_ask_for_the_sentinel_verdict(self):
        self.v2(waiver="- Sentinel: yes — auth\n")
        self.change()
        self.assertEqual(self.rules(pre_review=True), [])


if __name__ == "__main__":
    unittest.main()
