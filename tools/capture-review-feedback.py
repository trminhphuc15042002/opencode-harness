#!/usr/bin/env python3
"""CLI: capture sanitized PR/MR review feedback as a lesson candidate."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from review_feedback import CaptureError, capture_review_feedback, load_json_payload


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=(
            "Create a deduped Markdown lesson candidate from structured "
            "PR/MR review JSON. Rejects secret-like content. Does not call network."
        )
    )
    p.add_argument(
        "--json",
        required=True,
        help="Path to structured review intake JSON",
    )
    p.add_argument(
        "--harness-root",
        default=str(ROOT),
        help="Harness repository root (default: this repo)",
    )
    p.add_argument(
        "--print-json",
        action="store_true",
        help="Emit machine-readable result JSON on stdout",
    )
    args = p.parse_args(argv)
    try:
        payload = load_json_payload(args.json)
        result = capture_review_feedback(payload, harness_root=args.harness_root)
    except CaptureError as exc:
        print(f"CAPTURE_REJECTED code={exc.code}: {exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"CAPTURE_ERROR: {exc}", file=sys.stderr)
        return 1
    if args.print_json:
        print(json.dumps(result, indent=2))
    else:
        print(f"STATUS={'deduped' if result.get('deduped') else 'created'}")
        print(f"FINGERPRINT={result['fingerprint']}")
        print(f"PATH={result['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
