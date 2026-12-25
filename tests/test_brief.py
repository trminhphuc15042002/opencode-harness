import contextlib
import datetime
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


def with_api(lines="- API-first: on\n- API ACs: AC1\n"):
    """GOOD with the API-first lines in the Mandate."""
    return GOOD.replace("- Cards: auto\n", "- Cards: auto\n" + lines)


def evidence(sha, source="live"):
    return (f"# API evidence\n\nBase URL: http://localhost:3101\nCommit: {sha}\nCaptured: 2026-11-28T10:15:00+07:00\nSource: {source}\n\n"
            "## AC1 — Ô tài khoản\n\n```http\nGET /api/expenses HTTP/1.1\nAuthorization: Bearer <token>\n```\n\n"
            "```response\nHTTP/1.1 200 OK\nContent-Type: application/json\n\n" + '{"items": [{"accountCode": "6421"}]}\n```\n')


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


class LastLegacyDay(datetime.date):
    """The last day a brief without a Gate line is accepted; the tests must not depend on the real clock."""

    @classmethod
    def today(cls):
        return cls(2026, 12, 10)


class BuildTests(unittest.TestCase):
    def setUp(self):
        clock = mock.patch.object(brief.gate.datetime, "date", LastLegacyDay)
        clock.start()
        self.addCleanup(clock.stop)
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
        security = self.build(role="sentinel")
        self.assertIn(f"- Verdict file: {self.top}/.forge/sentinel.md", security)
        self.assertIn("- Baseline: ", security)
        self.assertNotIn(card, security)
        self.assertNotIn("/.forge/arbiter.md", security)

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
        self.assertEqual({p.stem for p in paths}, {"tdd", "debug", "ui-figma", "contract", "mutation", "form-posting", "reuse", "api-evidence", "real-data"})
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

    def api_brief(self, lines):
        self.put("task.md", with_api(lines))

    def test_a_brief_without_the_api_lines_builds_with_no_api_card_or_run_line(self):
        for role in ("worker-high", "arbiter", "ui-qa"):
            text = self.build(role=role)
            self.assertNotIn("API evidence", text)
            self.assertNotIn("### Card: prove the API live", text)
            self.assertNotIn("### Card: build on the live API", text)

    def test_a_front_end_brief_is_refused_until_the_evidence_passes_and_then_built(self):
        self.api_brief("- API-first: on\n- API ACs: AC1\n- API paths: api/**\n- Needs API evidence: yes\n")
        for role in ("worker-low", "worker-high", "arbiter", "ui-qa"):
            with self.subTest(role=role):
                code, out, err = self.run_main("build", "--role", role, "--baseline", "HEAD")
                self.assertEqual(code, 1)
                self.assertIn("no-evidence", out)
                self.assertIn("API_EVIDENCE_PASS", err)
        self.assertEqual(list((self.repo / ".forge").glob("brief*")), [])
        for bad, rule in ((evidence(self.base, source="mock"), "not-live"), (evidence(self.base).replace("HTTP/1.1 200 OK", "200 OK"), "no-status"),
                          (evidence(self.base).replace("## AC1", "## AC2"), "missing-ac"), (evidence(self.base) + "\nAuthorization: Bearer abc\n", "secret"),
                          (evidence("0" * 40), "commit-unknown")):
            with self.subTest(rule=rule):
                self.put("api-evidence.md", bad)
                code, out, _ = self.run_main("build", "--role", "worker-medium", "--baseline", "HEAD")
                self.assertEqual(code, 1)
                self.assertIn(rule, out)
                self.assertEqual(list((self.repo / ".forge").glob("brief*")), [])
        self.put("api-evidence.md", evidence(self.base))
        card = (ROOT / "skills/worker-dispatch/cards/real-data.md").read_text(encoding="utf-8").strip("\n")
        line = f"- API evidence: {self.top}/.forge/api-evidence.md "
        for role in ("worker-low", "worker-medium", "worker-high", "arbiter", "ui-qa"):
            with self.subTest(role=role):
                text = self.build(role=role)
                self.assertIn(line, text)
                self.assertIn("- Needs API evidence: yes\n", text)
                self.assertEqual(card in text, role.startswith("worker"))
                self.assertNotIn("### Card: prove the API live", text)

    def test_a_back_end_brief_gets_the_capture_card_and_a_write_path(self):
        self.api_brief("- API-first: on\n- API ACs: AC1\n")
        card = (ROOT / "skills/worker-dispatch/cards/api-evidence.md").read_text(encoding="utf-8").strip("\n")
        text = self.build(role="worker-high")
        self.assertIn(card, text)
        self.assertIn(f"- API evidence (write): {self.top}/.forge/api-evidence.md\n", text)
        self.assertNotIn("### Card: build on the live API", text)
        reviewer = self.build(role="arbiter")
        self.assertNotIn(card, reviewer)
        self.assertNotIn("API evidence", reviewer.split("## Run")[1].split("## Intent")[0])

    def test_api_cards_come_from_the_mode_and_do_not_depend_on_the_cards_line(self):
        backend = GOOD.replace("- UI: yes — Figma: Nexora nodes 470:85255", "- UI: no")
        cards = lambda text, mode=None, role="worker-low": brief.card_names(text, role, [], mode)  # noqa: E731
        self.assertEqual(cards(backend, "be"), ["tdd", "mutation", "api-evidence"])
        self.assertEqual(cards(backend, "fe"), ["tdd", "mutation", "real-data"])
        self.assertEqual(cards(backend.replace("Cards: auto", "Cards: debug"), "fe"), ["real-data", "debug"])
        self.assertEqual(cards(backend, None), ["tdd", "mutation"])
        self.assertEqual(brief.card_names(backend, "arbiter", [], None), [])

    def test_a_split_slice_marks_its_own_side_and_the_split_wins_over_the_mandate(self):
        self.api_brief("- API-first: on\n- API ACs: AC1\n- API paths: api/**\n")
        self.put("split.md", "## Slices\n| id | tier | files | depends_on | verify | api |\n|---|---|---|---|---|---|\n"
                 "| S1 | medium | `packages/api/**` | - | t | produces AC1 |\n| S2 | low | `apps/web/src/ui/y.tsx` | S1 | t | needs AC1 |\n"
                 "| S3 | low | `docs/x.md` | - | t | - |\n")
        trees = {}
        for sid in ("S1", "S2", "S3"):
            trees[sid] = Path(self.tmp.name, sid.lower())
            self.git("worktree", "add", "-q", str(trees[sid]), "-b", sid.lower())
        be = self.build("--slice", "S1", "--worktree", str(trees["S1"]), role="worker-high")
        self.assertIn("### Card: prove the API live", be)
        there = subprocess.run(["git", "-C", str(trees["S1"]), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip()
        self.assertIn(f"- API evidence (write): {there}/.forge/api-evidence.md\n", be)
        other = self.build("--slice", "S3", "--worktree", str(trees["S3"]), role="worker-high")
        self.assertNotIn("API evidence", other)
        code, out, _ = self.run_main("build", "--role", "worker-high", "--baseline", "HEAD", "--slice", "S2", "--worktree", str(trees["S2"]))
        self.assertEqual((code, "no-evidence" in out), (1, True))
        self.put("api-evidence.md", evidence(self.base))
        fe = self.build("--slice", "S2", "--worktree", str(trees["S2"]), role="worker-high")
        self.assertIn("### Card: build on the live API", fe)
        self.assertIn(f"- API evidence: {self.top}/.forge/api-evidence.md ", fe)
        self.put("split.md", "## Slices\n| id | tier | files | depends_on | verify | api |\n|---|---|---|---|---|---|\n"
                 "| S2 | low | `apps/web/src/ui/y.tsx` | - | t | needs AC2 |\n")
        self.put("api-evidence.md", evidence(self.base))
        code, out, _ = self.run_main("build", "--role", "worker-high", "--baseline", "HEAD", "--slice", "S2", "--worktree", str(trees["S2"]))
        self.assertEqual((code, "missing-ac AC2" in out), (1, True))

    def test_a_slice_marked_in_the_split_needs_the_api_first_line_in_the_mandate(self):
        self.put("split.md", "## Slices\n| id | tier | files | depends_on | verify | api |\n|---|---|---|---|---|---|\n"
                 "| S1 | low | `apps/web/src/ui/y.tsx` | - | t | needs AC1 |\n")
        tree = Path(self.tmp.name, "s1")
        self.git("worktree", "add", "-q", str(tree), "-b", "s1")
        self.assertEqual(self.run_main("build", "--role", "worker-low", "--baseline", "HEAD", "--slice", "S1", "--worktree", str(tree))[0], 2)
        self.put("task.md", with_api("- Needs API evidence: yes\n"))
        self.assertEqual(rules(with_api("- Needs API evidence: yes\n")), ["api-first-off"])

    def test_warnings_from_the_evidence_check_reach_the_build_output(self):
        self.api_brief("- API-first: on\n- API ACs: AC1\n- Needs API evidence: yes\n")
        self.put("api-evidence.md", evidence(self.base))
        code, out, err = self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")
        self.assertEqual(code, 0, out)
        self.assertIn("warning: api-evidence stale-unknown", err)

    def test_evidence_older_than_the_api_code_stops_the_front_end_build(self):
        self.api_brief("- API-first: on\n- API ACs: AC1\n- API paths: api/**\n- Needs API evidence: yes\n")
        self.put("api-evidence.md", evidence(self.base))
        self.build()
        (self.repo / "api").mkdir()
        (self.repo / "api/a.py").write_text("1\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "api")
        code, out, _ = self.run_main("build", "--role", "worker-low", "--baseline", "HEAD")
        self.assertEqual((code, "stale-evidence" in out), (1, True))

    def test_api_lines_are_linted_with_the_other_mandate_lines(self):
        self.assertEqual(rules(with_api()), [])
        self.assertEqual(rules(with_api("- API-first: on\n- API ACs: AC1, AC2\n- Needs API evidence: yes\n- API paths: api/**\n")), [])
        self.assertEqual(rules(with_api("- API-first: on\n")), ["bad-api-acs"])
        self.assertEqual(rules(with_api("- API-first: on\n- API ACs: AC1, AC9\n")), ["bad-api-acs"])
        self.assertEqual(rules(with_api("- API-first: on\n- API ACs:\n")), ["bad-api-acs"])
        self.assertEqual(rules(with_api("- API-first: yes\n- API ACs: AC1\n")), ["bad-api-first"])
        self.assertEqual(rules(with_api("- API ACs: AC1\n")), ["api-first-off"])
        self.put("task.md", with_api("- API-first: on\n"))
        code, out, _ = self.run_main("lint")
        self.assertEqual((code, "bad-api-acs" in out), (1, True))
        self.put("task.md", with_api())
        self.assertEqual(self.run_main("lint")[:2], (0, "BRIEF_PASS\n"))

    def test_the_template_carries_the_api_lines_as_an_opt_in_comment(self):
        template = (ROOT / "templates/task-brief.md").read_text(encoding="utf-8")
        for needle in ("- API-first: on", "- API ACs: AC1, AC3", "- Needs API evidence: yes", "- API paths: <glob>", "templates/api-evidence.md",
                       "- Mock-ok: <path> — <reason>"):
            with self.subTest(needle=needle):
                self.assertIn(needle, template)
        self.assertEqual(brief.api.brief_api(template)["first"], False)
        self.assertEqual(brief.api.brief_api(template)["needs"], False)

    def test_the_cards_say_what_the_workers_must_do(self):
        be = (ROOT / "skills/worker-dispatch/cards/api-evidence.md").read_text(encoding="utf-8")
        for needle in ("`curl -i`", ".forge/api-evidence.md", "Source: live", "`<token>`", "never retype", "Never edit a captured response by hand",
                       "api_evidence.py", "No mock server"):
            with self.subTest(needle=needle):
                self.assertIn(needle.lower(), be.lower())
        fe = (ROOT / "skills/worker-dispatch/cards/real-data.md").read_text(encoding="utf-8")
        for needle in ("Use only the fields", "`contract:` blocker", "`msw`", "## Mock data", "copied verbatim", "Never edit the evidence file", "real API"):
            with self.subTest(needle=needle):
                self.assertIn(needle.lower(), fe.lower())

    def test_a_task_file_with_a_bom_builds_the_same(self):
        plain = self.build()
        self.put("task.md", GOOD, encoding="utf-8-sig")
        self.assertEqual(self.build(), plain)


if __name__ == "__main__":
    unittest.main()
