#!/usr/bin/env python3
"""Hindsight long-term memory for Hermes (default + forge + every Forge subagent profile).

    python E:/config_harmess/hermes/hindsight_setup.py apply            # install + configure all profiles
    python E:/config_harmess/hermes/hindsight_setup.py apply --only forge worker-low
    python E:/config_harmess/hermes/hindsight_setup.py start            # start/reuse the local daemon
    python E:/config_harmess/hermes/hindsight_setup.py status
    python E:/config_harmess/hermes/hindsight_setup.py ui               # start web UI (:19177)
    python E:/config_harmess/hermes/hindsight_setup.py ui stop
    python E:/config_harmess/hermes/hindsight_setup.py export --out <dir>   # bank -> unzipped transfer archive
    python E:/config_harmess/hermes/hindsight_setup.py import --src <dir>   # new machine: dir -> bank
    python E:/config_harmess/hermes/hindsight_setup.py migrate-agentmemory  # one-time copy of agentmemory

Design (see hermes/hindsight/config.json, the single source of truth, no secrets):
  * mode local_embedded: one local daemon (embedded PostgreSQL under ~/.pg0) shared by every
    Hermes profile through daemon profile "hermes"; it stops itself after idle_timeout seconds.
  * ONE bank (bank_id) for default + forge + all subagents.
  * config goes to ~/.hindsight/config.json (read by every Hermes profile that has no
    $HERMES_HOME/hindsight/config.json of its own — any such per-profile file is removed).
  * the extraction LLM is DeepSeek (OpenAI-compatible); its key is copied from DEEPSEEK_API_KEY
    in the default profile's .env into HINDSIGHT_LLM_API_KEY of every profile .env and into the
    daemon env ~/.hindsight/profiles/<profile>.env. Keys are never printed.
  * delegate_task children run with skip_memory (Hermes core), so profile-routed subagents get
    no Hindsight tools inside a Forge chat; Forge recalls and passes lessons in `context`.
    The same profiles DO use Hindsight when run as kanban cards or opened directly.

Stdlib only at top level; the commands that talk to the daemon re-exec under the Hermes plugin
venv (the one that has hindsight_client / hindsight_embed).
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
HERMES_DIR = HARNESS / "hermes"
AGENTS_DIR = HARNESS / "agents"
CONFIG_SRC = HERMES_DIR / "hindsight" / "config.json"
DAEMON_EXTRA = HERMES_DIR / "hindsight" / "daemon.env"     # embedding/reranker models etc. (no secrets)
HERMES_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes"
PROFILES_DIR = HERMES_ROOT / "profiles"
SHARED_CONFIG = Path.home() / ".hindsight" / "config.json"
KEY_SOURCES = ("HINDSIGHT_LLM_API_KEY", "DEEPSEEK_API_KEY")
DAEMON_CMDS = {"start", "stop", "status", "export", "import", "migrate-agentmemory", "ui"}


def say(msg: str) -> None:
    print(msg, flush=True)


def load_cfg() -> dict:
    return json.loads(CONFIG_SRC.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- env files
def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if line and not line.lstrip().startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def upsert_env(path: Path, updates: dict[str, str]) -> bool:
    """Set KEY=VALUE lines in an env file, keeping every other line. Returns True if changed."""
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines() if path.exists() else []
    changed, seen = False, set()
    for i, line in enumerate(lines):
        m = re.match(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
        if m and m.group(1) in updates:
            seen.add(m.group(1))
            new = f"{m.group(1)}={updates[m.group(1)]}"
            if line != new:
                lines[i], changed = new, True
    for k, v in updates.items():
        if k not in seen:
            lines.append(f"{k}={v}")
            changed = True
    if changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return changed


def llm_key(provider: str = "") -> str:
    if provider == "claude-code":  # uses the Claude CLI login; a stray key would be sent as an OAuth token
        return ""
    env = read_env(HERMES_ROOT / ".env")
    for k in KEY_SOURCES:
        if env.get(k):
            return env[k]
    return ""


def daemon_env(cfg: dict, key: str) -> dict[str, str]:
    """Exactly the keys the hindsight plugin builds for the daemon (no drift -> no restarts)."""
    prov = cfg.get("llm_provider", "")
    env = {
        "HINDSIGHT_API_LLM_PROVIDER": "openai" if prov in {"openai_compatible", "openrouter"} else prov,
        "HINDSIGHT_API_LLM_API_KEY": key,
        "HINDSIGHT_API_LLM_MODEL": str(cfg.get("llm_model", "")),
        "HINDSIGHT_API_LOG_LEVEL": "info",
    }
    if cfg.get("llm_base_url"):
        env["HINDSIGHT_API_LLM_BASE_URL"] = str(cfg["llm_base_url"])
    if cfg.get("idle_timeout") is not None:
        env["HINDSIGHT_EMBED_DAEMON_IDLE_TIMEOUT"] = str(int(cfg["idle_timeout"]))
    return env


def daemon_env_path(cfg: dict) -> Path:
    return Path.home() / ".hindsight" / "profiles" / f"{cfg.get('profile', 'hermes')}.env"


# --------------------------------------------------------------------------- profiles
def harness_profiles() -> list[str]:
    names = [f.stem for f in sorted(AGENTS_DIR.glob("*.md"))]
    return [n for n in names if (PROFILES_DIR / n / "config.yaml").exists()]


def hermes(*args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(["hermes", *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def profile_home(name: str) -> Path:
    return HERMES_ROOT if name == "default" else PROFILES_DIR / name


def apply_profile(name: str, key: str, install: bool) -> str:
    home = profile_home(name)
    pargs = [] if name == "default" else ["-p", name]
    notes = []
    if install and not (home / "plugins" / "hindsight").exists():
        cp = hermes(*pargs, "plugins", "install", "hindsight", "--yes-deps", "--enable")
        notes.append("installed" if cp.returncode == 0 else f"INSTALL FAILED: {cp.stdout[-300:]}{cp.stderr[-300:]}")
    cp = hermes(*pargs, "config", "set", "memory.provider", "hindsight", timeout=180)
    if cp.returncode != 0:
        notes.append(f"memory.provider FAILED: {cp.stderr[-200:]}")
    own = home / "hindsight" / "config.json"
    if own.exists():          # a per-profile file would shadow the shared ~/.hindsight/config.json
        own.rename(own.with_suffix(".json.bak"))
        notes.append("per-profile hindsight/config.json moved to .bak")
    if key and upsert_env(home / ".env", {"HINDSIGHT_LLM_API_KEY": key}):
        notes.append("llm key set")
    return f"   {name}: {', '.join(notes) or 'ok'}"


def cmd_apply(a) -> int:
    cfg = load_cfg()
    SHARED_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    SHARED_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    say(f"-> shared config -> {SHARED_CONFIG} (bank={cfg['bank_id']}, mode={cfg['mode']}, daemon profile={cfg.get('profile')})")
    cc = cfg.get("llm_provider") == "claude-code"
    key = llm_key("claude-code" if cc else "")
    if not key and not cc:
        say("!! no DEEPSEEK_API_KEY / HINDSIGHT_LLM_API_KEY in the default profile .env — memory extraction "
            "will fail until you add one, then rerun `hindsight_setup.py apply`")
    if key or cc:
        wanted = {**read_env(DAEMON_EXTRA), **daemon_env(cfg, key)}
        if upsert_env(daemon_env_path(cfg), wanted):
            say(f"-> daemon env -> {daemon_env_path(cfg)} (daemon stopped; it restarts with the new env on next use)")
            subprocess.call([sys.executable, str(Path(__file__).resolve()), "stop"])
    targets = a.only or (["default"] + harness_profiles())
    for name in targets:
        say(apply_profile(name, key, install=not a.no_install))
    say("Done. New Hermes sessions use Hindsight; restart the desktop app (its gateway process) to pick it up there.")
    return 0


# --------------------------------------------------------------------------- daemon side
def plugin_python() -> str | None:
    pats = str(HERMES_ROOT / "installs" / "*" / "environments" / "*" / "venv")
    cands = [Path(p) for p in glob.glob(pats)
             if (Path(p) / "Lib" / "site-packages" / "hindsight_embed").is_dir()
             or list(Path(p).glob("lib/python*/site-packages/hindsight_embed"))]
    if not cands:
        return None
    best = max(cands, key=lambda p: p.stat().st_mtime)
    exe = best / "Scripts" / "python.exe"
    return str(exe if exe.exists() else best / "bin" / "python")


def ensure_plugin_python() -> None:
    try:
        import hindsight_client  # noqa: F401
        import hindsight_embed  # noqa: F401
        return
    except ImportError:
        pass
    py = plugin_python()
    if not py:
        sys.exit("hindsight_client not found — run `hindsight_setup.py apply` first (installs the plugin)")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    sys.exit(subprocess.call([py, str(Path(__file__).resolve()), *sys.argv[1:]], env=env))


def client():
    from hindsight_client import Hindsight
    from hindsight_embed import get_embed_manager

    cfg = load_cfg()
    profile = cfg.get("profile", "hermes")
    cc = cfg.get("llm_provider") == "claude-code"
    key = "" if cc else read_env(daemon_env_path(cfg)).get("HINDSIGHT_API_LLM_API_KEY") or llm_key()
    for k in ("PYTHONPATH", "PYTHONHOME"):
        os.environ.pop(k, None)
    mgr = get_embed_manager()
    if not mgr.is_running(profile):
        say(f"-> starting Hindsight daemon (profile {profile}; first start downloads the server, can take minutes)")
        if not mgr.ensure_running({**read_env(DAEMON_EXTRA), **daemon_env(cfg, key)}, profile):
            sys.exit("daemon failed to start — see ~/.hindsight/profiles/%s.log" % profile)
    c = Hindsight(base_url=mgr.get_url(profile), timeout=300.0)
    import atexit
    atexit.register(lambda: c.close())
    return c, cfg


def run(coro):
    from hindsight_client.hindsight_client import _run_async
    return _run_async(coro)


def bank_exists(c, bank: str) -> bool:
    try:
        banks = run(c.banks.list_banks())
        items = getattr(banks, "banks", None) or []
        return any(getattr(b, "bank_id", None) == bank for b in items)
    except Exception:
        return False


def kill_ui_process(port: int = 19177) -> bool:
    try:
        import psutil
    except ImportError:
        return False
    killed = False
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmd = " ".join(p.info.get("cmdline") or [])
            if "hindsight-control-plane" in cmd:
                p.kill()
                killed = True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    try:
        for c in psutil.net_connections():
            if c.laddr and c.laddr.port == port and c.pid:
                try:
                    psutil.Process(c.pid).kill()
                    killed = True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
    except Exception:
        pass
    return killed


def cmd_stop(a) -> int:
    from typing import Any
    from hindsight_embed import get_embed_manager

    profile = load_cfg().get("profile", "hermes")
    mgr: Any = get_embed_manager()
    if mgr.is_ui_running(profile):
        mgr.stop_ui(profile)
    kill_ui_process(19177)
    say("UI stopped")
    if mgr.is_running(profile):
        mgr.stop(profile)
        say(f"daemon {profile} stopped")
    return 0


def cmd_ui(a) -> int:
    from typing import Any
    from hindsight_embed import get_embed_manager

    c, cfg = client()
    profile = cfg.get("profile", "hermes")
    mgr: Any = get_embed_manager()
    action = getattr(a, "action", "start")
    if action == "stop":
        stopped = False
        if mgr.is_ui_running(profile):
            mgr.stop_ui(profile)
            stopped = True
        if kill_ui_process(19177):
            stopped = True
        if stopped or not mgr.is_ui_running(profile):
            say("UI stopped")
        else:
            say("UI is not running")
        return 0
    if action == "status":
        running = mgr.is_ui_running(profile)
        url = mgr.get_ui_url(profile).replace("0.0.0.0", "localhost")
        say(f"UI status: {'running at ' + url if running else 'stopped'}")
        return 0
    if mgr.is_ui_running(profile):
        url = mgr.get_ui_url(profile).replace("0.0.0.0", "localhost")
        say(f"UI already running at {url}")
        return 0
    say("Starting UI...")
    mgr.start_ui(profile)
    url = mgr.get_ui_url(profile).replace("0.0.0.0", "localhost")
    say(f"UI ready at {url}")
    return 0


def cmd_start(a) -> int:
    c, cfg = client()
    say(f"daemon up; bank {cfg['bank_id']} exists: {bank_exists(c, cfg['bank_id'])}")
    return 0


def cmd_status(a) -> int:
    c, cfg = client()
    bank = cfg["bank_id"]
    if not bank_exists(c, bank):
        say(f"bank {bank}: not created yet")
        return 0
    try:
        st = run(c.banks.get_agent_stats(bank))
        say(json.dumps(st.to_dict() if hasattr(st, "to_dict") else str(st), indent=2, default=str))
    except Exception as exc:
        mem = c.list_memories(bank, limit=1)
        say(f"bank {bank}: total memories {getattr(mem, 'total', '?')} ({exc.__class__.__name__} on stats)")
    return 0


def cmd_export(a) -> int:
    c, cfg = client()
    bank, out = cfg["bank_id"], Path(a.out)
    if not bank_exists(c, bank):
        say(f"bank {bank} does not exist yet — nothing to export")
        return 0
    data = c.export_bank(bank, include_data=True, include_bank_config=True, include_history=False, timeout=600)
    zf = zipfile.ZipFile(io.BytesIO(data))
    new = {n: zf.read(n) for n in zf.namelist() if not n.endswith("/")}
    old = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()} if out.exists() else {}
    if new == old:
        say(f"export {bank}: unchanged ({len(new)} files)")
        return 0
    if out.exists():
        shutil.rmtree(out)
    for n, b in new.items():
        p = out / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    say(f"export {bank}: {len(new)} files -> {out}")
    return 0


def cmd_import(a) -> int:
    c, cfg = client()
    bank, src = a.target or cfg["bank_id"], Path(a.src)
    if not src.is_dir() or not any(src.rglob("*")):
        say(f"no backup at {src} — skipped")
        return 0
    if bank_exists(c, bank):
        if not a.force:
            say(f"bank {bank} already exists on this machine — kept (use --force to replace it)")
            return 0
        c.delete_bank(bank)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(src).as_posix())
    anchor = "restore-anchor"
    if not bank_exists(c, anchor):
        c.create_bank(anchor)
    op = c.import_bank(anchor, buf.getvalue(), target_bank_id=bank)
    say(f"import -> bank {bank} started (operation {op}); waiting ...")
    for _ in range(300):
        st = run(c.operations.get_operation_status(anchor, op))
        status = getattr(st, "status", "")
        if status in ("completed", "failed", "cancelled"):
            say(f"import {status}")
            break
        time.sleep(2)
    c.delete_bank(anchor)
    return 0


def cmd_migrate_agentmemory(a) -> int:
    """Copy every agentmemory memory (REST :3111) into the bank, idempotently (document_id = am id)."""
    import urllib.request

    c, cfg = client()
    secret = (Path.home() / ".agentmemory" / "secret").read_text(encoding="utf-8").strip()
    req = urllib.request.Request("http://127.0.0.1:3111/agentmemory/memories",
                                 headers={"Authorization": f"Bearer {secret}"})
    mems = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))["memories"]
    mems = [m for m in mems if m.get("isLatest", True)]
    say(f"agentmemory: {len(mems)} memories -> bank {cfg['bank_id']}")
    done = 0
    for m in mems:
        tags = ["source:agentmemory", f"type:{m.get('type', 'note')}"]
        proj = m.get("project")
        if proj:
            tags.append("project:" + re.split(r"[\\/]", str(proj).rstrip("\\/"))[-1].lower())
        text = (f"{m.get('title', '')}\n\n{m['content']}" if m.get("title") else m["content"]).strip()
        if m.get("concepts"):
            text += "\n\nConcepts: " + ", ".join(m["concepts"])
        if m.get("files"):
            text += "\nFiles: " + ", ".join(m["files"])
        c.retain(cfg["bank_id"], text, timestamp=m.get("createdAt"),
                 context=f"lesson migrated from agentmemory ({m.get('type', 'note')})",
                 document_id=f"agentmemory-{m['id']}", tags=tags, update_mode="replace",
                 metadata={"source": "agentmemory", "agentmemory_id": m["id"]}, retain_async=True)
        done += 1
    say(f"queued {done} retains (async; extraction runs on the daemon with the configured LLM)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply")
    p.add_argument("--only", nargs="*", help="profile names ('default' = the default profile)")
    p.add_argument("--no-install", action="store_true", help="configure only, do not install the plugin")
    sub.add_parser("start")
    sub.add_parser("stop")
    sub.add_parser("status")
    p = sub.add_parser("export")
    p.add_argument("--out", required=True)
    p = sub.add_parser("import")
    p.add_argument("--src", required=True)
    p.add_argument("--force", action="store_true")
    p.add_argument("--target", help="bank to create (default: bank_id from config.json)")
    sub.add_parser("migrate-agentmemory")
    p_ui = sub.add_parser("ui")
    p_ui.add_argument("action", nargs="?", default="start", choices=["start", "stop", "status"], help="UI action (default: start)")
    a = ap.parse_args()
    if a.cmd in DAEMON_CMDS:
        ensure_plugin_python()
    return {"apply": cmd_apply, "start": cmd_start, "stop": cmd_stop, "status": cmd_status, "export": cmd_export,
            "import": cmd_import, "migrate-agentmemory": cmd_migrate_agentmemory, "ui": cmd_ui}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
