import contextlib
import importlib.util
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("brief", ROOT / "tools" / "brief.py")
brief = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(brief)

GOOD = """# NACC-1 — Ô tài khoản chi phí
- Branch: feature/NACC-1
- Status: accepted · Revision: 1 · Accepted by: anh Phúc "ok" 2026-11-25

## Intent
Source: chat 2026-11-25. Kế toán cần ô này.
- AC1: Ô hiện với Nhà cung cấp, ẩn với Khách hàng.
- AC2: Lỗi server gắn đúng ô.

## Mandate
- Gate: v2
- Difficulty: standard
- Files/area (allowed path globs): apps/web/src/**, docs/test-cases.md
- Out of scope: anything not needed by an AC above
- Protected changes allowed: none
- UI: yes — Figma: Nexora nodes 470:85255
- Review route: ui-qa, arbiter
- Cards: auto
<!-- Only the human may add: "- UI gate waived: all — <who> <YYYY-MM-DD> <reason>" -->

## Goal
Thêm ô TK chi phí.

## Assumptions
- [ok] DB không đổi

## Acceptance checklist
- [ ] AC1 → test ẩn hiện đỏ rồi xanh
- [ ] AC2 → test lỗi server

## Verify command
```text
python E:/config_harmess/tools/verify.py --repo <worktree> <baseline>
```

## Prior lessons
none — recalled 2026-11-25
"""
SPLIT = """# split
## Slices
| id | tier | files | depends_on | verify |
|---|---|---|---|---|
| S1 | medium | `packages/api/**` | - | `pnpm vitest run api` |
| S2 | low | `apps/web/src/ui/y.tsx` | - | `pnpm vitest run y` |
"""


TABLE = "| need | candidate path:symbol | decision | reason |\n|---|---|---|---|\n"
ROW = "| kiểm tra MST | src/tax.ts:isValidTaxId | reuse | cùng quy tắc |\n"


def with_reuse(section="## Reuse\n" + TABLE + ROW, gate_line="- Reuse gate: on\n"):
    """GOOD with the Reuse gate line in the Mandate and `section` before the Verify command."""
    text = GOOD.replace("- Cards: auto\n", "- Cards: auto\n" + gate_line)
    return text.replace("## Verify command", section + "\n## Verify command") if section else text


def rules(text):
    return sorted({r for r, _ in brief.lint(text)})


