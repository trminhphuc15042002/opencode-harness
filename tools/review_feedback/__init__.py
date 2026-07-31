#!/usr/bin/env python3
"""Evidence-gated PR/MR review-feedback capture, promotion, and retrieval (stdlib)."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

SECRET_REJECTED = "secret_rejected"
MISSING_FIELD = "missing_field"
INVALID_CLASSIFICATION = "invalid_classification"
INVALID_SCOPE = "invalid_scope"
INVALID_DATE = "invalid_date"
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
ALLOWED_LESSON_TYPES = frozenset(
    {"bug_fix", "review_feedback", "pattern", "decision", "guardrail"}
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
LEARNING_CARD_HEADINGS = (
    "Context",
    "Problem",
    "Root cause",
    "Solution",
    "Verification",
    "Lesson",
    "Prevention",
)

# Patterns for untrusted review text — reject, never store.
_SECRET_PATTERNS = (
    re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bhpat_[A-Za-z0-9_-]{20,}\b", re.I),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"\b(xox[baprs]-)[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"(?i)\b(api[_-]?key|password|secret|token)\s*[:=]\s*\S+"),
    re.compile(r"(?i)Bearer\s+[A-Za-z0-9\-._~+/]+=*"),
)

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Default Obsidian vault root used when callers omit allowed_obsidian_root.
DEFAULT_OBSIDIAN_ROOT = Path(r"C:\Users\trmin\ObsidianMind")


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


def validate_iso_date(value: str, *, field: str = "date") -> str:
    """Require strict calendar ISO date YYYY-MM-DD (no path segments)."""
    text = value.strip()
    if not _ISO_DATE_RE.match(text):
        raise CaptureError(
            f"{field} must be ISO date YYYY-MM-DD",
            INVALID_DATE,
        )
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise CaptureError(
            f"{field} is not a valid calendar date: {text}",
            INVALID_DATE,
        ) from exc
    if any(sep in text for sep in ("/", "\\", "..")):
        raise CaptureError(f"{field} contains path characters", PATH_REJECTED)
    return text


def _require_str(payload: Mapping[str, Any], key: str) -> str:
    if key not in payload or payload[key] is None:
        raise CaptureError(f"missing required field: {key}", MISSING_FIELD)
    val = payload[key]
    if not isinstance(val, str) or not val.strip():
        raise CaptureError(f"field must be non-empty string: {key}", MISSING_FIELD)
    return sanitize_text(val.strip())


def _optional_str(payload: Mapping[str, Any], key: str, default: str = "") -> str:
    if key not in payload or payload[key] is None:
        return default
    val = payload[key]
    if not isinstance(val, str):
        raise CaptureError(f"field must be a string: {key}", PARSE_ERROR)
    text = val.strip()
    if not text:
        return default
    return sanitize_text(text)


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
    if re.search(r'[:#\[\]{},&*!|>\'"%@`\n\r]', value) or value.strip() != value:
        return json.dumps(value, ensure_ascii=False)
    return value


# Control chars illegal in YAML frontmatter scalars (incl. CR/LF/NUL). Tab allowed.
_FM_CONTROL_RE = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")


def _frontmatter_scalar(value: str, *, field: str = "value") -> str:
    """Reject control/newline chars then YAML-escape for frontmatter insertion."""
    text = "" if value is None else str(value)
    if _FM_CONTROL_RE.search(text):
        raise PromoteError(
            f"frontmatter scalar contains control/newline characters: {field}",
            PROMOTE_GATE,
        )
    return _yaml_escape(text)


def _ensure_under(path: Path, root: Path, *, label: str) -> Path:
    """Resolve path and require it stays under root (blocks traversal/symlink escape)."""
    resolved = path.resolve()
    root_resolved = root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PromoteError(
            f"{label} outside allowed root: {resolved}",
            PATH_REJECTED,
        ) from exc
    return resolved


def _ensure_under_capture(path: Path, root: Path, *, label: str) -> Path:
    resolved = path.resolve()
    root_resolved = root.resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise CaptureError(
            f"{label} outside allowed root: {resolved}",
            PATH_REJECTED,
        ) from exc
    return resolved


def _safe_filename(
    date_s: str,
    title: str,
    fingerprint: str,
    *,
    error_cls: type[Exception] = CaptureError,
) -> str:
    name = f"{date_s}-{_slug(title)}-{fingerprint}.md"
    # Path.name strips directories; reject if construction introduced separators.
    if Path(name).name != name or "/" in name or "\\" in name or ".." in name:
        raise error_cls("refusing unsafe output filename", PATH_REJECTED)
    return name


def _normalize_tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in re.split(r"[,;]", value) if p.strip()]
        return [sanitize_text(p) for p in parts]
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        out: list[str] = []
        for item in value:
            text = str(item).strip()
            if text:
                out.append(sanitize_text(text))
        return out
    raise CaptureError("tags must be a list or comma-separated string", PARSE_ERROR)


def _synthesize_learning_card(cleaned: dict[str, Any]) -> dict[str, str]:
    """Fill learning-card fields from optional intake or existing required fields."""
    context = cleaned.get("context") or (
        f"Ticket `{cleaned['ticket']}` / project `{cleaned['project']}` / "
        f"PR `{cleaned['pr_url']}`"
        + (
            f" / branch `{cleaned['branch']}`"
            if cleaned.get("branch")
            else ""
        )
        + (
            f" / worktree `{cleaned['worktree']}`"
            if cleaned.get("worktree")
            else ""
        )
        + f". Reviewer `{cleaned['reviewer']}` on `{cleaned['date']}`."
    )
    problem = cleaned.get("problem") or cleaned["rationale"]
    root_cause = cleaned.get("root_cause") or (
        "Missing durable control for a repeated review correction "
        f"(classification `{cleaned['classification']}`)."
    )
    solution = cleaned.get("solution") or cleaned["correction"]
    verification = cleaned.get("verification") or cleaned["fix_evidence"]
    lesson = cleaned.get("lesson") or cleaned["correction"]
    prevention = cleaned.get("prevention") or (
        f"Prefer durable target `{cleaned['proposed_target']}` "
        "(test/rule/skill/CI) over free-form memory alone."
    )
    return {
        "context": context,
        "problem": problem,
        "root_cause": root_cause,
        "solution": solution,
        "verification": verification,
        "lesson": lesson,
        "prevention": prevention,
    }


def _render_candidate_markdown(
    payload: Mapping[str, Any], fingerprint: str, card: Mapping[str, str]
) -> str:
    comments = payload.get("source_comments") or []
    if isinstance(comments, str):
        comments = [comments]
    comment_lines = []
    for c in comments:
        comment_lines.append(f"- {sanitize_text(str(c)).strip()}")

    tags = payload.get("tags") or []
    tags_yaml = json.dumps(list(tags), ensure_ascii=False)

    fm = [
        "---",
        f"fingerprint: {fingerprint}",
        "status: candidate",
        f"type: {_yaml_escape(str(payload.get('type', 'review_feedback')))}",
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
        f"branch: {_yaml_escape(str(payload.get('branch', '')))}",
        f"worktree: {_yaml_escape(str(payload.get('worktree', '')))}",
        f"domain: {_yaml_escape(str(payload.get('domain', '')))}",
        f"tags: {tags_yaml}",
        "source_kind: pr_review_feedback",
        f"created_date: {date.today().isoformat()}",
        "---",
        "",
        f"# Lesson Candidate — {payload['title']}",
        "",
        "## Context",
        "",
        card["context"],
        "",
        "## Problem",
        "",
        card["problem"],
        "",
        "## Root cause",
        "",
        card["root_cause"],
        "",
        "## Solution",
        "",
        card["solution"],
        "",
        "## Verification",
        "",
        card["verification"],
        "",
        "## Lesson",
        "",
        card["lesson"],
        "",
        "## Prevention",
        "",
        card["prevention"],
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
    cleaned["date"] = validate_iso_date(cleaned["date"], field="date")
    cleaned["expiry"] = validate_iso_date(cleaned["expiry"], field="expiry")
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
    lesson_type = _optional_str(payload, "type", "review_feedback")
    if lesson_type not in ALLOWED_LESSON_TYPES:
        raise CaptureError(f"invalid type: {lesson_type}", PARSE_ERROR)
    cleaned["type"] = lesson_type
    for opt in (
        "context",
        "problem",
        "root_cause",
        "solution",
        "verification",
        "lesson",
        "prevention",
        "branch",
        "worktree",
        "domain",
    ):
        cleaned[opt] = _optional_str(payload, opt, "")
    cleaned["tags"] = _normalize_tags(payload.get("tags"))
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
    out_dir = (root / "memory" / "candidates" / "review-feedback").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    # Ensure out_dir itself stays under harness memory/candidates.
    _ensure_under_capture(
        out_dir,
        (root / "memory" / "candidates").resolve(),
        label="candidate directory",
    )

    existing = _find_by_fingerprint(out_dir, fp)
    if existing is not None:
        return {
            "path": str(existing),
            "fingerprint": fp,
            "deduped": True,
            "status": "candidate",
        }

    filename = _safe_filename(cleaned["date"], cleaned["title"], fp)
    path = _ensure_under_capture(out_dir / filename, out_dir, label="candidate file")
    card = _synthesize_learning_card(cleaned)
    path.write_text(_render_candidate_markdown(cleaned, fp, card), encoding="utf-8")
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
            # Do not follow symlink escapes when scanning.
            if path.is_symlink():
                continue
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
        elif val.startswith("[") and val.endswith("]"):
            try:
                parsed = json.loads(val)
                val = parsed
            except json.JSONDecodeError:
                pass
        meta[key] = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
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


def _requires_human_approval(
    *, destination: str, scope: str, proposed_target: str
) -> bool:
    if destination in {"obsidian", "global"}:
        return True
    if scope == "global":
        return True
    if proposed_target == "global_rule":
        return True
    return False


def _resolve_obsidian_paths(
    *,
    obsidian_lessons_dir: Path | str | None,
    allowed_obsidian_root: Path | str | None,
    default_obsidian_root: Path | str | None,
    slug: str,
) -> tuple[Path, Path]:
    if obsidian_lessons_dir is None:
        raise PromoteError(
            "obsidian_lessons_dir is required for Obsidian promotion",
            PROMOTE_GATE,
        )
    lessons = Path(obsidian_lessons_dir)
    # Default vault root always applies when caller does not pass a tighter root.
    default_root = Path(
        default_obsidian_root
        if default_obsidian_root is not None
        else DEFAULT_OBSIDIAN_ROOT
    )
    allowed = (
        Path(allowed_obsidian_root)
        if allowed_obsidian_root is not None
        else default_root
    )
    # Resolve allowed first (may not exist yet).
    allowed_resolved = allowed.resolve(strict=False)
    # lessons may not exist; resolve via parent chain carefully.
    lessons_resolved = lessons.resolve(strict=False)
    try:
        lessons_resolved.relative_to(allowed_resolved)
    except ValueError as exc:
        raise PromoteError(
            "Obsidian path outside allowed root",
            PATH_REJECTED,
        ) from exc
    note_path = (lessons_resolved / f"{slug}.md").resolve(strict=False)
    try:
        note_path.relative_to(allowed_resolved)
    except ValueError as exc:
        raise PromoteError(
            "Obsidian note path outside allowed root",
            PATH_REJECTED,
        ) from exc
    return lessons_resolved, note_path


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
    default_obsidian_root: Path | str | None = None,
    dry_run: bool = False,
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

    root = Path(harness_root).resolve()
    cand_input = Path(candidate_path)
    candidates_root = (root / "memory" / "candidates").resolve()

    # Candidate must resolve strictly under memory/candidates/ (blocks symlink escape).
    if not cand_input.exists():
        raise PromoteError(f"candidate not found: {cand_input}", PARSE_ERROR)
    cand = cand_input.resolve()
    if not cand.is_file():
        raise PromoteError(f"candidate not found: {cand}", PARSE_ERROR)
    try:
        cand.relative_to(candidates_root)
    except ValueError as exc:
        raise PromoteError(
            "candidate path must live under memory/candidates/",
            PATH_REJECTED,
        ) from exc
    # Reject if the path is a symlink that escaped before resolve — resolve already
    # followed it; relative_to check above is the real gate.

    text = cand.read_text(encoding="utf-8")
    sanitize_text(text)
    meta, body = _parse_frontmatter(text)

    # Required candidate metadata
    for req in ("status", "source_kind", "fingerprint", "title"):
        if not str(meta.get(req, "")).strip():
            raise PromoteError(
                f"candidate missing required metadata: {req}",
                PROMOTE_GATE,
            )
    if meta.get("status") not in {"candidate", "actioned", "verified"}:
        raise PromoteError(
            f"candidate status not promotable: {meta.get('status')}",
            PROMOTE_GATE,
        )
    if not _extract_section(body, "Correction") and not _extract_section(body, "Solution"):
        # Prefer Correction; Solution (learning card) also acceptable.
        if "correction" not in meta:
            # Still allow if title-only? No — need correction content.
            correction_check = _extract_section(body, "Lesson")
            if not correction_check:
                raise PromoteError(
                    "candidate missing Correction/Solution content",
                    PROMOTE_GATE,
                )

    title = meta.get("title") or "Untitled lesson"
    correction = (
        _extract_section(body, "Correction")
        or _extract_section(body, "Solution")
        or meta.get("correction", "")
    )
    rationale = _extract_section(body, "Rationale")
    scope = meta.get("scope", "project")
    fingerprint = meta.get("fingerprint", "")
    ticket = meta.get("ticket", "")
    project = meta.get("project", "")
    proposed_target = meta.get("proposed_target", "accepted_lesson")
    owner = meta.get("owner", approver)
    expiry = meta.get("expiry", "")
    classification = meta.get("classification", "")
    lesson_type = meta.get("type", "review_feedback")
    branch = meta.get("branch", "")
    worktree = meta.get("worktree", "")
    domain = meta.get("domain", "")
    tags = meta.get("tags", "[]")
    pr_url = meta.get("pr_url", "")

    # Frontmatter scalars used in accepted/Obsidian YAML must be control-free.
    # Validate before any durable write (also covers dry-run parity).
    for field_name, field_val in (
        ("title", title),
        ("scope", scope),
        ("fingerprint", fingerprint),
        ("ticket", ticket),
        ("project", project),
        ("proposed_target", proposed_target),
        ("owner", owner),
        ("expiry", expiry),
        ("classification", classification),
        ("type", lesson_type),
        ("branch", branch),
        ("worktree", worktree),
        ("domain", domain),
        ("pr_url", pr_url),
        ("approver", approver),
        ("fix_verification", fix_verification),
    ):
        _frontmatter_scalar(field_val, field=field_name)

    card = {
        "context": _extract_section(body, "Context")
        or (
            f"Ticket `{ticket}` / project `{project}` / PR `{pr_url}`"
        ),
        "problem": _extract_section(body, "Problem") or rationale or correction,
        "root_cause": _extract_section(body, "Root cause")
        or "See candidate rationale and correction.",
        "solution": _extract_section(body, "Solution") or correction,
        "verification": _extract_section(body, "Verification")
        or fix_verification,
        "lesson": _extract_section(body, "Lesson") or correction,
        "prevention": _extract_section(body, "Prevention")
        or f"Durable target: `{proposed_target}`.",
    }

    if _requires_human_approval(
        destination=dest, scope=scope, proposed_target=proposed_target
    ) and not human_approved:
        raise PromoteError(
            "global scope/target or global/Obsidian destination requires "
            "explicit --human-approved",
            PROMOTE_GATE,
        )

    if dest == "global" and scope != "global":
        scope = "global"

    accepted_dir = (root / "memory" / "accepted").resolve()
    slug = _slug(title)
    date_part = meta.get("date") or date.today().isoformat()
    if _ISO_DATE_RE.match(str(date_part)):
        try:
            date.fromisoformat(str(date_part))
        except ValueError:
            date_part = date.today().isoformat()
    else:
        date_part = date.today().isoformat()
    accepted_name = _safe_filename(
        str(date_part), title, fingerprint or "nofp", error_cls=PromoteError
    )
    accepted_path = _ensure_under(
        accepted_dir / accepted_name,
        accepted_dir,
        label="accepted file",
    )

    if accepted_path.exists():
        raise PromoteError(
            f"refusing to overwrite existing accepted lesson: {accepted_path.name}",
            PROMOTE_GATE,
        )

    # Prepare Obsidian note fully before any durable write.
    note_path: Path | None = None
    note_body: str | None = None
    lessons_dir: Path | None = None
    if dest == "obsidian":
        lessons_dir, note_path = _resolve_obsidian_paths(
            obsidian_lessons_dir=obsidian_lessons_dir,
            allowed_obsidian_root=allowed_obsidian_root,
            default_obsidian_root=default_obsidian_root,
            slug=slug,
        )
        if note_path.exists():
            raise PromoteError(
                f"refusing to overwrite existing Obsidian note: {note_path.name}",
                PROMOTE_GATE,
            )
        note_body = _render_obsidian_note(
            title=title,
            correction=correction,
            scope=scope,
            project=project,
            ticket=ticket,
            owner=owner,
            expiry=expiry,
            fingerprint=fingerprint,
            lesson=correction,
            prevention=card["prevention"],
        )
        if "source_comments" in note_body.lower() or "## Source" in note_body:
            raise PromoteError(
                "refusing Obsidian note with raw review markers",
                PROMOTE_GATE,
            )
        # Pre-validate parents can be directories (atomic gate before accepted write).
        allowed_check = Path(
            allowed_obsidian_root
            if allowed_obsidian_root is not None
            else (default_obsidian_root or DEFAULT_OBSIDIAN_ROOT)
        ).resolve(strict=False)
        cursor = note_path.parent
        while True:
            if cursor.exists() and not cursor.is_dir():
                raise PromoteError(
                    f"Obsidian path blocked by non-directory: {cursor}",
                    PATH_REJECTED,
                )
            if cursor.resolve(strict=False) == allowed_check or cursor == cursor.parent:
                break
            try:
                cursor.resolve(strict=False).relative_to(allowed_check)
            except ValueError:
                break
            cursor = cursor.parent

    accepted_body = "\n".join(
        [
            "---",
            f"fingerprint: {_frontmatter_scalar(fingerprint, field='fingerprint')}",
            "status: accepted",
            f"type: {_frontmatter_scalar(lesson_type, field='type')}",
            f"ticket: {_frontmatter_scalar(ticket, field='ticket')}",
            f"project: {_frontmatter_scalar(project, field='project')}",
            f"pr_url: {_frontmatter_scalar(pr_url, field='pr_url')}",
            f"scope: {_frontmatter_scalar(scope, field='scope')}",
            f"title: {_frontmatter_scalar(title, field='title')}",
            f"classification: {_frontmatter_scalar(classification, field='classification')}",
            f"proposed_target: {_frontmatter_scalar(proposed_target, field='proposed_target')}",
            f"owner: {_frontmatter_scalar(owner, field='owner')}",
            f"expiry: {_frontmatter_scalar(expiry, field='expiry')}",
            f"branch: {_frontmatter_scalar(branch, field='branch')}",
            f"worktree: {_frontmatter_scalar(worktree, field='worktree')}",
            f"domain: {_frontmatter_scalar(domain, field='domain')}",
            f"tags: {tags if isinstance(tags, str) else json.dumps(tags)}",
            f"approver: {_frontmatter_scalar(approver, field='approver')}",
            f"fix_verification: {_frontmatter_scalar(fix_verification, field='fix_verification')}",
            f"promoted_date: {date.today().isoformat()}",
            f"accepted_date: {date.today().isoformat()}",
            f"destination: {dest}",
            f"human_approved: {str(bool(human_approved)).lower()}",
            "source_kind: pr_review_feedback",
            "---",
            "",
            f"# Accepted Lesson — {title}",
            "",
            "## Context",
            "",
            card["context"],
            "",
            "## Problem",
            "",
            card["problem"],
            "",
            "## Root cause",
            "",
            card["root_cause"],
            "",
            "## Solution",
            "",
            card["solution"],
            "",
            "## Verification",
            "",
            fix_verification,
            "",
            "## Lesson",
            "",
            card["lesson"],
            "",
            "## Prevention",
            "",
            card["prevention"],
            "",
            "## Correction",
            "",
            correction,
            "",
            "## Rationale",
            "",
            rationale or "(see candidate)",
            "",
            "## Provenance",
            "",
            f"- Candidate: `{cand.name}`",
            f"- Ticket: {ticket}",
            f"- Project: {project}",
            f"- Approver: {approver}",
            "",
        ]
    )

    result: dict[str, Any] = {
        "accepted_path": str(accepted_path),
        "destination": dest,
        "approver": approver,
        "fingerprint": fingerprint,
    }
    if dest == "obsidian":
        assert note_path is not None
        result["obsidian_path"] = str(note_path)

    if dry_run:
        result["dry_run"] = True
        return result

    # Durable writes only after all gates pass. Roll back accepted if Obsidian fails.
    accepted_dir.mkdir(parents=True, exist_ok=True)
    accepted_path.write_text(accepted_body, encoding="utf-8")

    if dest == "obsidian":
        assert note_path is not None and note_body is not None and lessons_dir is not None
        try:
            if note_path.exists():
                raise PromoteError(
                    f"refusing to overwrite existing Obsidian note: {note_path.name}",
                    PROMOTE_GATE,
                )
            lessons_dir.mkdir(parents=True, exist_ok=True)
            if not lessons_dir.is_dir():
                raise PromoteError(
                    f"Obsidian lessons path is not a directory: {lessons_dir}",
                    PATH_REJECTED,
                )
            # Re-check confinement after mkdir.
            _ensure_under(note_path, Path(
                allowed_obsidian_root
                if allowed_obsidian_root is not None
                else (default_obsidian_root or DEFAULT_OBSIDIAN_ROOT)
            ).resolve(strict=False), label="Obsidian note")
            note_path.write_text(note_body, encoding="utf-8")
        except Exception:
            # Leave no accepted artifact on failed Obsidian promotion.
            try:
                accepted_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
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
    lesson: str = "",
    prevention: str = "",
) -> str:
    body = (correction or lesson).strip()
    prev = prevention.strip()
    # Every FM scalar is control-checked + YAML-escaped (blocks newline/CRLF injection).
    lines = [
        "---",
        "tags: [forge, lesson, approved]",
        f"scope: {_frontmatter_scalar(scope, field='scope')}",
        f"project: {_frontmatter_scalar(project, field='project')}",
        f"ticket: {_frontmatter_scalar(ticket, field='ticket')}",
        f"owner: {_frontmatter_scalar(owner, field='owner')}",
        f"expiry: {_frontmatter_scalar(expiry, field='expiry')}",
        f"fingerprint: {_frontmatter_scalar(fingerprint, field='fingerprint')}",
        "---",
        "",
        f"# {title.replace(chr(10), ' ').replace(chr(13), ' ').strip()}",
        "",
        body,
        "",
    ]
    if prev:
        lines.extend(["## Prevention", "", prev, ""])
    lines.extend(
        [
            "## Links",
            "",
            f"- Harness accepted lesson fingerprint `{fingerprint}`",
            f"- Source ticket `{ticket}` / project `{project}`",
            "",
            "> Concise approved lesson only. Raw PR review text is not stored here.",
            "",
        ]
    )
    return "\n".join(lines)


def _parse_tags_field(raw: str) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(x).strip().lower() for x in data if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [p.strip().lower() for p in re.split(r"[,;]", text) if p.strip()]


def _is_expired(expiry: str, *, today: date | None = None) -> bool:
    if not expiry or not _ISO_DATE_RE.match(expiry.strip()):
        return False
    try:
        exp = date.fromisoformat(expiry.strip())
    except ValueError:
        return False
    return exp < (today or date.today())


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", text.lower()) if t}


def retrieve_relevant_lessons(
    harness_root: Path | str,
    *,
    project: str | None = None,
    domain: str | None = None,
    tags: Sequence[str] | None = None,
    query: str | None = None,
    include_expired: bool = False,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Load accepted lessons filtered/ranked for future ticket session intake.

    Project-local accepted lessons are preferred. This is context retrieval only—
    not model-weight fine-tuning. Expired lessons are skipped unless requested.
    """
    root = Path(harness_root).resolve()
    accepted_dir = root / "memory" / "accepted"
    if not accepted_dir.is_dir():
        return []

    wanted_tags = {t.strip().lower() for t in (tags or []) if t and str(t).strip()}
    query_tokens = _tokenize(query or "")
    project_norm = (project or "").strip().lower()
    domain_norm = (domain or "").strip().lower()

    scored: list[tuple[float, dict[str, Any]]] = []
    for path in sorted(accepted_dir.glob("*.md")):
        if path.is_symlink():
            # Only trust files that resolve under accepted_dir.
            try:
                path.resolve().relative_to(accepted_dir.resolve())
            except ValueError:
                continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        try:
            meta, body = _parse_frontmatter(text)
        except PromoteError:
            continue
        if meta.get("status") != "accepted":
            continue
        expiry = meta.get("expiry", "")
        if not include_expired and _is_expired(expiry):
            continue

        lesson_project = meta.get("project", "")
        lesson_domain = meta.get("domain", "")
        lesson_tags = _parse_tags_field(meta.get("tags", ""))
        title = meta.get("title", path.stem)
        correction = _extract_section(body, "Correction") or _extract_section(
            body, "Lesson"
        )
        lesson_body = _extract_section(body, "Lesson") or correction

        if project_norm and lesson_project.strip().lower() != project_norm:
            # Still allow global-scope lessons as weak matches when query hits.
            if meta.get("scope", "").lower() != "global":
                continue

        score = 0.0
        if project_norm and lesson_project.strip().lower() == project_norm:
            score += 5.0
        if domain_norm and lesson_domain.strip().lower() == domain_norm:
            score += 3.0
        if wanted_tags:
            overlap = wanted_tags.intersection(lesson_tags)
            score += 2.0 * len(overlap)
            if not overlap and not query_tokens:
                continue
        if query_tokens:
            hay = _tokenize(
                f"{title} {correction} {lesson_body} {meta.get('proposed_target', '')} "
                f"{' '.join(lesson_tags)}"
            )
            overlap_q = query_tokens.intersection(hay)
            score += float(len(overlap_q))
            if not overlap_q and score < 5.0:
                # Keep strong project matches even without query overlap.
                if not (project_norm and lesson_project.strip().lower() == project_norm):
                    continue

        if score <= 0 and (project_norm or domain_norm or wanted_tags or query_tokens):
            continue
        if score <= 0 and not (
            project_norm or domain_norm or wanted_tags or query_tokens
        ):
            score = 1.0  # unfiltered listing

        scored.append(
            (
                score,
                {
                    "path": str(path),
                    "title": title,
                    "project": lesson_project,
                    "scope": meta.get("scope", ""),
                    "domain": lesson_domain,
                    "tags": lesson_tags,
                    "fingerprint": meta.get("fingerprint", ""),
                    "expiry": expiry,
                    "type": meta.get("type", ""),
                    "ticket": meta.get("ticket", ""),
                    "lesson": lesson_body[:500],
                    "prevention": (_extract_section(body, "Prevention") or "")[:400],
                    "score": score,
                },
            )
        )

    scored.sort(key=lambda item: (-item[0], item[1].get("title", "")))
    return [item for _, item in scored[: max(1, int(limit))]]


def load_json_payload(path: Path | str) -> dict[str, Any]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CaptureError("JSON root must be an object", PARSE_ERROR)
    return data
