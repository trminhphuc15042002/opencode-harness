import importlib.util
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
- Difficulty: standard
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

    def task(self, allow="none", ui="no", waiver=""):
        self.write(".forge/task.md", TASK.format(allow=allow, ui=ui, waiver=waiver))
        Path(self.repo, ".git", "info", "exclude").write_text(".forge/\n", encoding="utf-8")

    def rules(self, head="HEAD"):
        return sorted({f[0] for f in gate.run(self.repo, self.base, head)})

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
        self.task(waiver="- UI gate waived: anh Phúc 2026-11-20 text-only change\n")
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
