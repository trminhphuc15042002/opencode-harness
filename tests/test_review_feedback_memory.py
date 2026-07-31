#!/usr/bin/env python3
"""TDD tests for PR/MR review-feedback capture, gated promotion, and retrieval."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from review_feedback import (  # noqa: E402
    INVALID_DATE,
    PATH_REJECTED,
    PROMOTE_GATE,
    SECRET_REJECTED,
    CaptureError,
    PromoteError,
    capture_review_feedback,
    fingerprint_payload,
    promote_review_lesson,
    retrieve_relevant_lessons,
    sanitize_text,
)


def _valid_payload(**overrides):
    base = {
        "ticket": "HARNESS-1",
        "project": "config_harmess",
        "pr_url": "https://example.com/repo/pull/42",
        "reviewer": "alice",
        "date": "2026-07-31",
        "classification": "reusable_correction",
        "scope": "project",
        "title": "Require test evidence before done",
        "correction": "Do not claim done without automated test evidence.",
        "rationale": "Reviewer blocked merge when tests were missing.",
        "fix_evidence": "python -m unittest discover -s tests -v  # exit 0",
        "source_comments": [
            "Please add unit tests covering the new path before merge."
        ],
        "proposed_target": "test",
        "owner": "harness-maintainers",
        "expiry": "2027-07-31",
        "type": "review_feedback",
        "context": "HARNESS-1 PR review on capture/promote tooling.",
        "problem": "Done was claimed without automated evidence.",
        "root_cause": "No gate required test output before completion claims.",
        "solution": "Require unittest/CI evidence before done.",
        "lesson": "Verification evidence is part of done, not optional polish.",
        "prevention": "Regression tests + promote gate requiring fix_verification.",
        "branch": "ticket/harness-1-pr-review",
        "worktree": "E:/worktrees/config_harmess/HARNESS-1",
        "domain": "harness",
        "tags": ["review", "testing", "evidence"],
    }
    base.update(overrides)
    return base


class SanitizeAndSecretsTests(unittest.TestCase):
    def test_sanitize_rejects_github_token(self):
        fake = "ghp_" + ("abc" * 12)
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text("token " + fake)
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_sanitize_rejects_openai_style_key(self):
        fake = "sk-" + ("abcd" * 10)
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text("key " + fake)
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_sanitize_rejects_gitlab_pat(self):
        fake = "glpat-" + ("xyZ1" * 8)
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text("token " + fake)
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_sanitize_rejects_private_key_block(self):
        blob = (
            "-----BEGIN "
            + "RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END "
            + "RSA PRIVATE KEY-----"
        )
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text(blob)
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_sanitize_allows_clean_text(self):
        text = "Always pin dependency versions in CI."
        self.assertEqual(sanitize_text(text), text)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="harness-capture-"))
        self.harness = self.tmp / "harness"
        self.candidates = self.harness / "memory" / "candidates" / "review-feedback"
        self.candidates.mkdir(parents=True)
        (self.harness / "memory" / "accepted").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_capture_writes_markdown_candidate_with_frontmatter(self):
        result = capture_review_feedback(_valid_payload(), harness_root=self.harness)
        path = Path(result["path"])
        self.assertTrue(path.is_file())
        self.assertTrue(str(path).replace("\\", "/").endswith(
            "memory/candidates/review-feedback/"
        ) or path.parent == self.candidates)
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        self.assertIn("fingerprint:", text)
        self.assertIn("status: candidate", text)
        self.assertIn("ticket: HARNESS-1", text)
        self.assertIn("Require test evidence before done", text)
        self.assertIn("Do not claim done without automated test evidence.", text)
        self.assertIn(result["fingerprint"], text)
        # Learning-card sections
        for heading in (
            "## Context",
            "## Problem",
            "## Root cause",
            "## Solution",
            "## Verification",
            "## Lesson",
            "## Prevention",
        ):
            self.assertIn(heading, text)
        self.assertIn("type: review_feedback", text)
        self.assertIn("source_kind: pr_review_feedback", text)

    def test_capture_rejects_missing_required_fields(self):
        payload = _valid_payload()
        del payload["fix_evidence"]
        with self.assertRaises(CaptureError):
            capture_review_feedback(payload, harness_root=self.harness)

    def test_capture_rejects_non_reusable_classification(self):
        with self.assertRaises(CaptureError):
            capture_review_feedback(
                _valid_payload(classification="nit"),
                harness_root=self.harness,
            )

    def test_capture_rejects_secret_in_correction(self):
        fake = "ghp_" + ("xyz" * 12)
        with self.assertRaises(CaptureError) as ctx:
            capture_review_feedback(
                _valid_payload(correction="rotate " + fake + " now"),
                harness_root=self.harness,
            )
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_capture_rejects_path_traversal_date(self):
        with self.assertRaises(CaptureError) as ctx:
            capture_review_feedback(
                _valid_payload(date="../../../../escaped"),
                harness_root=self.harness,
            )
        self.assertIn(ctx.exception.code, {INVALID_DATE, PATH_REJECTED})
        escaped = list(self.tmp.rglob("escaped*.md")) + list(self.tmp.rglob("*escaped*"))
        outside = [
            p
            for p in escaped
            if "memory" not in p.parts
            or "candidates" not in p.parts
        ]
        # No markdown written outside candidates root
        for p in self.tmp.rglob("*.md"):
            resolved = p.resolve()
            self.assertTrue(
                str(resolved).startswith(str(self.candidates.resolve()))
                or p.name == ".gitkeep",
                msg=f"unexpected write: {resolved}",
            )

    def test_capture_rejects_non_iso_date(self):
        with self.assertRaises(CaptureError) as ctx:
            capture_review_feedback(
                _valid_payload(date="31-07-2026"),
                harness_root=self.harness,
            )
        self.assertEqual(ctx.exception.code, INVALID_DATE)

    def test_capture_output_stays_under_candidate_root(self):
        result = capture_review_feedback(_valid_payload(), harness_root=self.harness)
        path = Path(result["path"]).resolve()
        path.relative_to(self.candidates.resolve())

    def test_capture_dedupes_identical_feedback(self):
        first = capture_review_feedback(_valid_payload(), harness_root=self.harness)
        second = capture_review_feedback(_valid_payload(), harness_root=self.harness)
        self.assertEqual(first["fingerprint"], second["fingerprint"])
        self.assertTrue(second.get("deduped"))
        self.assertEqual(Path(first["path"]).resolve(), Path(second["path"]).resolve())
        md_files = list(self.candidates.glob("*.md"))
        self.assertEqual(len(md_files), 1)

    def test_fingerprint_is_deterministic(self):
        a = fingerprint_payload(_valid_payload())
        b = fingerprint_payload(_valid_payload())
        self.assertEqual(a, b)
        c = fingerprint_payload(_valid_payload(title="Different title"))
        self.assertNotEqual(a, c)

    def test_capture_from_json_file(self):
        src = self.tmp / "intake.json"
        src.write_text(json.dumps(_valid_payload()), encoding="utf-8")
        result = capture_review_feedback(
            json.loads(src.read_text(encoding="utf-8")),
            harness_root=self.harness,
        )
        self.assertTrue(Path(result["path"]).is_file())


class PromoteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="harness-promote-"))
        self.harness = self.tmp / "harness"
        self.candidates = self.harness / "memory" / "candidates" / "review-feedback"
        self.accepted = self.harness / "memory" / "accepted"
        self.obsidian_root = self.tmp / "ObsidianMind"
        self.obsidian = self.obsidian_root / "Forge" / "Lessons"
        self.candidates.mkdir(parents=True)
        self.accepted.mkdir(parents=True)
        self.obsidian.mkdir(parents=True)
        captured = capture_review_feedback(
            _valid_payload(scope="project"),
            harness_root=self.harness,
        )
        self.candidate_path = Path(captured["path"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_promote_requires_named_approver(self):
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="",
                fix_verification="tests green",
                harness_root=self.harness,
            )

    def test_promote_requires_fix_verification(self):
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="bob",
                fix_verification="",
                harness_root=self.harness,
            )

    def test_promote_to_accepted_writes_canonical_lesson(self):
        result = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="bob",
            fix_verification="unittest exit 0 after fix",
            harness_root=self.harness,
            destination="accepted",
        )
        out = Path(result["accepted_path"])
        self.assertTrue(out.is_file())
        self.assertTrue(out.parent == self.accepted)
        text = out.read_text(encoding="utf-8")
        self.assertIn("status: accepted", text)
        self.assertIn("approver: bob", text)
        self.assertIn("fix_verification:", text)
        self.assertIn("Require test evidence before done", text)
        for heading in (
            "## Context",
            "## Problem",
            "## Root cause",
            "## Solution",
            "## Verification",
            "## Lesson",
            "## Prevention",
        ):
            self.assertIn(heading, text)

    def test_global_or_obsidian_requires_human_approved_flag(self):
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="bob",
                fix_verification="verified",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=self.obsidian,
                human_approved=False,
                allowed_obsidian_root=self.obsidian_root,
            )
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="bob",
                fix_verification="verified",
                harness_root=self.harness,
                destination="global",
                human_approved=False,
            )

    def test_global_scope_candidate_requires_human_approved_even_for_accepted(self):
        """Blocking: scope/global_rule must not bypass via destination=accepted."""
        captured = capture_review_feedback(
            _valid_payload(
                scope="global",
                proposed_target="global_rule",
                title="Global secret scan required",
            ),
            harness_root=self.harness,
        )
        cand = Path(captured["path"])
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=cand,
                approver="bob",
                fix_verification="verified",
                harness_root=self.harness,
                destination="accepted",
                human_approved=False,
            )
        self.assertEqual(ctx.exception.code, PROMOTE_GATE)
        self.assertEqual(list(self.accepted.glob("*.md")), [])

        ok = promote_review_lesson(
            candidate_path=cand,
            approver="bob",
            fix_verification="verified",
            harness_root=self.harness,
            destination="accepted",
            human_approved=True,
        )
        self.assertTrue(Path(ok["accepted_path"]).is_file())

    def test_global_rule_target_requires_human_approved(self):
        captured = capture_review_feedback(
            _valid_payload(
                scope="project",
                proposed_target="global_rule",
                title="Elevate to global rule",
            ),
            harness_root=self.harness,
        )
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=Path(captured["path"]),
                approver="bob",
                fix_verification="verified",
                harness_root=self.harness,
                destination="accepted",
                human_approved=False,
            )

    def test_obsidian_note_is_concise_and_excludes_raw_review(self):
        raw_phrase = "Please add unit tests covering the new path before merge."
        result = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="carol",
            fix_verification="CI green + arbiter pass",
            harness_root=self.harness,
            destination="obsidian",
            obsidian_lessons_dir=self.obsidian,
            human_approved=True,
            allowed_obsidian_root=self.obsidian_root,
        )
        note = Path(result["obsidian_path"])
        self.assertTrue(note.is_file())
        text = note.read_text(encoding="utf-8")
        self.assertIn("Require test evidence before done", text)
        self.assertIn("Do not claim done without automated test evidence.", text)
        self.assertNotIn(raw_phrase, text)
        self.assertNotIn("source_comments", text.lower())
        self.assertNotIn("## Source", text)
        self.assertLessEqual(len(text.splitlines()), 40)
        self.assertLessEqual(len(text), 2500)
        self.assertTrue(Path(result["accepted_path"]).is_file())

    def test_obsidian_refuses_path_outside_configured_root(self):
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="ok",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=outside,
                human_approved=True,
                allowed_obsidian_root=self.obsidian_root,
            )
        self.assertEqual(ctx.exception.code, PATH_REJECTED)
        self.assertEqual(list(self.accepted.glob("*.md")), [])

    def test_obsidian_constrained_by_default_root_without_optional_flag(self):
        """Writes must stay under default vault root even when flag omitted."""
        outside = self.tmp / "not-the-vault" / "Lessons"
        outside.mkdir(parents=True)
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="ok",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=outside,
                human_approved=True,
                # intentionally omit allowed_obsidian_root — default must still gate
                default_obsidian_root=self.obsidian_root,
            )
        self.assertEqual(ctx.exception.code, PATH_REJECTED)
        self.assertEqual(list(self.accepted.glob("*.md")), [])

    def test_failed_obsidian_promotion_leaves_no_accepted_artifact(self):
        """Blocking: non-atomic write must not leave accepted on Obsidian failure."""
        # Point lessons dir at a file path so mkdir/write fails after validation edge
        # Use invalid parent that is under allowed root but cannot be created as dir
        # because a file occupies the path.
        blocker = self.obsidian_root / "Forge"
        if blocker.is_dir():
            shutil.rmtree(blocker)
        blocker.write_text("not-a-dir", encoding="utf-8")
        lessons = blocker / "Lessons"
        with self.assertRaises((PromoteError, OSError)):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="ok",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=lessons,
                human_approved=True,
                allowed_obsidian_root=self.obsidian_root,
            )
        self.assertEqual(list(self.accepted.glob("*.md")), [])

    def test_candidate_must_live_under_memory_candidates(self):
        outsider = self.harness / "memory" / "accepted" / "sneaky-candidate.md"
        outsider.write_text(
            self.candidate_path.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=outsider,
                approver="bob",
                fix_verification="ok",
                harness_root=self.harness,
                destination="accepted",
            )
        self.assertEqual(ctx.exception.code, PATH_REJECTED)

    def test_promote_refuses_overwrite_existing_accepted(self):
        first = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="bob",
            fix_verification="first",
            harness_root=self.harness,
            destination="accepted",
        )
        path = Path(first["accepted_path"])
        original = path.read_text(encoding="utf-8")
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="bob",
                fix_verification="second attempt",
                harness_root=self.harness,
                destination="accepted",
            )
        self.assertEqual(ctx.exception.code, PROMOTE_GATE)
        self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_symlink_escape_candidate_rejected(self):
        if os.name == "nt":
            # Creating symlinks may require admin; skip if not permitted.
            try:
                outside = self.tmp / "outside-cand.md"
                outside.write_text(
                    self.candidate_path.read_text(encoding="utf-8"),
                    encoding="utf-8",
                )
                link = self.candidates / "linked-escape.md"
                link.symlink_to(outside)
            except OSError:
                self.skipTest("symlink creation not permitted on this Windows host")
        else:
            outside = self.tmp / "outside-cand.md"
            outside.write_text(
                self.candidate_path.read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            link = self.candidates / "linked-escape.md"
            link.symlink_to(outside)

        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=link,
                approver="bob",
                fix_verification="ok",
                harness_root=self.harness,
                destination="accepted",
            )
        self.assertEqual(ctx.exception.code, PATH_REJECTED)

    def _candidate_with_meta_override(self, **meta_overrides) -> Path:
        """Build a candidate under memory/candidates with patched frontmatter scalars."""
        text = self.candidate_path.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        end = text.find("\n---\n", 4)
        raw = text[4:end]
        body = text[end + 5 :]
        lines = []
        seen = set()
        for line in raw.splitlines():
            if ":" not in line or not line.strip() or line.strip().startswith("#"):
                lines.append(line)
                continue
            key, _, _val = line.partition(":")
            key_s = key.strip()
            if key_s in meta_overrides:
                val = meta_overrides[key_s]
                # Mirror capture quoting for values that need JSON string form.
                if any(ch in val for ch in ("\n", "\r", ":", "#", '"')):
                    lines.append(f"{key_s}: {json.dumps(val, ensure_ascii=False)}")
                else:
                    lines.append(f"{key_s}: {val}")
                seen.add(key_s)
            else:
                lines.append(line)
        for key_s, val in meta_overrides.items():
            if key_s not in seen:
                if any(ch in val for ch in ("\n", "\r", ":", "#", '"')):
                    lines.append(f"{key_s}: {json.dumps(val, ensure_ascii=False)}")
                else:
                    lines.append(f"{key_s}: {val}")
        patched = "---\n" + "\n".join(lines) + "\n---\n" + body
        out = self.candidates / f"patched-{self.candidate_path.name}"
        out.write_text(patched, encoding="utf-8")
        return out

    def test_obsidian_frontmatter_rejects_newline_injection(self):
        """Blocking: FM scalars must not inject extra YAML keys via CR/LF."""
        cand = self._candidate_with_meta_override(
            project="cfg\ncsrf: injected",
            owner="alice\r\naliases: evil",
        )
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=cand,
                approver="carol",
                fix_verification="verified",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=self.obsidian,
                human_approved=True,
                allowed_obsidian_root=self.obsidian_root,
            )
        self.assertIn(ctx.exception.code, {PROMOTE_GATE, PATH_REJECTED})
        self.assertEqual(list(self.obsidian.glob("*.md")), [])
        self.assertEqual(list(self.accepted.glob("*.md")), [])

    def test_obsidian_rendered_frontmatter_escapes_special_scalars(self):
        """Even special (non-control) scalars must be YAML-safe in Obsidian FM."""
        from review_feedback import _render_obsidian_note

        note = _render_obsidian_note(
            title="Title: with colon",
            correction="body text",
            scope="project",
            project="cfg#hash",
            ticket="T-1",
            owner="owner@example.com",
            expiry="2027-07-31",
            fingerprint="deadbeefdeadbeef",
            prevention="pin deps",
        )
        # Frontmatter block between first two --- lines
        parts = note.split("---")
        self.assertGreaterEqual(len(parts), 3)
        fm = parts[1]
        # No unquoted breakout: each logical key once, no injected sibling keys
        fm_lines = [ln for ln in fm.strip().splitlines() if ln.strip()]
        keys = [ln.split(":", 1)[0].strip() for ln in fm_lines]
        self.assertEqual(keys.count("project"), 1)
        self.assertEqual(keys.count("owner"), 1)
        self.assertNotIn("csrf", keys)
        self.assertNotIn("aliases", keys)
        # Special chars must be quoted/escaped, not raw breakout
        self.assertTrue(
            any("cfg#hash" in ln or '"cfg#hash"' in ln or "cfg#hash" in ln for ln in fm_lines)
        )
        project_line = next(ln for ln in fm_lines if ln.startswith("project:"))
        self.assertTrue(
            project_line.startswith('project: "') or project_line.startswith("project: '")
            or "#" not in project_line.split(":", 1)[1]
            or project_line == 'project: "cfg#hash"'
            or '"cfg#hash"' in project_line
        )

    def test_obsidian_refuses_overwrite_existing_note(self):
        """Blocking: existing Obsidian note path must not be overwritten."""
        first = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="carol",
            fix_verification="first promote",
            harness_root=self.harness,
            destination="obsidian",
            obsidian_lessons_dir=self.obsidian,
            human_approved=True,
            allowed_obsidian_root=self.obsidian_root,
        )
        note = Path(first["obsidian_path"])
        self.assertTrue(note.is_file())
        original = note.read_text(encoding="utf-8")
        # Second promote of same title must refuse (accepted also exists — use fresh accepted name
        # by promoting only after removing accepted to isolate Obsidian overwrite gate, OR
        # recreate candidate path flow: remove accepted so accepted gate doesn't fire first).
        Path(first["accepted_path"]).unlink()
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="second promote",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=self.obsidian,
                human_approved=True,
                allowed_obsidian_root=self.obsidian_root,
            )
        self.assertEqual(ctx.exception.code, PROMOTE_GATE)
        self.assertEqual(note.read_text(encoding="utf-8"), original)
        self.assertIn("overwrite", str(ctx.exception).lower())

    def test_dry_run_accepts_global_scope_only_with_human_approved(self):
        """Dry-run must apply the same human-approval gate as real promote."""
        captured = capture_review_feedback(
            _valid_payload(
                scope="global",
                proposed_target="global_rule",
                title="Global dry-run gate",
            ),
            harness_root=self.harness,
        )
        cand = Path(captured["path"])
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=cand,
                approver="bob",
                fix_verification="verified",
                harness_root=self.harness,
                destination="accepted",
                human_approved=False,
                dry_run=True,
            )
        self.assertEqual(ctx.exception.code, PROMOTE_GATE)
        self.assertEqual(list(self.accepted.glob("*.md")), [])

        ok = promote_review_lesson(
            candidate_path=cand,
            approver="bob",
            fix_verification="verified",
            harness_root=self.harness,
            destination="accepted",
            human_approved=True,
            dry_run=True,
        )
        self.assertTrue(ok.get("dry_run"))
        self.assertEqual(list(self.accepted.glob("*.md")), [])
        self.assertFalse(Path(ok["accepted_path"]).exists())

    def test_dry_run_rejects_candidate_outside_memory_candidates(self):
        outsider = self.harness / "memory" / "accepted" / "outside-dry-run.md"
        outsider.write_text(
            self.candidate_path.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=outsider,
                approver="bob",
                fix_verification="ok",
                harness_root=self.harness,
                destination="accepted",
                dry_run=True,
            )
        self.assertEqual(ctx.exception.code, PATH_REJECTED)

    def test_dry_run_obsidian_zero_durable_writes_and_overwrite_gate(self):
        """Dry-run runs path/overwrite/FM gates without writing accepted or Obsidian."""
        # Pre-create note so overwrite gate fires on dry-run.
        probe = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="carol",
            fix_verification="seed",
            harness_root=self.harness,
            destination="obsidian",
            obsidian_lessons_dir=self.obsidian,
            human_approved=True,
            allowed_obsidian_root=self.obsidian_root,
        )
        note = Path(probe["obsidian_path"])
        original_note = note.read_text(encoding="utf-8")
        accepted = Path(probe["accepted_path"])
        accepted.unlink()
        before_accepted = set(self.accepted.glob("*.md"))
        before_obsidian = {p: p.stat().st_mtime_ns for p in self.obsidian.glob("*.md")}

        with self.assertRaises(PromoteError) as ctx:
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="dry",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=self.obsidian,
                human_approved=True,
                allowed_obsidian_root=self.obsidian_root,
                dry_run=True,
            )
        self.assertEqual(ctx.exception.code, PROMOTE_GATE)
        self.assertEqual(note.read_text(encoding="utf-8"), original_note)
        self.assertEqual(set(self.accepted.glob("*.md")), before_accepted)
        after_obsidian = {p: p.stat().st_mtime_ns for p in self.obsidian.glob("*.md")}
        self.assertEqual(after_obsidian, before_obsidian)

        # Clean note so a successful dry-run can pass gates without writes.
        note.unlink()
        ok = promote_review_lesson(
            candidate_path=self.candidate_path,
            approver="carol",
            fix_verification="dry ok",
            harness_root=self.harness,
            destination="obsidian",
            obsidian_lessons_dir=self.obsidian,
            human_approved=True,
            allowed_obsidian_root=self.obsidian_root,
            dry_run=True,
        )
        self.assertTrue(ok.get("dry_run"))
        self.assertIn("obsidian_path", ok)
        self.assertFalse(Path(ok["accepted_path"]).exists())
        self.assertFalse(Path(ok["obsidian_path"]).exists())
        self.assertEqual(list(self.accepted.glob("*.md")), [])
        self.assertEqual(list(self.obsidian.glob("*.md")), [])


class RetrieveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="harness-retrieve-"))
        self.harness = self.tmp / "harness"
        self.candidates = self.harness / "memory" / "candidates" / "review-feedback"
        self.accepted = self.harness / "memory" / "accepted"
        self.candidates.mkdir(parents=True)
        self.accepted.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _accept(self, **overrides):
        captured = capture_review_feedback(
            _valid_payload(**overrides),
            harness_root=self.harness,
        )
        return promote_review_lesson(
            candidate_path=Path(captured["path"]),
            approver="owner",
            fix_verification="tests green",
            harness_root=self.harness,
            destination="accepted",
            human_approved=overrides.get("scope") == "global"
            or overrides.get("proposed_target") == "global_rule",
        )

    def test_retrieve_filters_by_project(self):
        self._accept(project="config_harmess", title="Harness test gate")
        self._accept(
            project="other-app",
            title="Other app lesson",
            correction="Other correction unique phrase.",
        )
        hits = retrieve_relevant_lessons(
            harness_root=self.harness,
            project="config_harmess",
        )
        self.assertTrue(hits)
        self.assertTrue(all(h.get("project") == "config_harmess" for h in hits))
        titles = " ".join(h.get("title", "") for h in hits)
        self.assertIn("Harness test gate", titles)
        self.assertNotIn("Other app lesson", titles)

    def test_retrieve_ranks_by_query_similarity(self):
        self._accept(
            title="Secret scanning in CI",
            correction="Add secret scan to pre-commit and CI.",
            tags=["security", "ci"],
            domain="security",
        )
        self._accept(
            title="Pin dependency versions",
            correction="Pin versions in lockfiles for reproducible builds.",
            tags=["deps"],
            domain="build",
        )
        hits = retrieve_relevant_lessons(
            harness_root=self.harness,
            query="secret scan credentials CI",
            limit=5,
        )
        self.assertTrue(hits)
        self.assertIn("Secret scanning", hits[0]["title"])

    def test_retrieve_skips_expired_by_default(self):
        self._accept(
            title="Expired lesson",
            expiry="2020-01-01",
            correction="Old expired rule.",
        )
        self._accept(
            title="Fresh lesson",
            expiry="2099-01-01",
            correction="Still valid rule.",
        )
        hits = retrieve_relevant_lessons(harness_root=self.harness)
        titles = [h["title"] for h in hits]
        self.assertIn("Fresh lesson", titles)
        self.assertNotIn("Expired lesson", titles)
        hits_all = retrieve_relevant_lessons(
            harness_root=self.harness, include_expired=True
        )
        titles_all = [h["title"] for h in hits_all]
        self.assertIn("Expired lesson", titles_all)


if __name__ == "__main__":
    unittest.main()
