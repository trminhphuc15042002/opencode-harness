#!/usr/bin/env python3
"""CLI: retrieve relevant accepted lessons for ticket/session intake."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from review_feedback import retrieve_relevant_lessons


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=(
            "Retrieve relevant accepted lessons for a future ticket/session. "
            "Filters by project/domain/tags and ranks by query similarity. "
            "Context only — not model-weight fine-tuning."
        )
    )
    p.add_argument("--harness-root", default=str(ROOT), help="Harness repository root")
    p.add_argument("--project", default=None, help="Project name filter")
    p.add_argument("--domain", default=None, help="Domain filter")
    p.add_argument(
        "--tags",
        default=None,
        help="Comma-separated tags to prefer",
    )
    p.add_argument(
        "--query",
        default=None,
        help="Free-text task description for similarity ranking",
    )
    p.add_argument("--limit", type=int, default=10, help="Max lessons (default 10)")
    p.add_argument(
        "--include-expired",
        action="store_true",
        help="Include lessons past their expiry date",
    )
    p.add_argument("--print-json", action="store_true", help="Emit JSON array")
    args = p.parse_args(argv)

    tags = None
    if args.tags:
        tags = [t.strip() for t in args.tags.split(",") if t.strip()]

    hits = retrieve_relevant_lessons(
        harness_root=args.harness_root,
        project=args.project,
        domain=args.domain,
        tags=tags,
        query=args.query,
        include_expired=args.include_expired,
        limit=args.limit,
    )

    if args.print_json:
        print(json.dumps(hits, indent=2, ensure_ascii=False))
    else:
        print(f"COUNT={len(hits)}")
        for i, hit in enumerate(hits, 1):
            print(f"--- lesson {i} score={hit.get('score', 0)} ---")
            print(f"TITLE={hit.get('title', '')}")
            print(f"PROJECT={hit.get('project', '')}")
            print(f"SCOPE={hit.get('scope', '')}")
            print(f"FINGERPRINT={hit.get('fingerprint', '')}")
            print(f"PATH={hit.get('path', '')}")
            lesson = (hit.get("lesson") or "").replace("\n", " ").strip()
            if lesson:
                print(f"LESSON={lesson[:300]}")
            prevention = (hit.get("prevention") or "").replace("\n", " ").strip()
            if prevention:
                print(f"PREVENTION={prevention[:240]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
