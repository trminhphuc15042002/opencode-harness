#!/usr/bin/env python3
"""TDD tests for PR/MR review-feedback capture and gated promotion."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from review_feedback import (  # noqa: E402
    SECRET_REJECTED,
    CaptureError,
    PromoteError,
    capture_review_feedback,
    fingerprint_payload,
    promote_review_lesson,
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
    }
    base.update(overrides)
    return base


class SanitizeAndSecretsTests(unittest.TestCase):
    def test_sanitize_rejects_github_token(self):
        # Construct fixture at runtime so static secret scanners stay quiet.
        fake = "ghp_" + ("abc" * 12)
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text("token " + fake)
        self.assertEqual(ctx.exception.code, SECRET_REJECTED)

    def test_sanitize_rejects_openai_style_key(self):
        fake = "sk-" + ("abcd" * 10)
        with self.assertRaises(CaptureError) as ctx:
            sanitize_text("key " + fake)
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
        self.obsidian = self.tmp / "ObsidianMind" / "Forge" / "Lessons"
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
        )
        note = Path(result["obsidian_path"])
        self.assertTrue(note.is_file())
        text = note.read_text(encoding="utf-8")
        self.assertIn("Require test evidence before done", text)
        self.assertIn("Do not claim done without automated test evidence.", text)
        self.assertNotIn(raw_phrase, text)
        self.assertNotIn("source_comments", text.lower())
        self.assertNotIn("## Source", text)
        # Concise: small note budget
        self.assertLessEqual(len(text.splitlines()), 40)
        self.assertLessEqual(len(text), 2500)
        # accepted copy still created for provenance
        self.assertTrue(Path(result["accepted_path"]).is_file())

    def test_obsidian_refuses_path_outside_configured_root(self):
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        with self.assertRaises(PromoteError):
            promote_review_lesson(
                candidate_path=self.candidate_path,
                approver="carol",
                fix_verification="ok",
                harness_root=self.harness,
                destination="obsidian",
                obsidian_lessons_dir=outside,
                human_approved=True,
                allowed_obsidian_root=self.obsidian.parent,  # Forge only
            )


if __name__ == "__main__":
    unittest.main()
