#!/usr/bin/env python3
"""Evidence-gated PR/MR review-feedback capture and promotion (stdlib only)."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Mapping, MutableMapping, Optional, Sequence

SECRET_REJECTED = "secret_rejected"
MISSING_FIELD = "missing_field"
INVALID_CLASSIFICATION = "invalid_classification"
INVALID_SCOPE = "invalid_scope"
PROMOTE_GATE = "promote_gate"
PATH_REJECTED = "path_rejected"
PARSE_ERROR = "parse_error"

REUSABLE_CLASSIFICATIONS = frozenset(
    {
        "blocking_correction",
        "reusable_correction",
        "local_convention",
    }
)
ALLOWED_SCOPES = frozenset({"project", "global"})
ALLOWED_TARGETS = frozenset(
    {"test", "project_rule", "skill", "accepted_lesson", "global_rule"}
)
REQUIRED_FIELDS = (
    "ticket",
    "project",
    "pr_url",
    "reviewer",
    "date",
    "classification",
    "scope",
    "title",
    "correction",
    "rationale",
    "fix_evidence",
    "proposed_target",
    "owner",
    "expiry",
)

# Patterns for untrusted review text — reject, never store.
_SECRET_PATTERNS = (
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bhpat_[A-Za-z0-9_-]{20,}\b", re.I),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\b(xox[baprs]-)[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"(?i)\b(api[_-]?key|password|secret|token)\s*[:=]\s*\S+"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9\-._~+/]+=*"),
)


class CaptureError(Exception):
    def __init__(self, message: str, code: str = "capture_error") -> None:
        super().__init__(message)
        self.code = code


class PromoteError(Exception):
    def __init__(self, message: str, code: str = PROMOTE_GATE) -> None:
        super().__init__(message)
        self.code = code


def sanitize_text(text: str) -> str:
    if text is None:
        raise CaptureError("text is required", MISSING_FIELD)
    if not isinstance(text, str):
        raise CaptureError("text must be a string", PARSE_ERROR)
    for pat in _SECRET_PATTERNS:
        if pat.search(text):
            raise CaptureError(
                "secret-like content rejected; rotate if real and do not store",
                SECRET_REJECTED,
            )
    return text


def _require_str(payload: Mapping[str, Any], key: str) -> str:
    if key not in payload or payload[key] is None:
        raise CaptureError(f"missing required field: {key}", MISSING_FIELD)
    val = payload[key]
    if not isinstance(val, str) or not val.strip():
        raise CaptureError(f"field must be non-empty string: {key}", MISSING_FIELD)
    return sanitize_text(val.strip())


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def fingerprint_payload(payload: Mapping[str, Any]) -> str:
    project = _normalize_ws(str(payload.get("project", "")))
    title = _normalize_ws(str(payload.get("title", "")))
    correction = _normalize_ws(str(payload.get("correction", "")))
    scope = _normalize_ws(str(payload.get("scope", "")))
    material = f"{project}|{scope}|{title}|{correction}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _slug(text: str, limit: int = 48) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s or "lesson")[:limit]


def _yaml_escape(value: str) -> str:
    if value == "":
        return '""'
    if re.search(r'[:#\[\]{},&*!|>\'"%@`\n]', value) or value.strip() != value:
        return json.dumps(value, ensure_ascii=False)
    return value


def _render_candidate_markdown(
    payload: Mapping[str, Any], fingerprint: str
) -> str:
    comments = payload.get("source_comments") or []
    if isinstance(comments, str):
        comments = [comments]
    comment_lines = []
    for c in comments:
        comment_lines.append(f"- {sanitize_text(str(c)).strip()}")

    fm = [
        "---",
        f"fingerprint: {fingerprint}",
        "status: candidate",
        f"ticket: {_yaml_escape(payload['ticket'])}",
        f"project: {_yaml_escape(payload['project'])}",
        f"pr_url: {_yaml_escape(payload['pr_url'])}",
        f"reviewer: {_yaml_escape(payload['reviewer'])}",
        f"date: {_yaml_escape(payload['date'])}",
        f"classification: {_yaml_escape(payload['classification'])}",
        f"scope: {_yaml_escape(payload['scope'])}",
        f"title: {_yaml_escape(payload['title'])}",
        f"proposed_target: {_yaml_escape(payload['proposed_target'])}",
        f"owner: {_yaml_escape(payload['owner'])}",
        f"expiry: {_yaml_escape(payload['expiry'])}",
        "source_kind: pr_review_feedback",
        "---",
        "",
        f"# Lesson Candidate — {payload['title']}",
        "",
        "## Correction",
        "",
        payload["correction"],
        "",
        "## Rationale",
        "",
        payload["rationale"],
        "",
        "## Fix evidence",
        "",
        payload["fix_evidence"],
        "",
        "## Scope and counterexample",
        "",
        f"- Scope: `{payload['scope']}`",
        f"- Classification: `{payload['classification']}`",
        f"- Proposed target: `{payload['proposed_target']}`",
        "- Counterexample: one-off preference, unanswered question, or nit without reusable rule.",
        "",
        "## Source (internal — never promote raw review to Obsidian)",
        "",
        f"- Ticket: {payload['ticket']}",
        f"- PR: {payload['pr_url']}",
        f"- Reviewer: {payload['reviewer']}",
        f"- Date: {payload['date']}",
        "",
        "### source_comments",
        "",
    ]
    if comment_lines:
        fm.extend(comment_lines)
    else:
        fm.append("- (none provided)")
    fm.append("")
    return "\n".join(fm)


def _validate_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise CaptureError("payload must be a JSON object", PARSE_ERROR)
    cleaned: dict[str, Any] = {}
    for key in REQUIRED_FIELDS:
        cleaned[key] = _require_str(payload, key)
    classification = cleaned["classification"]
    if classification not in REUSABLE_CLASSIFICATIONS:
        raise CaptureError(
            f"classification not reusable for capture: {classification}",
            INVALID_CLASSIFICATION,
        )
    if cleaned["scope"] not in ALLOWED_SCOPES:
        raise CaptureError(f"invalid scope: {cleaned['scope']}", INVALID_SCOPE)
    if cleaned["proposed_target"] not in ALLOWED_TARGETS:
        raise CaptureError(
            f"invalid proposed_target: {cleaned['proposed_target']}",
            PARSE_ERROR,
        )
    comments = payload.get("source_comments", [])
    if comments is None:
        comments = []
    if isinstance(comments, str):
        comments = [comments]
    if not isinstance(comments, Sequence) or isinstance(comments, (bytes, bytearray)):
        raise CaptureError("source_comments must be a list of strings", PARSE_ERROR)
    cleaned_comments = []
    for item in comments:
        cleaned_comments.append(sanitize_text(str(item).strip()))
    cleaned["source_comments"] = cleaned_comments
    return cleaned


def capture_review_feedback(
    payload: Mapping[str, Any],
    *,
    harness_root: Path | str,
) -> dict[str, Any]:
    root = Path(harness_root).resolve()
    cleaned = _validate_payload(payload)
    fp = fingerprint_payload(cleaned)
    out_dir = root / "memory" / "candidates" / "review-feedback"
    out_dir.mkdir(parents=True, exist_ok=True)

    existing = _find_by_fingerprint(out_dir, fp)
    if existing is not None:
        return {
            "path": str(existing),
            "fingerprint": fp,
            "deduped": True,
            "status": "candidate",
        }

    filename = f"{cleaned['date']}-{_slug(cleaned['title'])}-{fp}.md"
    path = out_dir / filename
    path.write_text(_render_candidate_markdown(cleaned, fp), encoding="utf-8")
    return {
        "path": str(path),
        "fingerprint": fp,
        "deduped": False,
        "status": "candidate",
    }


def _find_by_fingerprint(directory: Path, fingerprint: str) -> Optional[Path]:
    if not directory.is_dir():
        return None
    needle = f"fingerprint: {fingerprint}"
    for path in sorted(directory.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if needle in text:
            return path
    return None


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        raise PromoteError("candidate missing YAML frontmatter", PARSE_ERROR)
    end = text.find("\n---\n", 4)
    if end < 0:
        raise PromoteError("candidate frontmatter not closed", PARSE_ERROR)
    raw = text[4:end]
    body = text[end + 5 :]
    meta: dict[str, str] = {}
    for line in raw.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip()
        val = val.strip()
        if (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        ):
            try:
                val = json.loads(val.replace("'", '"') if val.startswith("'") else val)
            except json.JSONDecodeError:
                val = val[1:-1]
        meta[key] = str(val)
    return meta, body


def _extract_section(body: str, heading: str) -> str:
    pattern = re.compile(
        rf"^## {re.escape(heading)}\s*\n(.*?)(?=^## |\Z)",
        re.M | re.S,
    )
    m = pattern.search(body)
    if not m:
        return ""
    return m.group(1).strip()


def promote_review_lesson(
    *,
    candidate_path: Path | str,
    approver: str,
    fix_verification: str,
    harness_root: Path | str,
    destination: str = "accepted",
    obsidian_lessons_dir: Path | str | None = None,
    human_approved: bool = False,
    allowed_obsidian_root: Path | str | None = None,
) -> dict[str, Any]:
    if not approver or not str(approver).strip():
        raise PromoteError("named approver is required", PROMOTE_GATE)
    if not fix_verification or not str(fix_verification).strip():
        raise PromoteError("fix verification evidence is required", PROMOTE_GATE)

    approver = sanitize_text(str(approver).strip())
    fix_verification = sanitize_text(str(fix_verification).strip())

    dest = destination.strip().lower()
    if dest not in {"accepted", "obsidian", "global"}:
        raise PromoteError(f"unknown destination: {destination}", PROMOTE_GATE)

    if dest in {"obsidian", "global"} and not human_approved:
        raise PromoteError(
            "global/Obsidian promotion requires explicit --human-approved",
            PROMOTE_GATE,
        )

    root = Path(harness_root).resolve()
    cand = Path(candidate_path).resolve()
    if not cand.is_file():
        raise PromoteError(f"candidate not found: {cand}", PARSE_ERROR)

    # Candidate must live under harness candidates tree when possible.
    candidates_root = (root / "memory" / "candidates").resolve()
    try:
        cand.relative_to(candidates_root)
    except ValueError:
        # Allow explicit path in tests if still a markdown file under harness.
        try:
            cand.relative_to(root)
        except ValueError as exc:
            raise PromoteError(
                "candidate path outside harness root", PATH_REJECTED
            ) from exc

    text = cand.read_text(encoding="utf-8")
    # Reject secrets in candidate before promotion.
    sanitize_text(text)
    meta, body = _parse_frontmatter(text)
    title = meta.get("title") or "Untitled lesson"
    correction = _extract_section(body, "Correction") or meta.get("correction", "")
    rationale = _extract_section(body, "Rationale")
    scope = meta.get("scope", "project")
    fingerprint = meta.get("fingerprint", "")
    ticket = meta.get("ticket", "")
    project = meta.get("project", "")
    proposed_target = meta.get("proposed_target", "accepted_lesson")
    owner = meta.get("owner", approver)
    expiry = meta.get("expiry", "")
    classification = meta.get("classification", "")

    if dest == "global" and scope != "global":
        # Allow elevating only with human approval (already required).
        scope = "global"

    accepted_dir = root / "memory" / "accepted"
    accepted_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(title)
    accepted_name = f"{meta.get('date', date.today().isoformat())}-{slug}-{fingerprint or 'nofp'}.md"
    accepted_path = accepted_dir / accepted_name

    accepted_body = "\n".join(
        [
            "---",
            f"fingerprint: {fingerprint}",
            "status: accepted",
            f"ticket: {_yaml_escape(ticket)}",
            f"project: {_yaml_escape(project)}",
            f"scope: {_yaml_escape(scope)}",
            f"title: {_yaml_escape(title)}",
            f"classification: {_yaml_escape(classification)}",
            f"proposed_target: {_yaml_escape(proposed_target)}",
            f"owner: {_yaml_escape(owner)}",
            f"expiry: {_yaml_escape(expiry)}",
            f"approver: {_yaml_escape(approver)}",
            f"fix_verification: {_yaml_escape(fix_verification)}",
            f"promoted_date: {date.today().isoformat()}",
            f"destination: {dest}",
            f"human_approved: {str(bool(human_approved)).lower()}",
            "source_kind: pr_review_feedback",
            "---",
            "",
            f"# Accepted Lesson — {title}",
            "",
            "## Correction",
            "",
            correction,
            "",
            "## Rationale",
            "",
            rationale or "(see candidate)",
            "",
            "## Verification",
            "",
            fix_verification,
            "",
            "## Provenance",
            "",
            f"- Candidate: `{cand.name}`",
            f"- Ticket: {ticket}",
            f"- Project: {project}",
            f"- Approver: {approver}",
            "",
            # Deliberately omit raw source_comments / full review body.
        ]
    )
    accepted_path.write_text(accepted_body, encoding="utf-8")

    result: dict[str, Any] = {
        "accepted_path": str(accepted_path),
        "destination": dest,
        "approver": approver,
        "fingerprint": fingerprint,
    }

    if dest == "obsidian":
        if obsidian_lessons_dir is None:
            raise PromoteError(
                "obsidian_lessons_dir is required for Obsidian promotion",
                PROMOTE_GATE,
            )
        lessons = Path(obsidian_lessons_dir).resolve()
        if allowed_obsidian_root is not None:
            allowed = Path(allowed_obsidian_root).resolve()
            try:
                lessons.relative_to(allowed)
            except ValueError as exc:
                raise PromoteError(
                    "Obsidian path outside allowed root",
                    PATH_REJECTED,
                ) from exc
        lessons.mkdir(parents=True, exist_ok=True)
        note_path = lessons / f"{slug}.md"
        note = _render_obsidian_note(
            title=title,
            correction=correction,
            scope=scope,
            project=project,
            ticket=ticket,
            owner=owner,
            expiry=expiry,
            fingerprint=fingerprint,
        )
        # Guard: never include raw review markers.
        if "source_comments" in note.lower() or "## Source" in note:
            raise PromoteError("refusing Obsidian note with raw review markers", PROMOTE_GATE)
        note_path.write_text(note, encoding="utf-8")
        result["obsidian_path"] = str(note_path)

    return result


def _render_obsidian_note(
    *,
    title: str,
    correction: str,
    scope: str,
    project: str,
    ticket: str,
    owner: str,
    expiry: str,
    fingerprint: str,
) -> str:
    lines = [
        "---",
        "tags: [forge, lesson, approved]",
        f"scope: {scope}",
        f"project: {project}",
        f"ticket: {ticket}",
        f"owner: {owner}",
        f"expiry: {expiry}",
        f"fingerprint: {fingerprint}",
        "---",
        "",
        f"# {title}",
        "",
        correction.strip(),
        "",
        "## Links",
        "",
        f"- Harness accepted lesson fingerprint `{fingerprint}`",
        f"- Source ticket `{ticket}` / project `{project}`",
        "",
        "> Concise approved lesson only. Raw PR review text is not stored here.",
        "",
    ]
    return "\n".join(lines)


def load_json_payload(path: Path | str) -> dict[str, Any]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CaptureError("JSON root must be an object", PARSE_ERROR)
    return data
