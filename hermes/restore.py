#!/usr/bin/env python3
"""Restore the whole Forge/Hermes setup on a NEW machine (or repair the current one).

Prerequisites you do by hand first (never automated, they are logins/secrets):
  1. Install Hermes (desktop app or installer) and run it once.
  2. Install git, Python 3.11+, Node 24 + the MCP tools (codegraph, agentmemory, ...) at the same paths.
  3. `gh auth login`  (GitHub — both repos are private)
  4. `claude` -> log in (Claude Max; Hermes borrows this login)
  4b. put DEEPSEEK_API_KEY=... in %LOCALAPPDATA%/hermes/.env (Hindsight memory extraction LLM)
  5. Clone the harness:  gh repo clone trminhphuc15042002/opencode-harness E:/config_harmess
     (OpenCode itself is NOT required: MCP definitions come from hermes/mcp-servers.json)

Then:
    python E:/config_harmess/hermes/restore.py --dry-run     # show the plan
    python E:/config_harmess/hermes/restore.py               # do it

What it does (agents, subagents, skills, memory, config, MCP):
  a. clones/pulls github.com/trminhphuc15042002/hermes-state
  b. puts back what the generator needs: superpowers + ~/.agents skill trees, MCP definitions,
     and the agentmemory project memory (only if this machine has none, or --with-agentmemory)
  c. runs sync_to_hermes.py -> recreates all 15 profiles (agents/subagents from agents/*.md),
     plugins, routes, per-agent MCP sets, shared skill dirs, QA-browser + kanban settings
  c2. Hindsight memory: plugin + memory.provider on every profile (via the generator), then the
     bank is imported from hermes-state/hindsight/ (only if this machine has no bank yet, or --with-hindsight)
  d. restores memories (MEMORY.md / USER.md) of default + every profile, default SOUL.md,
     cron scripts, and recreates missing cron jobs from the backed-up definitions
     (existing different files are kept as *.bak-restore before being overwritten)
  e. installs the browser runtime (Chromium for the QA browser)
  f. runs health checks and prints what is still manual
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent                     # <harness>/hermes
HARNESS = HERE.parent
HERMES_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes"
STATE_REPO = HERMES_ROOT / "forge-harness" / "hermes-state"
STATE_SLUG = "trminhphuc15042002/hermes-state"
DRY = False


def say(msg: str) -> None:
    print(msg, flush=True)


def sh(cmd: list[str], check: bool = True, timeout: int = 900) -> subprocess.CompletedProcess:
    if DRY:
        say("   [dry] " + " ".join(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and cp.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed:\n{cp.stdout[-2000:]}\n{cp.stderr[-2000:]}")
    return cp


def place(src: Path, dst: Path) -> None:
    """Copy src -> dst, keeping an existing different dst as *.bak-restore."""
    if not src.exists():
        return
    if DRY:
        say(f"   [dry] restore {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.read_bytes() != src.read_bytes():
        shutil.copy2(dst, dst.with_name(dst.name + ".bak-restore"))
    shutil.copy2(src, dst)


# --------------------------------------------------------------------------- steps
def preflight() -> list[str]:
    problems = []
    for tool in ("hermes", "git", "gh"):
        if shutil.which(tool) is None:
            problems.append(f"`{tool}` not on PATH")
    if shutil.which("gh") and sh(["gh", "auth", "status"], check=False).returncode != 0 and not DRY:
        problems.append("GitHub CLI not logged in -> run `gh auth login`")
    if not (Path.home() / ".claude" / ".credentials.json").exists():
        problems.append("Claude CLI not logged in -> run `claude` and log in (all Forge models use it)")
    if not (Path.home() / ".config/opencode/opencode.json").exists() and not (HERE / "mcp-servers.json").exists():
        problems.append("no MCP definitions yet (opencode.json / hermes/mcp-servers.json) — they will be "
                        "taken from the hermes-state backup")
    env = HERMES_ROOT / ".env"
    text = env.read_text(encoding="utf-8-sig", errors="replace") if env.exists() else ""
    if "DEEPSEEK_API_KEY=" not in text and "HINDSIGHT_LLM_API_KEY=" not in text:
        problems.append("no DEEPSEEK_API_KEY in %LOCALAPPDATA%/hermes/.env — Hindsight memory is restored but "
                        "cannot learn new memories until you add it and run `hermes/hindsight_setup.py apply`")
    return problems


def fetch_state() -> None:
    say(f"-> hermes-state -> {STATE_REPO}")
    if (STATE_REPO / ".git").exists():
        sh(["git", "-C", str(STATE_REPO), "pull", "-q", "--ff-only"], check=False)
    else:
        STATE_REPO.parent.mkdir(parents=True, exist_ok=True)
        sh(["gh", "repo", "clone", STATE_SLUG, str(STATE_REPO), "--", "-q"])


def run_generator() -> None:
    say("-> sync_to_hermes.py (15 profiles, plugins, routes, MCP, skills, browser, kanban) — ~7 min")
    cmd = [sys.executable, str(HERE / "sync_to_hermes.py")] + (["--dry-run"] if DRY else [])
    cp = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace")
    if cp.returncode != 0:
        raise RuntimeError("sync_to_hermes.py failed (see output above)")


def restore_prereqs(with_agentmemory: bool) -> None:
    """Things the generator itself needs (run BEFORE sync_to_hermes.py) + project memory."""
    say("-> external skills, MCP definitions, project memory")
    # external skill trees (superpowers mirror + ~/.agents/skills) — only fill what is missing
    ext = STATE_REPO / "external-skills"
    for name, dst in (("superpowers", HERMES_ROOT / "forge-harness" / "superpowers-skills"),
                      ("agents-skills", Path.home() / ".agents" / "skills")):
        if (ext / name).is_dir() and not dst.exists():
            say(f"   + {dst}")
            if not DRY:
                shutil.copytree(ext / name, dst)
    snap = STATE_REPO / "mcp-servers.json"
    if snap.is_file() and not (HERE / "mcp-servers.json").exists():
        place(snap, HERE / "mcp-servers.json")
    restore_agentmemory(with_agentmemory)


def restore_agentmemory(force: bool) -> None:
    """Project memory (agentmemory KV store). Restored automatically when this machine has none;
    on a machine that already has memory only with --with-agentmemory (current data is kept as a .bak dir)."""
    src = STATE_REPO / "agentmemory"
    dst = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "agentmemory"
    if not (src / "state_store.db").is_dir():
        return
    has_data = (dst / "state_store.db").is_dir() and any((dst / "state_store.db").iterdir())
    if has_data and not force:
        say("   agentmemory: this machine already has memory data — kept (use --with-agentmemory to replace)")
        return
    say(f"   agentmemory: restoring project memory -> {dst}")
    if DRY:
        return
    cli = shutil.which("agentmemory")
    if cli:
        sh([cli, "stop"], check=False, timeout=60)
    dst.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name in ("state_store.db", "stream_store"):
        if (dst / name).exists():
            shutil.move(str(dst / name), str(dst / f"{name}.bak-{stamp}"))
        if (src / name).is_dir():
            shutil.copytree(src / name, dst / name)
    say("   agentmemory: restart it (open OpenCode/Hermes or run `agentmemory`) so the server loads the data")


def restore_hindsight(force: bool) -> None:
    """Hermes long-term memory: import the backed-up Hindsight bank into the local daemon."""
    src = STATE_REPO / "hindsight"
    if not src.is_dir():
        return
    say("-> Hindsight memory bank (first daemon start downloads the server, can take several minutes)")
    sh([sys.executable, str(HERE / "hindsight_setup.py"), "apply", "--no-install"], check=False)
    cmd = [sys.executable, str(HERE / "hindsight_setup.py"), "import", "--src", str(src)] + (["--force"] if force else [])
    cp = sh(cmd, check=False, timeout=1800)
    say("   " + ((cp.stdout or "") + (cp.stderr or "")).strip().replace("\n", "\n   ")[-800:])


def restore_profile_files() -> None:
    say("-> memories, SOUL.md, cron scripts")
    src_default = STATE_REPO / "default"
    for f in ("memories/MEMORY.md", "memories/USER.md", "SOUL.md"):
        place(src_default / f, HERMES_ROOT / f)
    if (src_default / "scripts").is_dir():
        for f in (src_default / "scripts").rglob("*"):
            if f.is_file():
                place(f, HERMES_ROOT / "scripts" / f.relative_to(src_default / "scripts"))
    for prof in sorted((STATE_REPO / "profiles").iterdir()) if (STATE_REPO / "profiles").is_dir() else []:
        home = HERMES_ROOT / "profiles" / prof.name
        if not home.exists():
            say(f"   ! profile {prof.name} is in the backup but not generated here — skipped "
                f"(create it with `hermes profile create {prof.name}` and rerun to restore its memories)")
            continue
        for f in ("memories/MEMORY.md", "memories/USER.md"):
            place(prof / f, home / f)
        # SOUL.md / config.yaml of harness profiles are regenerated from agents/*.md — not restored.


def restore_cron() -> None:
    jobs_file = STATE_REPO / "default" / "cron" / "jobs.json"
    if not jobs_file.exists():
        return
    wanted = json.loads(jobs_file.read_text(encoding="utf-8")).get("jobs", [])
    existing = sh(["hermes", "cron", "list"], check=False).stdout if not DRY else ""
    for job in wanted:
        name = job.get("name") or ""
        if name and name in existing:
            say(f"   cron '{name}' already exists — kept")
            continue
        sched = job.get("schedule_display") or (job.get("schedule") or {}).get("display")
        if not sched:
            say(f"   ! cron '{name}': no schedule in backup — skipped")
            continue
        cmd = ["hermes", "cron", "create", sched]
        if job.get("prompt") and not job.get("no_agent"):
            cmd.append(job["prompt"])
        if name:
            cmd += ["--name", name]
        if job.get("deliver"):
            cmd += ["--deliver", job["deliver"]]
        if job.get("script"):
            cmd += ["--script", job["script"]]
        if job.get("no_agent"):
            cmd.append("--no-agent")
        for skill in job.get("skills") or []:
            cmd += ["--skill", skill]
        if job.get("workdir"):
            cmd += ["--workdir", job["workdir"]]
        say(f"   + cron '{name}' ({sched})")
        sh(cmd, check=False)


def browser_runtime() -> None:
    say("-> browser runtime (Chromium used by the Forge QA browser)")
    sh(["hermes", "tools", "post-setup", "agent_browser"], check=False)


def health() -> None:
    say("-> health checks")
    if DRY:
        return
    checks = [
        ("profiles", ["hermes", "profile", "list"]),
        ("forge MCP", ["hermes", "-p", "forge", "mcp", "list"]),
        ("forge plugins", ["hermes", "-p", "forge", "plugins", "list"]),
        ("cron", ["hermes", "cron", "list"]),
    ]
    for label, cmd in checks:
        cp = sh(cmd, check=False, timeout=300)
        say(f"   {label}: {'ok' if cp.returncode == 0 else 'FAILED'}")
    cp = sh([sys.executable, str(HERE / "qa_browser.py"), "ensure"], check=False, timeout=60)
    say(f"   QA browser: {(cp.stdout or cp.stderr).strip()[:120]}")
    cp = sh(["hermes", "-p", "context-explorer", "chat", "-Q", "-q", "Reply with exactly: PONG"], check=False, timeout=300)
    say(f"   Claude via Hermes: {'ok' if 'PONG' in cp.stdout else 'FAILED — log in with `claude`'}")


def main() -> int:
    global DRY
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-generator", action="store_true", help="profiles already generated")
    ap.add_argument("--with-hindsight", action="store_true",
                    help="replace this machine's existing Hindsight bank with the backup")
    ap.add_argument("--with-agentmemory", action="store_true",
                    help="replace this machine's existing agentmemory data with the backup (old data kept as .bak)")
    a = ap.parse_args()
    DRY = a.dry_run
    t0 = time.time()

    problems = preflight()
    for p in problems:
        say(f"!! {p}")
    if any("not on PATH" in p or "GitHub CLI" in p for p in problems):
        say("Fix the items above and rerun.")
        return 2

    fetch_state()
    restore_prereqs(a.with_agentmemory)      # external skills + MCP defs the generator needs
    if not a.skip_generator:
        run_generator()                      # agents/subagents/plugins/routes/MCP/skills config
    restore_profile_files()                  # memories need the profiles to exist
    restore_hindsight(a.with_hindsight)      # Hermes long-term memory (Hindsight bank)
    restore_cron()
    browser_runtime()
    health()

    say(f"\nDone in {int(time.time() - t0)}s. Still manual (logins/secrets never live in git):")
    say("  - the MCP binaries must exist at the same paths as on the old machine (see hermes/mcp-servers.json;")
    say("    e.g. E:/opendesign/node24 for codegraph/agentmemory/figwright) — or edit that file and rerun the generator")
    say("  - agentmemory (OpenCode only) server must be running (http://localhost:3111) to serve the restored memory")
    say("  - Hindsight: DEEPSEEK_API_KEY in %LOCALAPPDATA%/hermes/.env, then `python hermes/hindsight_setup.py apply`; check with `... status`")
    say("  - Miro: `hermes -p forge mcp login miro`; per-project tools (GitLab `glab auth login`, Huly HULY_PAT) as needed")
    say("  - codegraph indexes are per repo: Forge runs `codegraph init -y` on first use of each repo")
    say("  - open Forge INSIDE the code repo (Desktop project folder) so worktree isolation works")
    return 0


if __name__ == "__main__":
    sys.exit(main())