class LintTests(unittest.TestCase):
    def test_a_filled_brief_is_clean(self):
        self.assertEqual(brief.lint(GOOD), [])

    def test_the_untouched_template_is_not(self):
        found = rules((ROOT / "templates" / "task-brief.md").read_text(encoding="utf-8"))
        for rule in ("placeholder", "bad-difficulty", "empty-section", "no-gate"):
            with self.subTest(rule=rule):
                if rule == "no-gate":
                    self.assertNotIn(rule, found)
                else:
                    self.assertIn(rule, found)

    def test_a_stub_like_nacc_64_is_caught(self):
        self.assertEqual(rules("# NACC-64 — x\n- Branch: b\n- Base: main\n"), ["missing-section", "no-ac"])

    def test_every_section_and_mandate_line_is_required(self):
        cases = {
            "## Goal\nThêm ô TK chi phí.": ("## Goal", "empty-section"),
            "none — recalled 2026-11-25": ("", "empty-section"),
            "```text\npython E:/config_harmess/tools/verify.py --repo <worktree> <baseline>\n```": ("```text\n```", "empty-section"),
            "## Acceptance checklist": ("## Danh sách", "missing-section"),
            "- Gate: v2\n": ("", "no-gate"),
            "- Difficulty: standard": ("- Difficulty: trivial|standard", "bad-difficulty"),
            "- Files/area (allowed path globs): apps/web/src/**, docs/test-cases.md\n": ("", "no-scope"),
            "apps/web/src/**": ("apps/{web,api}/**", "bad-scope"),
            "- Out of scope: anything not needed by an AC above\n": ("", "no-out-of-scope"),
            "- UI: yes — Figma: Nexora nodes 470:85255\n": ("", "no-ui-line"),
            "nodes 470:85255": ("chưa có", "ui-reference"),
            "- AC2: Lỗi server gắn đúng ô.": ("- AC2:", "ac-empty"),
            "- AC1: Ô hiện": ("- AC3: Ô hiện", "ac-order"),
            "- [ ] AC2 → test lỗi server": ("- [ ] AC2 → ", "ac-unchecked"),
            "## Mandate\n": ("## Mandate (frozen)\n", "missing-section"),
            "Thêm ô TK chi phí.": ("Thêm <glob>.", "placeholder"),
        }
        for old, (new, rule) in cases.items():
            with self.subTest(rule=rule, old=old):
                self.assertEqual(GOOD.count(old), 1)
                self.assertIn(rule, rules(GOOD.replace(old, new)))

    def test_an_empty_word_is_not_a_lesson(self):
        for text in ("none", "None.", "TODO", "- n/a", "không", "-"):
            with self.subTest(text=text):
                self.assertIn("no-lessons", rules(GOOD.replace("none — recalled 2026-11-25", text)))
        self.assertEqual(brief.lint(GOOD.replace("none — recalled 2026-11-25", "- Esc trong dropdown không đóng drawer (NACC-80)")), [])

    def test_ac10_does_not_count_as_ac1(self):
        self.assertIn("ac-unchecked", rules(GOOD.replace("- [ ] AC1 →", "- [ ] AC10 →")))

    def test_broken_text_is_caught_and_vietnamese_is_not(self):
        for bad in ("chi ph\ufffd", "T\u00c3\u00a0i kho\u00e1\u00ba\u00a3n", "\u00c4\u2018\u00e1\u00bb\u00a3", "a\x08b"):
            with self.subTest(bad=bad):
                self.assertIn("broken-text", rules(GOOD.replace("Thêm ô TK chi phí.", bad)))
        self.assertEqual(brief.lint(GOOD.replace("Thêm ô TK chi phí.", "ÃO đầm, Ấn Độ, đường dẫn “ngoặc” — được… ≤ 5 ✓ →")), [])

    def test_placeholder_inside_inline_code_or_filled_by_build_is_fine(self):
        self.assertEqual(brief.lint(GOOD.replace("Thêm ô TK chi phí.", "Route `/partners/<id>`, /x/<id>, `<baseline>`.")), [])

    def test_a_brief_without_the_reuse_gate_line_lints_as_before(self):
        self.assertEqual(brief.lint(GOOD), [])
        self.assertEqual(brief.lint(with_reuse(section="", gate_line="")), [])
        self.assertEqual(brief.lint(with_reuse(section="", gate_line="<!-- - Reuse gate: on -->\n")), [])
        self.assertEqual(brief.lint(with_reuse(gate_line="")), [])

    def test_reuse_gate_on_needs_a_filled_reuse_section(self):
        self.assertEqual(brief.lint(with_reuse()), [])
        for name, section in (("missing", ""), ("heading only", "## Reuse\n"), ("header only", "## Reuse\n" + TABLE),
                              ("comment only", "## Reuse\n<!-- | a | b | c | d | -->\n"), ("prose only", "## Reuse\nchưa có\n")):
            with self.subTest(case=name):
                found = dict(brief.lint(with_reuse(section=section)))
                self.assertIn("no-reuse", found)
                self.assertIn("## Reuse", found["no-reuse"])
                self.assertIn("n/a", found["no-reuse"])
        self.assertEqual(brief.lint(with_reuse(section="## Reuse\nn/a — no new code\n")), [])
        self.assertEqual(brief.lint(with_reuse(section="## Reuse (from context-explorer)\n" + TABLE + ROW)), [])

    def test_a_new_decision_needs_a_reason_and_every_decision_must_be_known(self):
        row = lambda decision, reason: f"## Reuse\n{TABLE}| hook | none found — searched: use*, src/hooks | {decision} | {reason} |\n"  # noqa: E731
        self.assertEqual(brief.lint(with_reuse(row("new", "tìm theo tên và hành vi, không có hook nào"))), [])
        for reason in ("", " ", "-", "."):
            with self.subTest(reason=reason):
                self.assertEqual(rules(with_reuse(row("new", reason))), ["reuse-new-reason"])
        self.assertEqual(brief.lint(with_reuse(row("`NEW`", "lý do"))), [])
        for decision in ("copy", "", "reuse/extend/new", "maybe"):
            with self.subTest(decision=decision):
                self.assertIn(rules(with_reuse(row(decision, "lý do")))[0], ("reuse-decision", "reuse-row"))
        self.assertEqual(rules(with_reuse(f"## Reuse\n{TABLE}| chỉ hai ô | x |\n")), ["reuse-row"])
        self.assertEqual(rules(with_reuse(f"## Reuse\n{TABLE}| a | | reuse | r |\n")), ["reuse-row"])
        self.assertEqual(brief.lint(with_reuse(row("extend", ""))), [])

    def test_only_an_exact_reuse_gate_on_line_turns_the_gate_on_and_anything_else_is_refused(self):
        for line in ("- Reuse gate: off\n", "- Reuse gate: yes\n", "- Reuse gate: on (tạm)\n", "- Reuse gate:\n", "- Reuse gate on\n",
                     "- **Reuse gate:** on\n", "- Reuse gate: on\n- Reuse gate: off\n", "- Reuse gates: on\n", "- reuse gate: on\n",
                     "- REUSE GATES: on\n", "- Reuse-gate: on\n"):
            with self.subTest(line=line):
                self.assertEqual(rules(with_reuse(gate_line=line)), ["bad-reuse-gate"])
        self.assertEqual(brief.lint(with_reuse(gate_line="- Reuse gate: `on`\n")), [])

    def test_the_template_holds_the_reuse_gate_line_and_section(self):
        template = (ROOT / "templates" / "task-brief.md").read_text(encoding="utf-8")
        self.assertIn("\n- Reuse gate: on\n", template)
        self.assertIn("\n## Reuse\n", template)
        self.assertIs(brief.reuse_gate(brief.sections(brief.no_comments(template))["Mandate"]), True)
        self.assertIn("placeholder", rules(template))
        self.assertNotIn("no-reuse", rules(template))

    def test_headings_inside_a_code_fence_do_not_count(self):
        self.assertIn("missing-section", rules(GOOD.replace("## Goal\nThêm ô TK chi phí.", "```\n## Goal\nx\n```")))


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name, "r")
        self.repo.mkdir()
        for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            self.git(*args)
        self.base = self.git("rev-parse", "HEAD")
        self.top = self.git("rev-parse", "--show-toplevel")
        (self.repo / ".forge").mkdir()
        self.put("task.md", GOOD)

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    def put(self, name, text, encoding="utf-8"):
        (self.repo / ".forge" / name).write_text(text, encoding=encoding, newline="\n")

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = brief.main([args[0], "--repo", str(self.repo), *args[1:]])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def build(self, *args, role="worker-medium"):
        code, out, err = self.run_main("build", "--role", role, "--baseline", "HEAD", *args)
        self.assertEqual((code, err), (0, ""), out)
        return Path(out.split(" (")[0]).read_text(encoding="utf-8")

    def test_lint_command(self):
        self.assertEqual(self.run_main("lint")[:2], (0, "BRIEF_PASS\n"))
        self.put("task.md", "# x\n")
        code, out, _ = self.run_main("lint")
        self.assertEqual(code, 1)
        self.assertIn("no-ac", out)
        (self.repo / ".forge/task.md").unlink()
        self.assertEqual(self.run_main("lint")[0], 2)

    def test_the_whole_frozen_brief_is_copied_verbatim(self):
        text = self.build()
        want = GOOD.strip("\n").replace("<worktree>", self.top).replace("<baseline>", self.base)
        self.assertIn(want, text)
        self.assertLess(text.index("show-toplevel"), text.index("## Intent"))
        self.assertIn(f"- Baseline: {self.base}", text)

    def test_no_preamble_placeholder_is_left(self):
        head = self.build().split("## Run")[0]
        self.assertNotRegex(head, r"<[a-z][^>\n]*>")
        self.assertIn(self.top, head)

    def test_same_input_gives_the_same_bytes(self):
        self.assertEqual(self.build("--out", ".forge/brief-a.md"), self.build("--out", ".forge/brief-b.md"))

    def test_hand_written_notes_are_kept_in_full(self):
        notes = "Bối cảnh lượt 3:\n\n- `purchase-form.tsx:184` giữ nguyên\n| a | b |\n" * 30
        self.put("notes-1.md", notes)
        self.assertIn(notes.strip("\n"), self.build("--notes", ".forge/notes-1.md"))
        self.assertEqual(self.run_main("build", "--role", "arbiter", "--baseline", "HEAD", "--notes", ".forge/nope.md")[0], 2)

    def test_a_brief_that_fails_lint_is_never_built(self):
        self.put("task.md", GOOD.replace("- Difficulty: standard", "- Difficulty: easy"))
        code, out, _ = self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")
        self.assertEqual(code, 1)
        self.assertIn("bad-difficulty", out)
        self.assertEqual(list((self.repo / ".forge").glob("brief*")), [])

    def test_a_brief_frozen_before_the_gate_line_builds_with_warnings(self):
        old = GOOD.replace("- Gate: v2\n", "").replace("none — recalled 2026-11-25", "")
        self.put("task.md", old)
        self.assertEqual(self.run_main("lint")[0], 1)
        code, out, err = self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")
        self.assertEqual(code, 0)
        self.assertIn("warning: no-gate", err)
        self.assertIn("- AC2: Lỗi server gắn đúng ô.", Path(out.split(" (")[0]).read_text(encoding="utf-8"))
        for broken in (old.replace("## Mandate", "## Phạm vi"), old + "ph\ufffd"):
            self.put("task.md", broken)
            self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")[0], 1)

    def test_a_malformed_gate_line_gets_no_leniency(self):
        self.put("task.md", GOOD.replace("- Gate: v2", "- **Gate:** v2"))
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")[0], 1)

    def test_only_the_verify_command_is_filled_in(self):
        self.put("task.md", GOOD.replace("- AC1: Ô hiện", "- AC1: Ô `<worktree>` `<baseline>` hiện"))
        text = self.build()
        self.assertIn("- AC1: Ô `<worktree>` `<baseline>` hiện", text)
        self.assertIn(f"--repo {self.top} {self.base}\n", text)

    def test_the_worker_is_told_to_commit_before_verify(self):
        self.assertIn("Commit before the Verify command", self.build())

    def test_cards_follow_the_work(self):
        cards = lambda text, role="worker-low", extra=(): brief.card_names(text, role, list(extra))  # noqa: E731
        self.assertEqual(cards(GOOD), ["tdd", "mutation", "ui-figma", "form-posting"])
        backend = GOOD.replace("- UI: yes — Figma: Nexora nodes 470:85255", "- UI: no")
        self.assertEqual(cards(backend), ["tdd", "mutation"])
        self.assertEqual(cards(backend.replace("apps/web/src/**, docs/test-cases.md", "docs/*.md")), [])
        self.assertEqual(cards(backend + "\nContract: contracts/a.md@abc1234\n"), ["tdd", "mutation", "contract"])
        self.assertEqual(cards(backend.replace("Cards: auto", "Cards: debug")), ["debug"])
        self.assertEqual(cards(backend.replace("Cards: auto", "Cards: none")), [])
        self.assertEqual(cards(backend.replace("- Cards: auto\n", "")), ["tdd", "mutation"])
        self.assertEqual(cards(backend, extra=["debug", "tdd"]), ["tdd", "mutation", "debug"])
        gated = backend.replace("- Cards: auto\n", "- Cards: auto\n- Reuse gate: on\n")
        self.assertEqual(cards(gated), ["tdd", "mutation", "reuse"])
        self.assertEqual(cards(gated.replace("Cards: auto", "Cards: debug")), ["reuse", "debug"])
        for role in ("arbiter", "ui-qa"):
            self.assertEqual(cards(gated, role), [])
        for role in ("arbiter", "ui-qa"):
            self.assertEqual(cards(GOOD, role), ["form-posting"])
            self.assertEqual(cards(backend, role), [])

    def test_form_card_goes_to_everyone_who_touches_or_reviews_the_form(self):
        for words in ("Form thêm đối tác", "ghi sổ hóa đơn mua", "Combobox tài khoản", "bấm Lưu"):
            form = GOOD.replace("Thêm ô TK chi phí.", words)
            with self.subTest(words=words):
                self.assertIn("form-posting", brief.card_names(form, "worker-high", []))
                for role in ("arbiter", "ui-qa"):
                    self.assertEqual(brief.card_names(form, role, []), ["form-posting"])
                self.assertNotIn("form-posting", brief.card_names(form.replace("- UI: yes — Figma: Nexora nodes 470:85255", "- UI: no"), "worker-low", []))
        plain = "# T\n## Intent\n- AC1: Bảng hiện tổng.\n## Mandate\n- UI: yes — Figma 1:2\n- Files/area: src/**\n- Cards: {}\n## Goal\nperformance, platform\n"
        self.assertNotIn("form-posting", brief.card_names(plain.format("auto"), "worker-low", []))
        for words in ("Drawer tạo đối tác: ô Tên, MST; nút Tạo gửi dữ liệu", "Nhấn Lưu ghi đối tác", "The save button posts the input", "hoá đơn",
                      "ghi so\u0302\u0309"):
            with self.subTest(words=words):
                self.assertIn("form-posting", brief.card_names(plain.format("auto").replace("Bảng hiện tổng", words), "arbiter", []))
        for role in ("worker-low", "arbiter", "ui-qa"):
            self.assertIn("form-posting", brief.card_names(plain.format("tdd, form-posting"), role, []))
            self.assertNotIn("form-posting", brief.card_names(GOOD.replace("Cards: auto", "Cards: tdd"), role, []))

    def test_the_form_card_names_the_ticket_behind_each_rule(self):
        text = (ROOT / "skills/worker-dispatch/cards/form-posting.md").read_text(encoding="utf-8")
        items = [ln for ln in text.splitlines() if ln.startswith("- ")]
        self.assertGreaterEqual(len(items), 8)
        for line in items:
            self.assertRegex(line, r"\(NACC-\d+(, NACC-\d+)*\)$")

    def test_worker_brief_holds_the_card_text_and_reviewer_brief_does_not(self):
        card = (ROOT / "skills/worker-dispatch/cards/tdd.md").read_text(encoding="utf-8").strip("\n")
        self.assertIn(card, self.build())
        text = self.build(role="arbiter")
        self.assertNotIn(card, text)
        self.assertIn("### Card: a form that posts data", text)
        self.assertIn(f"- Verdict file: {self.top}/.forge/arbiter.md", text)
        self.assertIn(f"- Verdict file: {self.top}/.forge/ui-qa.md", self.build(role="ui-qa"))

    def test_the_reuse_section_and_card_reach_the_worker_and_the_section_reaches_the_arbiter(self):
        self.put("task.md", with_reuse())
        section = ("## Reuse\n" + TABLE + ROW).strip("\n")
        card = (ROOT / "skills/worker-dispatch/cards/reuse.md").read_text(encoding="utf-8").strip("\n")
        for role in ("worker-low", "worker-medium", "worker-high", "arbiter"):
            with self.subTest(role=role):
                built = self.build(role=role)
                self.assertIn(section, built)
                self.assertIn("- Reuse gate: on\n", built)
                self.assertEqual(card in built, role != "arbiter")
        self.put("task.md", GOOD)
        self.assertNotIn("### Card: reuse before you write", self.build(role="worker-high"))
        self.put("task.md", with_reuse(section=""))
        code, out, _ = self.run_main("build", "--role", "worker-high", "--baseline", "HEAD")
        self.assertEqual(code, 1)
        self.assertIn("no-reuse", out)

    def test_the_reuse_card_tells_the_worker_what_to_do_with_each_decision(self):
        card = (ROOT / "skills/worker-dispatch/cards/reuse.md").read_text(encoding="utf-8")
        for needle in ("`reuse` row", "`extend` row", "`new` row", "duplicates a candidate", "## Duplication", "duplicate-ok", "## Reuse"):
            with self.subTest(needle=needle):
                self.assertIn(needle, card)

    def test_unknown_or_oversized_card_stops_the_build(self):
        for name in ("nope", "../SKILL"):
            self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--cards", name)[0], 2)
        cards = Path(self.tmp.name, "cards")
        cards.mkdir()
        (cards / "tdd.md").write_text("x" * (brief.CARD_LIMIT + 1), encoding="utf-8")
        with mock.patch.object(brief, "CARDS_DIR", cards):
            self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")[0], 2)

    def test_every_card_fits_and_names_itself(self):
        paths = sorted((ROOT / "skills/worker-dispatch/cards").glob("*.md"))
        self.assertEqual({p.stem for p in paths}, {"tdd", "debug", "ui-figma", "contract", "mutation", "form-posting", "reuse"})
        for path in paths:
            with self.subTest(card=path.stem):
                text = path.read_text(encoding="utf-8")
                self.assertLessEqual(len(text.encode("utf-8")), brief.CARD_LIMIT)
                self.assertTrue(text.startswith("### Card: "))

    def test_slice_narrows_the_scope_and_names_the_others(self):
        self.put("split.md", SPLIT)
        tree = Path(self.tmp.name, "s2")
        self.git("worktree", "add", "-q", str(tree), "-b", "s2")
        there = subprocess.run(["git", "-C", str(tree), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
        text = self.build("--slice", "S2", "--worktree", str(tree))
        self.assertIn(f"- Worktree: {there}\n", text)
        self.assertIn(f"workdir={there}", text.split("## Run")[0])
        self.assertIn(there, text.split("## Run")[0])
        self.assertNotIn(self.top, text.split("## Run")[0])
        self.assertIn(f"- Frozen brief: {self.top}/.forge/task.md", text)
        self.assertIn(f"--repo {there} {self.base}\n", text)
        self.assertIn("- Files/area (this slice only): apps/web/src/ui/y.tsx\n", text)
        self.assertNotIn("apps/web/src/**", text)
        self.assertIn("packages/api/**", text.split("## Slice")[1])
        self.assertIn("Dev server port: 3102", text)
        self.assertTrue((self.repo / ".forge/brief-worker-medium-S2.md").is_file())
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--slice", "S9", "--worktree", str(tree))[0], 2)
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--slice", "S2")[0], 2)

    def test_a_worktree_of_another_repository_is_refused(self):
        other = Path(self.tmp.name, "other")
        other.mkdir()
        subprocess.run(["git", "-C", str(other), "init", "-q"], check=True)
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--worktree", str(other))[0], 2)

    def test_notes_come_from_the_forge_folder_only(self):
        outside = Path(self.tmp.name, "secret.txt")
        outside.write_text("SECRET", encoding="utf-8")
        (self.repo / "x.md").write_text("x", encoding="utf-8")
        for notes in (str(outside), "../secret.txt", "x.md", ".forge/../x.md"):
            with self.subTest(notes=notes):
                self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--notes", notes)[0], 2)
        self.assertEqual(list((self.repo / ".forge").glob("brief*")), [])

    def test_a_linked_forge_folder_is_refused(self):
        import shutil
        real = Path(self.tmp.name, "real")
        shutil.move(str(self.repo / ".forge"), str(real))
        if brief.os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J", str(self.repo / ".forge"), str(real)], check=True, capture_output=True)
        else:
            (self.repo / ".forge").symlink_to(real, target_is_directory=True)
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")[0], 2)

    def test_output_stays_in_the_forge_folder_and_never_overwrites_other_files(self):
        for out in (".forge/task.md", ".forge/arbiter.md", "brief-x.md", "../brief-x.md", ".forge/sub/brief.md", ".forge/../brief.md"):
            with self.subTest(out=out):
                self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--out", out)[0], 2)
        self.assertEqual((self.repo / ".forge/task.md").read_text(encoding="utf-8"), GOOD)

    def test_bad_baseline_and_role_are_usage_errors(self):
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "nope")[0], 2)
        self.assertEqual(self.run_main("build", "--role", "forge", "--baseline", "HEAD")[0], 2)

    def test_a_task_file_with_a_bom_builds_the_same(self):
        plain = self.build()
        self.put("task.md", GOOD, encoding="utf-8-sig")
        self.assertEqual(self.build(), plain)


if __name__ == "__main__":
    unittest.main()
