#!/usr/bin/env python3
"""Check a ticket's work split before parallel implementers start, and print the waves.

Usage: python E:/config_harmess/tools/split_check.py --repo <ticket worktree> [--split .forge/split.md] [--max-parallel 4]

The split file has a `## Slices` Markdown table:

| id | tier | files | depends_on | verify |
|---|---|---|---|---|
| S1 | medium | apps/web/src/a/**, packages/x/y.ts | - | pnpm vitest run a |

An optional sixth column `api` marks the API-first order: `produces AC1, AC3` (the slice captures the live API evidence for
those ACs) or `needs AC1, AC3` (the slice is built from that evidence; without ACs: from any producer); `-` for neither.

Fails (exit 1) on: duplicate or missing ids, unknown tier, a slice without files, an unknown or
circular dependency, two slices whose globs could match the same path (tracked or not yet created,
decided by intersecting the globs), a shared file (lockfile, package.json, route/i18n/barrel index)
claimed by more than one slice, two slices adding to one migrations/drizzle/i18n/locales folder, and a `needs` slice
that does not depend (directly or through others, so it lands in a later wave) on a slice that `produces` the same ACs.
Exit 0 prints SPLIT_PASS and the waves (at most --max-parallel slices each, filled greedily).
Exit 2 is a usage or git error.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forge_guard", ROOT / "tools" / "guard" / "guard.py")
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
    text = text.lstrip("\ufeff")  # PowerShell 5 writes a BOM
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
        api = _parse_api(r.get("api", "-"))
        if isinstance(api, str):
            return f"slice {r['id']}: {api}"
        split = lambda v: [p.strip().strip("`").strip() for p in v.split(",") if p.strip().strip("`").strip() not in ("", "-", "none")]
        out.append({"id": r["id"].strip("`"), "tier": r["tier"].strip("`").lower(), "files": split(r["files"]),
                    "deps": split(r["depends_on"]), "verify": r["verify"], "api": api})
    return out


def _parse_api(cell: str) -> "dict | str | None":
    """`produces AC1, AC3` / `needs AC1` / `needs` -> {"kind", "acs"}; `-` or empty -> None; anything else -> why not."""
    cell = cell.strip().strip("`").strip()
    if cell.lower() in ("", "-", "none"):
        return None
    m = re.fullmatch(r"(produces|needs)(?:[ ]+(.+))?", cell, re.I)
    items = [i.strip().strip("`") for i in m[2].split(",")] if m and m[2] else []
    if not m or any(not re.fullmatch(r"AC\d+", i, re.I) for i in items):
        return f"api cell {cell!r} must be 'produces AC1, AC3', 'needs AC1, AC3', 'needs' or '-'"
    return {"kind": m[1].lower(), "acs": sorted({int(i[2:]) for i in items})}


def _api_order(slices: "list[dict]", by_id: "dict[str, dict]") -> "list[str]":
    """A `needs` slice must reach a `produces` slice for each of its ACs through depends_on (so it runs in a later wave)."""
    producers = [s for s in slices if (s.get("api") or {}).get("kind") == "produces"]
    errors = []

    def reach(start: str) -> "set[str]":
        seen, todo = set(), list(by_id[start]["deps"])
        while todo:
            d = todo.pop()
            if d in by_id and d not in seen:
                seen.add(d)
                todo += by_id[d]["deps"]
        return seen

    for s in slices:
        mark = s.get("api")
        if not mark or mark["kind"] != "needs":
            continue
        before = reach(s["id"])
        wanted = mark["acs"] or [None]
        for n in wanted:
            makers = [p["id"] for p in producers if n is None or not p["api"]["acs"] or n in p["api"]["acs"]]
            what = f"AC{n}" if n else "its API"
            if not makers:
                errors.append(f"api-evidence-order {s['id']}: needs API evidence for {what} but no slice 'produces' it; add the back-end slice first")
            elif not before & set(makers):
                errors.append(f"api-evidence-order {s['id']}: needs API evidence for {what} but does not depend on {', '.join(makers)}; "
                              "put it in depends_on so it comes in a later wave")
    return errors


SHARED_DIRS = {"migrations", "migration", "drizzle", "i18n", "locales"}


def _norm_glob(glob: str) -> str:
    g = guard._normalize_glob(glob)
    g = re.sub(r"/+", "/", g)
    g = re.sub(r"(^|/)\./", r"\1", g)
    while g.startswith("./"):
        g = g[2:]
    return g


def _segments(glob: str) -> "list[str]":
    # Same reading as the diff scan: a glob without "/" matches the file name anywhere.
    return glob.split("/") if "/" in glob else ["**", glob]


def _seg_meet(p: str, q: str) -> bool:
    """Exact: can one path segment match both patterns? "*" = any run, "?" = one char, everything else
    (including "[") literal. Walks the product of the two patterns: a shared string is built one char
    at a time, and "*" may also match the empty string."""
    memo: dict = {}

    def go(i: int, j: int) -> bool:
        if (i, j) in memo:
            return memo[(i, j)]
        memo[(i, j)] = False  # cycle guard; a self-loop never helps reach the end
        a = p[i] if i < len(p) else None
        b = q[j] if j < len(q) else None
        r = a is None and b is None
        if not r and a == "*":
            r = go(i + 1, j)
        if not r and b == "*":
            r = go(i, j + 1)
        if not r and a is not None and b is not None and (a in "*?" or b in "*?" or a == b):
            ni, nj = (i if a == "*" else i + 1), (j if b == "*" else j + 1)
            if (ni, nj) != (i, j):
                r = go(ni, nj)
        memo[(i, j)] = r
        return r

    return go(0, 0)


def _globs_meet(a: str, b: str) -> bool:
    """True when some path matches both globs ("**" = zero or more whole segments)."""
    A, B = _segments(a), _segments(b)
    memo: dict = {}

    def go(i: int, j: int) -> bool:
        if (i, j) in memo:
            return memo[(i, j)]
        if i == len(A) and j == len(B):
            r = True
        elif i < len(A) and A[i] == "**":
            r = go(i + 1, j) or (j < len(B) and go(i, j + 1))
        elif j < len(B) and B[j] == "**":
            r = go(i, j + 1) or (i < len(A) and go(i + 1, j))
        elif i == len(A) or j == len(B):
            r = False
        else:
            r = _seg_meet(A[i], B[j]) and go(i + 1, j + 1)
        memo[(i, j)] = r
        return r

    return go(0, 0)


def _shared_dir(glob: str) -> "str | None":
    """'packages/*/drizzle/0012_x.sql' -> 'packages/*/drizzle': new files there can collide (numbering, keys)."""
    segs = _segments(glob)
    for k, seg in enumerate(segs[:-1]):
        if seg in SHARED_DIRS:
            return "/".join(segs[: k + 1])
    return None


def _first_meeting(xs, ys) -> "tuple[str, str] | None":
    for x in xs:
        for y in ys:
            if _globs_meet(x, y):
                return x, y
    return None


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
            if any("**" in seg and seg != "**" for seg in g.replace(chr(92), "/").split("/")):
                errors.append(f"bad-glob {s['id']}: {g!r} has '**' inside a segment (it spans '/'); use '**' only as a whole segment, e.g. 'src/**/*.ts'")
            if "{" in g or "}" in g:
                errors.append(f"bad-glob {s['id']}: brace glob {g!r} is not supported")
            if ".." in g.replace(chr(92), "/").split("/") or g.startswith(("/", chr(92))) or re.match(r"^[A-Za-z]:", g):
                errors.append(f"bad-glob {s['id']}: {g!r} must be repo-relative and stay inside the repo")
        for d in s["deps"]:
            if d not in by_id:
                errors.append(f"unknown-dependency {s['id']} -> {d}")

    errors += _api_order(slices, by_id)

    tracked = [p for p in guard._git(repo, "ls-files", "-z").decode("utf-8", "replace").split("\0") if p]
    norm = {p: guard._norm_rel(p) for p in tracked}
    globs = {s["id"]: [_norm_glob(g) for g in s["files"]] for s in slices}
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
            pair = f"{a['id']} & {b['id']}"
            same = sorted(set(globs[a["id"]]) & set(globs[b["id"]]))
            if same:
                errors.append(f"same-glob {pair}: both list {same[0]!r} (a new file would be created twice)")
            dirs = _first_meeting({d for d in map(_shared_dir, globs[a["id"]]) if d}, {d for d in map(_shared_dir, globs[b["id"]]) if d})
            if dirs:
                errors.append(f"shared-dir {pair}: both add to {dirs[0]!r} / {dirs[1]!r} (numbering/keys collide); give it one owner")
            if same or dirs or tuple(sorted((a["id"], b["id"]))) in clashes:
                continue
            hit = _first_meeting(globs[a["id"]], globs[b["id"]])
            if hit:
                errors.append(f"overlap {pair}: {hit[0]!r} and {hit[1]!r} can match the same file")

    # Greedy list scheduling: each wave takes up to max_parallel slices whose dependencies all finished in earlier waves.
    waves, done, left = [], set(), {s["id"]: set(s["deps"]) & set(by_id) for s in slices}
    while left:
        ready = sorted(i for i, d in left.items() if d <= done)
        if not ready:
            errors.append(f"dependency-cycle among {', '.join(sorted(left))}")
            break
        wave = ready[:max_parallel]
        waves.append(wave)
        done.update(wave)
        for i in wave:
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
