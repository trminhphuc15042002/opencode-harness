#!/usr/bin/env python3
"""Forge QA browser: a visible, persistent Chromium that Hermes drives over CDP.

The Hermes counterpart of OpenChamber's in-app browser for the `ui-qa` agent:
headed (you watch it), own user-data-dir (log in once, sessions persist),
remote debugging on 127.0.0.1 only. Profiles point `browser.cdp_url` at it.

    python E:/config_harmess/hermes/qa_browser.py ensure   # start if not running (idempotent)
    python E:/config_harmess/hermes/qa_browser.py status
    python E:/config_harmess/hermes/qa_browser.py stop
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PORT = int(os.environ.get("FORGE_QA_BROWSER_PORT", "9333"))
CDP_URL = f"http://127.0.0.1:{PORT}"
ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes" / "forge-harness"
USER_DATA = ROOT / "qa-browser-profile"
PIDFILE = ROOT / "qa-browser.pid"


def find_browser() -> str | None:
    env = os.environ.get("FORGE_QA_BROWSER_EXE")
    if env and Path(env).exists():
        return env
    pw = sorted(glob.glob(str(Path.home() / "AppData/Local/ms-playwright/chromium-*/chrome-win64/chrome.exe")))
    candidates = pw[::-1] + [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    return next((c for c in candidates if Path(c).exists()), None)


def alive() -> dict | None:
    try:
        with urllib.request.urlopen(f"{CDP_URL}/json/version", timeout=2) as r:
            return json.load(r)
    except Exception:
        return None


def ensure() -> int:
    info = alive()
    if info:
        print(f"running · {info.get('Browser')} · {CDP_URL}")
        return 0
    exe = find_browser()
    if not exe:
        print("no Chromium/Chrome/Edge found; set FORGE_QA_BROWSER_EXE", file=sys.stderr)
        return 2
    USER_DATA.mkdir(parents=True, exist_ok=True)
    args = [exe, f"--remote-debugging-port={PORT}", "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={USER_DATA}", "--no-first-run", "--no-default-browser-check",
            # A window behind other apps is "occluded": Chrome then stops painting it, so
            # Input.dispatchMouseEvent clicks and Page.captureScreenshot silently stall.
            "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling", "--disable-features=CalculateNativeWinOcclusion",
            "--window-size=1440,900", "about:blank"]
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    proc = subprocess.Popen(args, creationflags=flags, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    PIDFILE.write_text(str(proc.pid))
    for _ in range(40):
        time.sleep(0.5)
        info = alive()
        if info:
            print(f"started · {info.get('Browser')} · {CDP_URL} · profile {USER_DATA}")
            return 0
    print("browser did not open its CDP port in 20s", file=sys.stderr)
    return 1


def stop() -> int:
    if PIDFILE.exists():
        pid = PIDFILE.read_text().strip()
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
        else:
            subprocess.run(["kill", pid], capture_output=True)
        PIDFILE.unlink(missing_ok=True)
    print("stopped" if not alive() else "still running (started outside this script?)")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "ensure":
        sys.exit(ensure())
    if cmd == "stop":
        sys.exit(stop())
    info = alive()
    print(f"running · {info.get('Browser')} · {CDP_URL}" if info else f"not running ({CDP_URL})")
