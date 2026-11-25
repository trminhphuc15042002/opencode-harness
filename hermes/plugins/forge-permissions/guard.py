"""Moved to tools/guard/guard.py; this stub keeps the old path working for one release.

It runs the real file in this module, so loading, patching and `python guard.py ...` behave as before. A copy of
this folder without the harness next to it raises, and the plugin then blocks every edit and shell call.
"""
from pathlib import Path

_REAL = Path(__file__).resolve().parents[3] / "tools" / "guard" / "guard.py"
exec(compile(_REAL.read_text(encoding="utf-8"), str(_REAL), "exec"), globals())
