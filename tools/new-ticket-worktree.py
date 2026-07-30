#!/usr/bin/env python3
"""CLI: create a durable ticket worktree (+ optional Hermes Project bind)."""
from __future__ import annotations

import sys
from pathlib import Path

# Allow `python tools/new-ticket-worktree.py` without installing a package.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ticket_session import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
