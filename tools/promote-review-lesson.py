#!/usr/bin/env python3
"""CLI: promote a review-feedback lesson candidate with explicit gates."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from review_feedback import (
    DEFAULT_OBSIDIAN_ROOT,
    CaptureError,
    PromoteError,
    promote_review_lesson,
)

DEFAULT_OBSIDIAN = str(DEFAULT_OBSIDIAN_ROOT / "Forge" / "Lessons")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=(
            "Promote a review-feedback candidate to accepted harness memory "
            "and optionally a concise Obsidian note. Requires named approver "
            "and fix verification. Global scope/target or global/Obsidian "
            "destinations require --human-approved."
        )
    )
    p.add_argument("--candidate", required=True, help="Path to candidate Markdown")
    p.add_argument("--approver", required=True, help="Named human/reviewer approver")
    p.add_argument(
        "--fix-verification",
        required=True,
        help="Evidence that the review correction was fixed/verified",
    )
    p.add_argument(
        "--destination",
        choices=("accepted", "obsidian", "global"),
        default="accepted",
        help="Promotion destination (default: accepted)",
    )
    p.add_argument(
        "--human-approved",
        action="store_true",
        help=(
            "Required for global/Obsidian destination OR candidates with "
            "scope=global / proposed_target=global_rule"
        ),
    )
    p.add_argument(
        "--harness-root",
        default=str(ROOT),
        help="Harness repository root",
    )
    p.add_argument(
        "--obsidian-lessons-dir",
        default=DEFAULT_OBSIDIAN,
        help="Directory for concise Obsidian lesson notes",
    )
    p.add_argument(
        "--allowed-obsidian-root",
        default=str(DEFAULT_OBSIDIAN_ROOT),
        help=(
            "Refuse writes outside this vault root "
            f"(default: {DEFAULT_OBSIDIAN_ROOT})"
        ),
    )
    p.add_argument("--print-json", action="store_true")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Run the same validation/gates/path/overwrite/secrets/frontmatter "
            "checks as a real promote; write nothing durable"
        ),
    )
    args = p.parse_args(argv)

    try:
        result = promote_review_lesson(
            candidate_path=args.candidate,
            approver=args.approver,
            fix_verification=args.fix_verification,
            harness_root=args.harness_root,
            destination=args.destination,
            obsidian_lessons_dir=args.obsidian_lessons_dir
            if args.destination == "obsidian"
            else None,
            human_approved=args.human_approved,
            allowed_obsidian_root=args.allowed_obsidian_root,
            default_obsidian_root=DEFAULT_OBSIDIAN_ROOT,
            dry_run=args.dry_run,
        )
    except (PromoteError, CaptureError) as exc:
        print(
            f"PROMOTE_REJECTED code={getattr(exc, 'code', 'promote_gate')}: {exc}",
            file=sys.stderr,
        )
        return 2
    except OSError as exc:
        print(f"PROMOTE_ERROR: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print("DRY_RUN_OK")
        if args.print_json:
            print(json.dumps(result, indent=2))
        else:
            print(f"DESTINATION={result['destination']}")
            print(f"ACCEPTED={result['accepted_path']}")
            if "obsidian_path" in result:
                print(f"OBSIDIAN={result['obsidian_path']}")
        return 0

    if args.print_json:
        print(json.dumps(result, indent=2))
    else:
        print(f"DESTINATION={result['destination']}")
        print(f"ACCEPTED={result['accepted_path']}")
        if "obsidian_path" in result:
            print(f"OBSIDIAN={result['obsidian_path']}")
        print(f"APPROVER={result['approver']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
