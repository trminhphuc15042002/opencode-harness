#!/usr/bin/env python3
"""Check a ticket's work split before parallel implementers start, and print the waves.

Usage: python E:/config_harmess/tools/split_check.py --repo <ticket worktree> [--split .forge/split.md] [--max-parallel 4]

The split file has a `## Slices` Markdown table:

| id | tier | files | depends_on | verify |
|---|---|---|---|---|
| S1 | medium | apps/web/src/a/**, packages/x/y.ts | - | pnpm vitest run a |

Fails (exit 1) on: duplicate or missing ids, unknown tier, a slice without files, an unknown or
circular dependency, two slices whose globs match the same tracked file, and a shared file
(lockfile, package.json, migrations, route/i18n/barrel index) claimed by more than one slice.
Globs that only overlap by prefix (no tracked file matches both yet) are warnings, because new
files could still collide. Exit 0 prints SPLIT_PASS and the waves (dependency levels, at most
--max-parallel slices each). Exit 2 is a usage or git error.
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

TIERS = {"low", "medium", "high"}
SHARED = (
    "package.json", "pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb",
    "**/migrations/**", "**/drizzle/**", "schema.prisma",
    "**/i18n/**", "**/locales/**", "index.ts", "index.tsx", "routes.ts", "router.ts",
    "tailwind.config.*", "tsconfig.json", ".env.example",
)


def parse_split(text: str) -> "list[dict] | str":
    parts = re.split(r"^## Slices[ \t]*$", text, maxsplit=1, flags=re.M)
    if len(parts) < 2:
        return "split file has no '## Slices' section"
    rows = [ln.strip() for ln in parts[1].splitlines() if ln.strip().startswith("|")]
    if len(rows) < 3:
        return "the '## Slices' table has no slice rows"
    head = [c.strip().lower() for c in rows[0].strip("|").split("|")]
    need = ["id", "tier", "files", "depends_on", "verify"]
    if [h for h in need if h not in head]:
        return f"table header must have columns {need}"
    out = []
    for row in rows[2:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if len(cells) != len(head):
            return f"row has {len(cells)} cells, header has {len(head)}: {row}"
        r = dict(zip(head, cells))
        split = lambda v: [p.strip().strip("`").strip() for p in v.split(",") if p.strip().strip("`").strip() not in ("", "-", "none")]
        out.append({"id": r["id"].strip("`"), "tier": r["tier"].strip("`").lower(), "files": split(r["files"]),
                    "deps": split(r["depends_on"]), "verify": r["verify"]})
    return out


def _prefix(glob: str) -> str:
    m = re.search(r"[*?\[]", glob)
    return glob[: m.start()] if m else glob


def check(repo: str, slices: "list[dict]", max_parallel: int):
    errors, warnings = [], []
    ids = [s["id"] for s in slices]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"duplicate-id {i}")
    by_id = {s["id"]: s for s in slices}
    for s in slices:
        if not s["id"]:
            errors.append("missing-id in a row")
        if s["tier"] not in TIERS:
            errors.append(f"bad-tier {s['id']}: {s['tier']!r} (low|medium|high)")
        if not s["files"]:
            errors.append(f"no-files {s['id']}")
        for g in s["files"]:
            if "{" in g or "}" in g:
                errors.append(f"bad-glob {s['id']}: brace glob {g!r} is not supported")
        for d in s["deps"]:
            if d not in by_id:
                errors.append(f"unknown-dependency {s['id']} -> {d}")

    tracked = [p for p in guard._git(repo, "ls-files", "-z").decode("utf-8", "replace").split("\0") if p]
    norm = {p: guard._norm_rel(p) for p in tracked}
    globs = {s["id"]: [guard._normalize_glob(g) for g in s["files"]] for s in slices}
    owners: "dict[str, list[str]]" = {}
    for p, n in norm.items():
        for sid, gl in globs.items():
            if gl and guard._matches_any(gl, n):
                owners.setdefault(p, []).append(sid)
    shared = [guard._normalize_glob(g) for g in SHARED]
    clashes: "dict[tuple, list[str]]" = {}
    for p, who in owners.items():
        if len(who) > 1:
            clashes.setdefault(tuple(sorted(who)), []).append(p)
    for who, paths in sorted(clashes.items()):
        kind = "shared-file" if any(guard._matches_any(shared, norm[p]) for p in paths) else "overlap"
        errors.append(f"{kind} {' & '.join(who)}: {len(paths)} file(s), e.g. {paths[0]}")
    for i, a in enumerate(slices):
        for b in slices[i + 1:]:
            if tuple(sorted((a["id"], b["id"]))) in clashes:
                continue
            for ga in globs[a["id"]]:
                for gb in globs[b["id"]]:
                    pa, pb = _prefix(ga), _prefix(gb)
                    if (pa.startswith(pb) or pb.startswith(pa)) and (pa != ga or pb != gb):
                        warnings.append(f"possible-overlap {a['id']} & {b['id']}: {ga!r} vs {gb!r} (no tracked file in both yet)")

    waves, done, left = [], set(), {s["id"]: set(s["deps"]) & set(by_id) for s in slices}
    while left:
        ready = sorted(i for i, d in left.items() if d <= done)
        if not ready:
            errors.append(f"dependency-cycle among {', '.join(sorted(left))}")
            break
        for k in range(0, len(ready), max_parallel):
            waves.append(ready[k:k + max_parallel])
        done.update(ready)
        for i in ready:
            del left[i]
    return errors, warnings, waves


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="split_check.py", description=__doc__.splitlines()[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--split", default=".forge/split.md")
    ap.add_argument("--max-parallel", type=int, default=4)
    ns = ap.parse_args(argv)
    path = ns.split if os.path.isabs(ns.split) else os.path.join(ns.repo, ns.split)
    if not os.path.isfile(path):
        print(f"split_check: {path} not found", file=sys.stderr)
        return 2
    slices = parse_split(Path(path).read_text(encoding="utf-8", errors="replace"))
    if isinstance(slices, str):
        print(f"bad-split {slices}")
        return 1
    try:
        errors, warnings, waves = check(ns.repo, slices, max(1, ns.max_parallel))
    except guard._CliError as exc:
        print(f"split_check: {exc}", file=sys.stderr)
        return 2
    for w in warnings:
        print(f"warning {w}")
    for e in errors:
        print(e)
    if errors:
        return 1
    tiers = {s["id"]: s["tier"] for s in slices}
    for n, wave in enumerate(waves):
        print(f"wave {n}: " + ", ".join(f"{i}({tiers[i]})" for i in wave))
    print("SPLIT_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
