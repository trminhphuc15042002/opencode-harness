#!/usr/bin/env python3
"""Forge QA browser: a visible, persistent Chromium that Hermes drives over CDP.

The Hermes counterpart of OpenChamber's in-app browser for the `ui-qa` agent:
headed (you watch it), own user-data-dir (log in once, sessions persist),
remote debugging on 127.0.0.1 only. Profiles point `browser.cdp_url` at it.

    python E:/config_harmess/hermes/qa_browser.py ensure   # start if not running (idempotent)
    python E:/config_harmess/hermes/qa_browser.py status
    python E:/config_harmess/hermes/qa_browser.py stop
    python E:/config_harmess/hermes/qa_browser.py update   # latest Playwright Chromium + prune old

`update` installs the newest Playwright Chromium into the shared ms-playwright cache,
restarts the QA browser onto it only when no real page is open (never kills a QA run),
then deletes older chromium/headless-shell/ffmpeg revisions. Projects that pin their own
@playwright/test re-download their revision via `npx playwright install` — the cache
is disposable. Scheduled weekly by Task Scheduler task "Forge QA browser update".
"""

from __future__ import annotations

import glob
import json
import os
import re
import shutil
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


PW_CACHE = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / "AppData/Local/ms-playwright")


def _rev(path: Path) -> int:
    m = re.search(r"-(\d+)$", path.name)
    return int(m.group(1)) if m else -1


def pw_chromium_exes() -> list[str]:
    """Playwright Chromium executables, newest revision first (numeric, not lexical, sort)."""
    dirs = sorted(PW_CACHE.glob("chromium-*"), key=_rev, reverse=True)
    return [str(d / "chrome-win64" / "chrome.exe") for d in dirs if (d / "chrome-win64" / "chrome.exe").exists()]


def exe_version(exe: str) -> str | None:
    for m in Path(exe).parent.glob("*.manifest"):
        if re.fullmatch(r"[\d.]+\.manifest", m.name):
            return m.name[: -len(".manifest")]
    return None


def find_browser() -> str | None:
    env = os.environ.get("FORGE_QA_BROWSER_EXE")
    if env and Path(env).exists():
        return env
    candidates = pw_chromium_exes() + [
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


def _busy_pages() -> list[str]:
    try:
        with urllib.request.urlopen(f"{CDP_URL}/json/list", timeout=3) as r:
            pages = json.load(r)
    except Exception:
        return []
    idle = ("about:blank", "chrome://newtab", "chrome://new-tab-page", "chrome-search://")
    return [p.get("url", "") for p in pages if p.get("type") == "page" and not p.get("url", "").startswith(idle)]


def prune(keep_exe: str) -> None:
    """Delete every chromium/headless-shell/ffmpeg revision except the newest of each kind."""
    freed = 0
    for kind in ("chromium", "chromium_headless_shell", "ffmpeg"):
        dirs = sorted(PW_CACHE.glob(f"{kind}-*"), key=_rev, reverse=True)
        for d in dirs[1:]:
            if Path(keep_exe).is_relative_to(d):
                continue
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
            shutil.rmtree(d, ignore_errors=True)
            if not d.exists():
                freed += size
                print(f"removed {d.name}")
            else:
                print(f"could not fully remove {d.name} (in use?)", file=sys.stderr)
    print(f"freed {freed / 2**20:.0f} MiB")


def update() -> int:
    npx = shutil.which("npx")
    if not npx:
        print("npx not found on PATH", file=sys.stderr)
        return 2
    res = subprocess.run([npx, "-y", "playwright@latest", "install", "chromium"])
    if res.returncode != 0:
        print("playwright install failed; nothing changed", file=sys.stderr)
        return res.returncode
    exes = pw_chromium_exes()
    if not exes:
        print("no Playwright Chromium after install", file=sys.stderr)
        return 1
    newest = exes[0]
    want = exe_version(newest)
    info = alive()
    running = (info or {}).get("Browser", "").partition("/")[2]
    if info and running != want:
        busy = _busy_pages()
        if busy:
            print(f"QA browser busy on {len(busy)} page(s); stays on {running} until next restart. Old revisions kept.")
            return 0
        stop()
        time.sleep(2)
        ensure()
    print(f"QA browser Chromium: {want}")
    prune(newest)
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "update":
        sys.exit(update())
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "ensure":
        sys.exit(ensure())
    if cmd == "stop":
        sys.exit(stop())
    info = alive()
    print(f"running · {info.get('Browser')} · {CDP_URL}" if info else f"not running ({CDP_URL})")
