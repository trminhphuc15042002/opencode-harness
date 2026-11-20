#!/usr/bin/env python3
"""Pre-push gate for a ticket worktree: scope, sensitive paths and the UI-QA verdict.

Usage: python E:/config_harmess/tools/forge_gate.py --repo <worktree> <baseline> <head>

Reads `<repo>/.forge/task.md` (the frozen brief). Exit 0 prints FORGE_GATE_PASS, exit 1 prints one
finding per line, exit 2 is a usage/git error. It fails closed: a missing task file, a Mandate
without Files/area, or an unreadable UI-QA verdict is a finding, never a pass.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forge_guard", ROOT / "hermes" / "plugins" / "forge-permissions" / "guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

TASK_FILE = ".forge/task.md"
UI_QA_FILE = ".forge/ui-qa.md"
# Changing these needs the brief's "Protected changes allowed" line (the NACC-37 lesson:
# migration, Dockerfile, compose and an ADR slipped into a restyle ticket).
SENSITIVE = (
    "**/migrations/**", "**/migration/**", "schema.prisma", "*.sql",
    "dockerfile", "dockerfile.*", "*.dockerfile", "docker-compose*.yml", "docker-compose*.yaml",
    "compose.yml", "compose.yaml", "compose.*.yml", "compose.*.yaml",
    ".github/**", ".gitlab-ci.yml", ".gitlab/**", "**/adr/**", "adr-*.md",
    "**/alembic/versions/**", "**/db/changelog/**", "containerfile", "containerfile.*",
)
UI_FILES = ("*.tsx", "*.jsx", "*.vue", "*.svelte", "*.css", "*.scss", "*.sass", "*.less", "*.html",
            "tailwind.config.*", "theme.*", "*.styles.ts", "*.styles.js")


def _mandate_field(mandate: str, label: str) -> "str | None":
    # Exact label, optionally followed by a "(...)" hint: "- UI/UX notes:" must not read as "- UI:".
    m = re.search(rf"^- {re.escape(label)}(?:[ \t]*\([^)\n]*\))?:[ \t]*(.*)$", mandate, re.M)
    return m.group(1).strip() if m else None


def _split_list(value: "str | None") -> "list[str]":
    if not value or value.strip().lower() in ("", "none", "-", "n/a"):
        return []
    return [p.strip().strip("`").strip() for p in value.split(",") if p.strip().strip("`").strip()]


def parse_task(text: str) -> dict:
    parts = re.split(r"^## Mandate[ \t]*$", text, maxsplit=1, flags=re.M)
    if len(parts) < 2:
        return {"error": "task file has no '## Mandate' section"}
    mandate = re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0]
    ui = _mandate_field(mandate, "UI")
    return {
        "scope": _split_list(_mandate_field(mandate, "Files/area")),
        "allow": _split_list(_mandate_field(mandate, "Protected changes allowed")),
        # Only an exact "no" turns the UI gate off; "no Figma: <path>" or anything else is UI work.
        "ui_line": ui is not None and ui != "",
        "ui_declared": (ui or "").strip().strip("`").lower() != "no",
        "ui_waived": _mandate_field(mandate, "UI gate waived"),
    }


def check_ui_qa(repo: str, head_sha: str) -> "list[tuple[str, str, int, str]]":
    path = os.path.join(repo, UI_QA_FILE)
    if not os.path.isfile(path):
        return [("ui-qa-missing", UI_QA_FILE, 0, "UI changed but no ui-qa verdict file; run ui-qa against Figma first")]
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    verdict = re.search(r"^Verdict:[ \t]*(\S+)", text, re.M | re.I)
    sha = re.search(r"^SHA:[ \t]*([0-9a-f]{7,40})\b", text, re.M | re.I)
    out = []
    if not verdict or verdict.group(1).lower() != "pass":
        out.append(("ui-qa-not-pass", UI_QA_FILE, 0, f"verdict is {verdict.group(1) if verdict else 'missing'}, needs pass"))
    if not sha or not head_sha.startswith(sha.group(1).lower()):
        out.append(("ui-qa-stale", UI_QA_FILE, 0, f"verdict SHA {sha.group(1) if sha else 'missing'} is not HEAD {head_sha[:12]}; re-run ui-qa"))
    return out


def run(repo: str, baseline: str, head: str) -> "list[tuple[str, str, int, str]]":
    task_path = os.path.join(repo, TASK_FILE)
    if not os.path.isfile(task_path):
        return [("no-task", TASK_FILE, 0, "no frozen brief; the gate cannot know the scope")]
    task = parse_task(Path(task_path).read_text(encoding="utf-8", errors="replace"))
    if "error" in task:
        return [("no-task", TASK_FILE, 0, task["error"])]
    findings = []
    if not task["scope"]:
        findings.append(("no-scope", TASK_FILE, 0, "Mandate has no Files/area globs"))
    for glob in task["scope"]:
        if "{" in glob or "}" in glob:
            findings.append(("bad-scope", TASK_FILE, 0, f"brace glob {glob!r} is not supported; list each glob, comma-separated"))
    if not task["ui_line"]:
        findings.append(("no-ui-line", TASK_FILE, 0, "Mandate has no 'UI:' line (no | yes — Figma: ... | yes — no Figma: <path>)"))
    for ref in (baseline, head):
        if ref.startswith("-"):
            raise guard._CliError(f"{ref}: invalid revision")
    head_sha = guard._git(repo, "rev-parse", "--verify", "--quiet", head + "^{commit}").decode().strip()
    # A branch name as baseline may have moved on; diff from where this branch left it.
    base_sha = guard._git(repo, "merge-base", baseline + "^{commit}", head_sha).decode().strip()
    findings += guard.scan_diff(repo, base_sha, head_sha, task["allow"], scope=task["scope"])

    changed = guard._name_status(guard._git(repo, "diff", "--name-status", "-M", "-z", "--no-ext-diff", base_sha, head_sha))
    allowed = {guard._norm_rel(a) for a in task["allow"]}
    sensitive = [guard._normalize_glob(g) for g in SENSITIVE]
    ui_globs = [guard._normalize_glob(g) for g in UI_FILES]
    ui_changed = False
    for _, old, new in changed:
        for path in dict.fromkeys((old, new)):
            norm = guard._norm_rel(path)
            hit = guard._matches_any(sensitive, norm)
            if hit and norm not in allowed:
                findings.append(("sensitive-path", path, 0, f"matches {hit!r}; needs 'Protected changes allowed' in the brief"))
            if guard._matches_any(ui_globs, norm) and not guard.is_test_path(path):
                ui_changed = True
    if (ui_changed or task["ui_declared"]) and not task["ui_waived"]:
        findings += check_ui_qa(repo, head_sha)
    return findings


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="forge_gate.py", description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
    parser.add_argument("baseline")
    parser.add_argument("head")
    ns = parser.parse_args(argv)
    try:
        findings = run(ns.repo, ns.baseline, ns.head)
    except guard._CliError as exc:
        print(f"forge_gate: {exc}", file=sys.stderr)
        return 2
    for rule, path, line, message in findings:
        print(f"{rule} {path}:{line} {message}")
    if findings:
        return 1
    print("FORGE_GATE_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
