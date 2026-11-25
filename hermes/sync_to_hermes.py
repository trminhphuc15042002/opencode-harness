#!/usr/bin/env python3
"""Build / refresh the Hermes side of opencode-harness.

    python E:/config_harmess/hermes/sync_to_hermes.py            # apply
    python E:/config_harmess/hermes/sync_to_hermes.py --dry-run  # show the plan only
    python E:/config_harmess/hermes/sync_to_hermes.py --only worker-low arbiter

What it does (idempotent, rerun after editing agents/*.md):
  * one Hermes profile per agents/*.md (forge = coordinator, the rest = subagent routes)
  * SOUL.md = hermes/adapter-*.md + hermes/overrides/<agent>.md + the agent body
  * model.default / model.provider / agent.reasoning_effort from `model:` + `variant:`
  * forge-permissions.json from `permission:` + the per-agent MCP allowlist
    (enforced by plugins/forge-permissions, installed in every profile)
  * per-agent MCP set (AGENT_MCP) in each profile's config: used when the agent runs as a
    kanban card or directly; forge carries the trimmed union for delegate_task children
  * skills.external_dirs -> E:/config_harmess/skills (live) + mirrored superpowers skills;
    skills.create_dir -> E:/config_harmess/skills/hermes-learned (ALSO on the default profile)
  * forge: advanced-delegation profile_routes, worktree isolation, kanban toolset
  * ui-qa / ux-ui / forge: browser.cdp_url -> Forge QA browser (hermes/qa_browser.py)
  * long-term memory = Hindsight (hermes/hindsight_setup.py apply): plugin + memory.provider on
    default + every harness profile, one shared local bank. OpenCode uses the same bank via the `hindsight` MCP.

Stdlib only. On the default profile it only sets skills.external_dirs / skills.create_dir
and kanban.orchestrator_profile.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent          # E:/config_harmess
HERMES_DIR = HARNESS / "hermes"
AGENTS_DIR = HARNESS / "agents"
HERMES_ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes"
PROFILES_DIR = HERMES_ROOT / "profiles"
SHARED_DIR = HERMES_ROOT / "forge-harness"
SUPERPOWERS_SRC = Path.home() / ".config/opencode/node_modules/superpowers/skills"
SUPERPOWERS_DST = SHARED_DIR / "superpowers-skills"
OPENCODE_JSON = Path.home() / ".config/opencode/opencode.json"
COORDINATOR = "forge"
PROVIDER = "anthropic"
MAX_PARALLEL_CHILDREN = 3  # forge.md concurrency cap

SKILL_DIRS = [
    str(HARNESS / "skills").replace("\\", "/"),
    str(SUPERPOWERS_DST).replace("\\", "/"),
    str(Path.home() / ".agents/skills").replace("\\", "/"),
]
# Every skill Hermes creates or improves lands here — one shared, git-tracked place.
# FLAT on purpose: OpenCode only discovers skills/*/SKILL.md (one level), so a nested
# skills/hermes-learned/<name> would be invisible to it.
LEARNED_DIR = (HARNESS / "skills").as_posix()

QA_BROWSER_CDP = "http://127.0.0.1:9333"            # hermes/qa_browser.py
BROWSER_PROFILES = {COORDINATOR, "ui-qa", "ux-ui"}

# ---- MCP: which servers each agent gets, and the trimmed tool lists ------------------------
FIGWRIGHT_READ = ["ping", "get_selection", "get_document", "get_node", "get_nodes_info", "get_vector",
                  "get_metadata", "get_pages", "search_nodes", "scan_text_nodes", "scan_nodes_by_types",
                  "get_styles", "get_variable_defs", "get_local_components", "get_component_api",
                  "get_viewport", "get_fonts", "get_annotations", "get_reactions", "get_motion_styles",
                  "get_node_motion", "get_motion_context", "list_files", "use_file", "get_design_context",
                  "get_screenshot", "save_screenshots", "save_image_fills", "export_pdf", "analyze_project",
                  "scan_components", "component_map", "token_map", "icon_map", "design_diff"]
# "figwright" = read-only subset, "figwright+write" = full server.
# agentmemory is deliberately absent (retired 2026-11-16): Hermes uses Hindsight (memory provider,
# not MCP). apply_mcp() removes it from profiles that still carry it.
AGENT_MCP: dict[str, list[str]] = {
    COORDINATOR:        ["codegraph", "skillspector", "figwright", "miro"],
    "context-explorer": ["codegraph"],
    "brainstorm":       ["codegraph"],
    "brainstorm-low":   ["codegraph"],
    "plan-review":      ["codegraph"],
    "worker-low":       ["codegraph"],
    "worker-medium":    ["codegraph"],
    "worker-high":      ["codegraph"],
    "arbiter":          ["codegraph"],
    "cross-review":     ["codegraph", "miro"],
    "sentinel":         ["codegraph", "skillspector"],
    "agentgit":         [],
    "doc-writer":       ["miro"],
    "ux-ui":            ["figwright+write", "miro"],
    "ui-qa":            ["figwright"],
}
WORKER_OVERRIDE = {"worker-low", "worker-medium", "worker-high"}
NO_EXEC_CODE = WORKER_OVERRIDE | {"agentgit"}
FENCE_PROFILES = frozenset(WORKER_OVERRIDE | {"ui-qa", "arbiter", "sentinel", "cross-review"})  # not forge, not agentgit

DRY = False


# --------------------------------------------------------------------------- parsing
def parse_scalar(raw: str):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """Minimal YAML subset used by agents/*.md: scalars and nested mappings (2-space indent)."""
    text = text.lstrip("\ufeff")
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    root: dict = {}
    stack: list[tuple[int, dict]] = [(-1, root)]
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        km = re.match(r'^\s*("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^:]+?)\s*:\s*(.*)$', line)
        if not km:
            continue
        key, val = parse_scalar(km.group(1)), km.group(2)
        while stack and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if val.strip() == "":
            child: dict = {}
            parent[key] = child
            stack.append((indent, child))
        else:
            parent[key] = parse_scalar(val)
    return root, m.group(2)


def hermes_model(oc_model: str) -> str:
    """claude-code/claude-sonnet-5-5[1m] -> claude-sonnet-5-5"""
    name = oc_model.split("/", 1)[-1]
    return re.sub(r"\[[^\]]*\]$", "", name).strip()


def describe(agent: dict) -> str:
    desc = str(agent.get("description", "")).strip()
    return desc if len(desc) <= 300 else desc[:297] + "..."


# --------------------------------------------------------------------------- hermes cli
def run(args: list[str], check: bool = True, timeout: int = 180) -> subprocess.CompletedProcess:
    if DRY:
        print("   [dry] hermes", " ".join(args))
        return subprocess.CompletedProcess(args, 0, "", "")
    cp = subprocess.run(["hermes", *args], capture_output=True, text=True, encoding="utf-8",
                        errors="replace", timeout=timeout)
    if check and cp.returncode != 0:
        raise RuntimeError(f"hermes {' '.join(args)} failed:\n{cp.stdout}\n{cp.stderr}")
    return cp


def cfg_set(profile: str, key: str, value) -> None:
    val = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    # Re-setting an existing mapping (e.g. mcp_servers.<name>) needs --force; it replaces only that key.
    force = ["--force"] if isinstance(value, dict) else []
    run(["-p", profile, "config", "set", *force, key, val])


_CREATE_LOCK = threading.Lock()


def ensure_profile(name: str, description: str) -> bool:
    # Serialised + retried: parallel `profile create` races on Windows (staging-dir rename → WinError 5).
    with _CREATE_LOCK:
        if (PROFILES_DIR / name / "config.yaml").exists():
            return False
        for leftover in PROFILES_DIR.glob(f".{name}.staging-*"):
            shutil.rmtree(leftover, ignore_errors=True)
        last: Exception | None = None
        for attempt in range(4):
            try:
                run(["profile", "create", name, "--no-alias", "--description", description[:200]])
                return True
            except RuntimeError as exc:
                last = exc
                if (PROFILES_DIR / name / "config.yaml").exists():
                    return True
                time.sleep(2 + attempt * 2)
        raise last  # type: ignore[misc]


def write(path: Path, content: str) -> None:
    if DRY:
        print(f"   [dry] write {path} ({len(content)} chars)")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- pieces
def permission_policy(name: str, perm: dict, known_mcp: list[str]) -> dict:
    edit = perm.get("edit", "allow") if isinstance(perm, dict) else "allow"
    shell = perm.get("shell", perm.get("bash", "allow")) if isinstance(perm, dict) else "allow"
    allowed = sorted({s.split("+")[0] for s in AGENT_MCP.get(name, [])})
    policy = {"agent": name, "edit": edit, "shell": shell, "mcp": allowed, "mcp_known": sorted(known_mcp),
              "_source": f"agents/{name}.md"}
    if name in WORKER_OVERRIDE:
        policy["guard"] = True
    if name in FENCE_PROFILES:
        policy["base_fence"] = True
    if name in NO_EXEC_CODE:
        policy["deny_tools"] = ["execute_code", "browser_exec"]
    return policy


def soul_for(name: str, body: str, policy: dict) -> str:
    if name == COORDINATOR:
        header = (HERMES_DIR / "adapter-forge.md").read_text(encoding="utf-8")
    else:
        shell = policy["shell"] if isinstance(policy["shell"], str) else "allowlist (" + ", ".join(
            f"{k}={v}" for k, v in policy["shell"].items()) + ")"
        header = (HERMES_DIR / "adapter-subagent.md").read_text(encoding="utf-8").format(
            name=name, edit=policy["edit"], shell=shell)
    extra = ""
    for ov in (["_worker"] if name in WORKER_OVERRIDE else []) + [name]:
        f = HERMES_DIR / "overrides" / f"{ov}.md"
        if f.exists():
            extra += f.read_text(encoding="utf-8")
    if extra:
        extra += "---\n\n"
    stamp = f"<!-- generated by hermes/sync_to_hermes.py from agents/{name}.md — edit the source, not this file -->\n"
    return stamp + header + extra + body.lstrip()


def mirror_superpowers() -> None:
    if not SUPERPOWERS_SRC.is_dir():
        print(f"!! superpowers skills not found at {SUPERPOWERS_SRC} — skipped")
        return
    print(f"-> mirror superpowers skills -> {SUPERPOWERS_DST}")
    if DRY:
        return
    if SUPERPOWERS_DST.exists():
        shutil.rmtree(SUPERPOWERS_DST)
    shutil.copytree(SUPERPOWERS_SRC, SUPERPOWERS_DST,
                    ignore=shutil.ignore_patterns("node_modules", "__pycache__", ".git"))


MCP_SNAPSHOT = HERMES_DIR / "mcp-servers.json"   # Hermes keeps working without OpenCode installed


def mcp_servers_from_opencode() -> dict:
    """MCP definitions: from ~/.config/opencode/opencode.json when present (and snapshot them to
    hermes/mcp-servers.json), otherwise from that snapshot — so a new machine needs no OpenCode."""
    if not OPENCODE_JSON.exists():
        if MCP_SNAPSHOT.exists():
            print(f"-> MCP definitions from {MCP_SNAPSHOT.name} (no opencode.json on this machine)")
            return json.loads(MCP_SNAPSHOT.read_text(encoding="utf-8"))
        print("!! no opencode.json and no hermes/mcp-servers.json — MCP servers skipped")
        return {}
    data = json.loads(OPENCODE_JSON.read_text(encoding="utf-8"))
    out: dict = {}
    for name, spec in (data.get("mcp") or {}).items():
        if spec.get("enabled") is False:
            continue
        if spec.get("type") == "remote":
            out[name] = {"url": spec["url"], "auth": "oauth"}
        else:
            cmd = list(spec.get("command") or [])
            if not cmd:
                continue
            entry: dict = {"command": cmd[0], "args": cmd[1:]}
            env = spec.get("environment") or {}
            if env:
                entry["env"] = env
            out[name] = entry
    if out and not DRY:
        MCP_SNAPSHOT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return out


def mcp_spec_for(server: str, base: dict) -> dict:
    """Base spec from opencode.json + this harness's tool trimming."""
    name, _, mode = server.partition("+")
    spec = json.loads(json.dumps(base[name]))
    if name == "figwright" and mode != "write":
        spec["tools"] = {"include": FIGWRIGHT_READ, "resources": False, "prompts": False}
    return spec


def configured_mcp(profile: str) -> set[str]:
    cfg = PROFILES_DIR / profile / "config.yaml"
    if not cfg.exists():
        return set()
    text, found, inside = cfg.read_text(encoding="utf-8"), set(), False
    for line in text.splitlines():
        if line.startswith("mcp_servers:"):
            inside = True
            continue
        if inside:
            if line and not line.startswith(" "):
                break
            m = re.match(r"^  ([A-Za-z0-9._-]+):\s*$", line)
            if m:
                found.add(m.group(1))
    return found


def apply_mcp(profile: str, base: dict) -> None:
    wanted = [s for s in AGENT_MCP.get(profile, []) if s.split("+")[0] in base]
    for server in wanted:
        cfg_set(profile, f"mcp_servers.{server.split('+')[0]}", mcp_spec_for(server, base))
    stale = configured_mcp(profile) & set(base) - {s.split("+")[0] for s in wanted}
    for server in sorted(stale):
        run(["-p", profile, "mcp", "remove", server], check=False)


def install_permission_plugin(profile: str) -> None:
    """forge-permissions must live in EVERY harness profile: Hermes caches one plugin manager per
    profile home, and a profile-routed subagent only sees its own profile's plugins."""
    src = HERMES_DIR / "plugins" / "forge-permissions"
    dst = PROFILES_DIR / profile / "plugins" / "forge-permissions"
    if not DRY:
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(HARNESS / "tools" / "guard" / "guard.py", dst / "guard.py")  # the repo keeps only a stub there
    run(["-p", profile, "plugins", "enable", "forge-permissions"], check=False)


def install_plugins(subagents: list[tuple[str, str]]) -> None:
    p = COORDINATOR
    plugins_dir = PROFILES_DIR / p / "plugins"
    # 1) advanced-delegation (official catalog)
    if not (plugins_dir / "advanced-delegation").exists():
        print("-> install advanced-delegation into forge")
        run(["-p", p, "plugins", "install", "advanced-delegation", "--enable"], check=False)
    # 2) delegation routing
    cfg_set(p, "delegation.backend", "profile_routes")
    cfg_set(p, "delegation.backends.profile_routes.profiles",
            [{"name": n, "description": d} for n, d in subagents])
    cfg_set(p, "delegation.max_concurrent_children", MAX_PARALLEL_CHILDREN)
    cfg_set(p, "delegation.max_spawn_depth", 1)
    cfg_set(p, "delegation.worktree_isolation", True)
    # 3) kanban: forge is the board orchestrator
    run(["-p", p, "tools", "enable", "kanban"], check=False)


def configure_default_profile() -> None:
    """Default profile: share the harness skills + learned-skill location, point kanban at forge."""
    print("-> default profile: shared skills dirs, create_dir, kanban.orchestrator_profile=forge")
    current = run(["config", "get", "skills.external_dirs"], check=False).stdout
    dirs = [d.strip()[2:].strip() for d in current.splitlines() if d.strip().startswith("- ")]
    merged = dirs + [d for d in SKILL_DIRS if d not in dirs]
    if merged != dirs:
        run(["config", "set", "skills.external_dirs", json.dumps(merged)])
    run(["config", "set", "skills.create_dir", LEARNED_DIR])
    run(["config", "set", "kanban.orchestrator_profile", COORDINATOR])
    run(["config", "set", "browser.cdp_url", QA_BROWSER_CDP])
    run(["config", "set", "browser.allow_private_urls", "true"])


def apply_hindsight(profiles: list[str]) -> None:
    """Hindsight memory provider on these profiles (plugin, memory.provider, shared config, LLM key)."""
    print(f"-> hindsight memory on {len(profiles)} profile(s)")
    cmd = [sys.executable, str(HERMES_DIR / "hindsight_setup.py"), "apply", "--only", *profiles]
    if DRY:
        print("   [dry] " + " ".join(cmd))
        return
    cp = subprocess.run(cmd, text=True, encoding="utf-8", errors="replace")
    if cp.returncode != 0:
        print("!! hindsight_setup.py apply failed (see above)")


def build_profile(name: str, meta: dict, body: str, mcp_base: dict) -> str:
    lines = [f"== {name}"]
    model = hermes_model(str(meta.get("model", "")))
    effort = str(meta.get("variant", "medium")).strip() or "medium"
    policy = permission_policy(name, meta.get("permission") or {}, list(mcp_base))
    created = ensure_profile(name, describe(meta))
    lines.append(f"   profile {'created' if created else 'exists'} · {PROVIDER}/{model} · effort={effort} "
                 f"· edit={policy['edit']} · shell={'rules' if isinstance(policy['shell'], dict) else policy['shell']}"
                 f" · mcp={','.join(AGENT_MCP.get(name, [])) or '-'}")
    home = PROFILES_DIR / name
    write(home / "SOUL.md", soul_for(name, body, policy))
    write(home / "forge-permissions.json", json.dumps(policy, indent=2, ensure_ascii=False) + "\n")
    install_permission_plugin(name)
    cfg_set(name, "model.provider", PROVIDER)
    cfg_set(name, "model.default", model)
    cfg_set(name, "agent.reasoning_effort", effort)
    cfg_set(name, "skills.external_dirs", SKILL_DIRS)
    cfg_set(name, "skills.create_dir", LEARNED_DIR)
    if name in BROWSER_PROFILES:
        cfg_set(name, "browser.cdp_url", QA_BROWSER_CDP)
        cfg_set(name, "browser.allow_private_urls", True)
    apply_mcp(name, mcp_base)
    return "\n".join(lines)


def main() -> int:
    global DRY
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*", help="only these agent names")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--skip-default", action="store_true", help="do not touch the default profile")
    a = ap.parse_args()
    DRY = a.dry_run
    if shutil.which("hermes") is None:
        print("hermes CLI not on PATH", file=sys.stderr)
        return 2

    agents: dict[str, tuple[dict, str]] = {}
    for f in sorted(AGENTS_DIR.glob("*.md")):
        meta, body = parse_frontmatter(f.read_text(encoding="utf-8"))
        if not meta.get("model"):
            print(f"!! {f.name}: no model in frontmatter — skipped")
            continue
        agents[f.stem] = (meta, body)
    if COORDINATOR not in agents:
        print("agents/forge.md missing", file=sys.stderr)
        return 2

    subagents = [(n, describe(m)) for n, (m, _) in agents.items()
                 if n != COORDINATOR and str(m.get("mode", "subagent")) == "subagent"]
    targets = [n for n in agents if not a.only or n in a.only]

    mirror_superpowers()
    if not DRY:
        Path(LEARNED_DIR).mkdir(parents=True, exist_ok=True)
    mcp_base = mcp_servers_from_opencode()
    # forge first (it owns the plugins), then subagents in parallel
    if COORDINATOR in targets:
        print(build_profile(COORDINATOR, *agents[COORDINATOR], mcp_base))
        install_plugins(subagents)
    rest = [n for n in targets if n != COORDINATOR]
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as pool:
        for out in pool.map(lambda n: build_profile(n, *agents[n], mcp_base), rest):
            print(out)
    if not a.skip_default and not a.only:
        configure_default_profile()
    apply_hindsight(targets + ([] if a.skip_default or a.only else ["default"]))
    print(f"\nDone: {len(targets)} profile(s). Routes on forge: {', '.join(n for n, _ in subagents)}")
    print("Start Forge with:  hermes -p forge   (or pick profile 'forge' in the desktop app)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
