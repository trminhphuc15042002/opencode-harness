#!/usr/bin/env python3
"""Check the frozen brief and assemble the prompt file a worker or reviewer reads.

Usage: python E:/config_harmess/tools/brief.py lint  --repo <ticket worktree>
       python E:/config_harmess/tools/brief.py build --repo <ticket worktree> --role worker-medium --baseline <sha>
              [--slice S1 --worktree <slice worktree>] [--notes .forge/notes-1.md] [--cards debug] [--out .forge/brief-1.md]

`lint` reads `<worktree>/.forge/task.md` and prints one finding per line (exit 1) or BRIEF_PASS (exit 0).
`build` runs lint first, then writes the preamble, the ticket sections verbatim, the notes file verbatim and the
matching cards (`skills/worker-dispatch/cards/`) to a `brief*.md` under `<worktree>/.forge/` and prints its path.
Same input, same bytes. Cards: from the Mandate's `- Cards:` line (default `auto`) plus `--cards`.
With `- API-first: on` a front-end brief (`- Needs API evidence: yes`, or a split slice marked `needs`) is refused until
`tools/api_evidence.py` passes; workers get the `real-data` card (front end) or the `api-evidence` card (back end).
`--slice` narrows Files/area to one slice of `.forge/split.md` and needs the slice's own `--worktree` (the frozen
files stay in the ticket worktree). A brief frozen before `- Gate: v2` existed still builds, with its findings
printed as warnings. `--notes` is a file under `.forge/`. Exit 2 is a usage or git error.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = ROOT / "skills" / "worker-dispatch" / "cards"
CARD_LIMIT = 2048
WORKERS = ("worker-low", "worker-medium", "worker-high")
ROLES = (*WORKERS, "arbiter", "ui-qa", "sentinel")
DIFFICULTIES = ("trivial", "standard", "moderate", "hard", "critical")
SECTIONS = ("Intent", "Mandate", "Goal", "Acceptance checklist", "Verify command", "Prior lessons")
# Mojibake (UTF-8 read as cp1252), replacement and control characters: text that arrived broken.
BROKEN = re.compile("\ufffd|[\x00-\x08\x0b\x0c\x0e-\x1f\x80-\x9f]|\u00c3[\u0080-\u00bf]|\u00e1\u00ba|\u00e1\u00bb|\u00c4\u2018|\u00c6\u00b0|\u00e2\u20ac")


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load("forge_gate")
split_check = _load("split_check")
api = _load("api_evidence")


class BriefError(Exception):
    pass


class BriefRefused(BriefError):
    """A brief that must not be built yet: `findings` are (rule, message) pairs to print."""

    def __init__(self, findings: "list[tuple[str, str]]") -> None:
        super().__init__("refused")
        self.findings = findings


def no_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def sections(text: str) -> "dict[str, str]":
    """`## Heading` -> body, outside code fences. A heading's "(hint)" is not part of its name."""
    out: "dict[str, list[str]]" = {}
    name, fence = None, False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        head = None if fence else re.match(r"## (.+?)[ \t]*$", line)
        if head:
            name = re.sub(r"[ \t]*\(.*\)$", "", head.group(1)).strip()
            out.setdefault(name, [])
        elif name is not None:
            out[name].append(line)
    return {k: "\n".join(v).strip("\n") for k, v in out.items()}


def placeholders() -> "set[str]":
    template = no_comments((ROOT / "templates" / "task-brief.md").read_text(encoding="utf-8"))
    return set(re.findall(r"<[^<>\n]+>", template)) - {"<id>"}  # too common in real text; node ids have their own rule


def lint(text: str) -> "list[tuple[str, str]]":
    body = no_comments(text)
    found: "list[tuple[str, str]]" = []
    broken = [n for n, line in enumerate(text.split("\n"), 1) if BROKEN.search(line)]
    if broken:
        found.append(("broken-text", f"unreadable characters on line {', '.join(map(str, broken[:5]))}"))
    # `build` fills <baseline> and <worktree> in the Verify command only; inline code may hold real angle brackets.
    prose = re.sub(r"^## Verify command.*?(?=^## |\Z)", "", body, flags=re.S | re.M)
    prose = re.sub(r"`[^`\n]*`", "", prose)
    left = sorted(p for p in placeholders() if p in prose)
    if left:
        found.append(("placeholder", f"template placeholders left: {', '.join(left)}"))
    secs = sections(body)
    for name in SECTIONS:
        if name not in secs:
            found.append(("missing-section", f"## {name}"))
        elif not re.search(r"\w", re.sub(r"```\w*", "", secs[name])):
            found.append(("empty-section", f"## {name}" + (" (write 'none — recalled <date>' when nothing fits)"
                                                             if name == "Prior lessons" else "")))
    if re.fullmatch(r"[\s\-*]*(none|todo|tbd|n/?a|không|-)?[\s.]*", secs.get("Prior lessons", "x"), re.I):
        found.append(("no-lessons", "Prior lessons must hold the lessons or 'none — recalled <date>'"))
    acs = re.findall(r"^- AC(\d+):[ \t]*(.*)$", secs.get("Intent", ""), re.M)
    numbers = [int(n) for n, _ in acs]
    if not acs:
        found.append(("no-ac", "## Intent has no '- AC1: ...' line"))
    elif numbers != sorted(set(numbers)):
        found.append(("ac-order", f"ACs are numbered {numbers}; each number once, in order"))
    found += [("ac-empty", f"AC{n} has no text") for n, t in acs if not t.strip()]
    checklist = secs.get("Acceptance checklist", "")
    found += [("ac-unchecked", f"AC{n} has no item in the acceptance checklist") for n in numbers
              if not re.search(rf"^- \[[ xX]\].*\bAC{n}\b\W*\w", checklist, re.M)]
    if "Mandate" in secs:
        found += _lint_mandate(text, secs["Mandate"])
        found += _lint_reuse(secs)
        found += api.lint(text, numbers)
    return found


REUSE_DECISIONS = ("reuse", "extend", "new")


def reuse_gate(mandate: str) -> "bool | None":
    """True for exactly one `- Reuse gate: on`, None when no line mentions the gate, False for any other spelling (fails closed)."""
    mentioned = re.findall(r"^[-*\s]*reuse[\s_-]*gates?\b.*$", mandate, re.I | re.M)
    if not mentioned:
        return None
    return [v.strip("`").lower() for v in gate._mandate_fields(mandate, "Reuse gate")] == ["on"] and len(mentioned) == 1


def _lint_reuse(secs: "dict[str, str]") -> "list[tuple[str, str]]":
    on = reuse_gate(secs["Mandate"])
    if on is None:
        return []
    if not on:
        return [("bad-reuse-gate", "Mandate needs exactly one '- Reuse gate: on' line (no other value or hint)")]
    body = secs.get("Reuse", "")
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in body.split("\n") if ln.lstrip().startswith("|")]
    rows = [c for c in cells if not all(re.fullmatch(r":?-+:?", x) or not x for x in c) and c[0].lower() != "need"]
    if not rows and not re.search(r"^[-*\s]*n/?a\b", body, re.I | re.M):
        return [("no-reuse", "'## Reuse' is required while the Mandate has '- Reuse gate: on': one row per need "
                             "(need | candidate path:symbol | reuse/extend/new | reason) or 'n/a — no new code'")]
    found = []
    for n, row in enumerate(rows, 1):
        if len(row) < 4 or not all(row[:3]):
            found.append(("reuse-row", f"Reuse row {n} needs need | candidate (path:symbol or 'none found — searched: ...') | decision | reason"))
            continue
        decision = row[2].strip("`* ").lower()
        if decision not in REUSE_DECISIONS:
            found.append(("reuse-decision", f"Reuse row {n}: decision {row[2]!r} must be one of {', '.join(REUSE_DECISIONS)}"))
        elif decision == "new" and not re.search(r"\w", row[3]):
            found.append(("reuse-new-reason", f"Reuse row {n}: a 'new' decision needs a reason (what was searched and why nothing fits)"))
    return found


def _lint_mandate(text: str, mandate: str) -> "list[tuple[str, str]]":
    found = []
    task = gate.parse_task(text)
    if "error" in task:
        return [("missing-section", "the heading must be exactly '## Mandate'")]
    if task["gate"] != ["v2"]:
        found.append(("no-gate", "Mandate needs '- Gate: v2'"))
    if task["difficulty"] not in DIFFICULTIES:
        found.append(("bad-difficulty", f"Difficulty must be one of {', '.join(DIFFICULTIES)}"))
    if not task["scope"]:
        found.append(("no-scope", "Mandate has no Files/area globs"))
    found += [("bad-scope", f"brace glob {g!r} is not supported") for g in task["scope"] if "{" in g or "}" in g]
    found += [("waiver-format", w[:80]) for w in task["bad_waivers"]]
    if not gate._mandate_field(mandate, "Out of scope"):
        found.append(("no-out-of-scope", "Mandate needs an Out of scope line"))
    ui = gate._mandate_field(mandate, "UI") or ""
    if not ui:
        found.append(("no-ui-line", "Mandate needs a UI line"))
    elif ui.strip("`").lower() != "no" and not re.search(r"\d+:\d+|no Figma:[ \t]*\S", ui):
        found.append(("ui-reference", "UI work needs Figma node ids (12:34) or 'no Figma: <reference path>'"))
    return found


FORM = re.compile(r"\b(forms?|biểu mẫu|ghi sổ|h[oó][aá] đơn|phiếu|submits?|combobox|drawer|dialog|nhập|lưu|gửi|ô|inputs?|fields?|saves?|posts?|chọn)\b", re.I)


def has_form(task_text: str) -> bool:
    """UI work that sends what a person typed. Wide on purpose: an extra card costs 2 KB, a missing one a round."""
    secs = sections(no_comments(task_text))
    text = "\n".join(secs.get(n, "") for n in ("Intent", "Goal", "Acceptance checklist"))
    return gate.parse_task(task_text).get("ui_declared", False) and bool(FORM.search(unicodedata.normalize("NFC", text)))


def api_mode(task_text: str, row: "dict | None" = None) -> "str | None":
    """'fe' (needs the evidence), 'be' (writes it) or None. A slice's `api` cell in the split wins over the Mandate."""
    info = api.brief_api(task_text)
    mark = row.get("api") if row else None
    if not info["first"]:
        if info["needs"] or mark:
            raise BriefError("API evidence is asked for (Mandate or split) but the Mandate has no exactly-one '- API-first: on' line")
        return None
    if mark:
        return "fe" if mark["kind"] == "needs" else "be"
    if row:
        return "fe" if info["needs"] else None
    return "fe" if info["needs"] else "be"


def card_names(task_text: str, role: str, extra: "list[str]", mode: "str | None" = None) -> "list[str]":
    secs = sections(no_comments(task_text))
    mandate = secs.get("Mandate", "")
    task = gate.parse_task(task_text)
    wanted = [c.lower() for c in gate._split_list(gate._mandate_field(mandate, "Cards") or "auto")]
    if role not in WORKERS:  # reviewers get the one card that is a list of faults to look for
        named = "form-posting" in [*wanted, *(c.lower() for c in extra)]
        return ["form-posting"] if named or ("auto" in wanted and has_form(task_text)) else []
    names: "list[str]" = []
    if "auto" in wanted:
        if not all(g.lower().endswith(".md") for g in task["scope"]):
            names += ["tdd", "mutation"]
        if task["ui_declared"]:
            names.append("ui-figma")
        if has_form(task_text):
            names.append("form-posting")
        if re.search(r"^[-* ]*Contract:[ \t]*\S+@[0-9a-f]{7,40}", no_comments(task_text), re.M):
            names.append("contract")
    if reuse_gate(mandate) is not None:  # a mis-spelt gate line gets the card too: lint refuses it, the card never hurts
        names.append("reuse")
    names += {"fe": ["real-data"], "be": ["api-evidence"]}.get(mode or "", [])
    names += [c for c in wanted if c != "auto"] + [c.lower() for c in extra]
    return list(dict.fromkeys(names))


def read_card(name: str) -> str:
    path = CARDS_DIR / f"{name}.md"
    if not re.fullmatch(r"[a-z0-9-]+", name) or not path.is_file():
        raise BriefError(f"no card {name!r} (have: {', '.join(sorted(p.stem for p in CARDS_DIR.glob('*.md')))})")
    raw = path.read_text(encoding="utf-8")
    if len(raw.encode("utf-8")) > CARD_LIMIT:
        raise BriefError(f"card {name} is over {CARD_LIMIT} bytes")
    return raw.strip("\n")


def apply_slice(body: str, repo: str, slice_id: str) -> "tuple[str, str, dict]":
    path = Path(repo, ".forge", "split.md")
    if not path.is_file():
        raise BriefError(f"--slice {slice_id}: no .forge/split.md")
    slices = split_check.parse_split(gate.read_text(path))
    if isinstance(slices, str):
        raise BriefError(f".forge/split.md: {slices}")
    mine = [s for s in slices if s["id"] == slice_id]
    if len(mine) != 1:
        raise BriefError(f"slice {slice_id!r} is in .forge/split.md {len(mine)} times")
    others = [g for s in slices if s["id"] != slice_id for g in s["files"]]
    port = 3100 + int(m.group()) if (m := re.search(r"\d+", slice_id)) else 3100
    new, count = re.subn(r"^- Files/area[^\n]*$", lambda _: f"- Files/area (this slice only): {', '.join(mine[0]['files'])}", body, count=1, flags=re.M)
    if count != 1:
        raise BriefError("Mandate has no Files/area line")
    note = (f"## Slice\nThis brief is slice {slice_id} only. Its Files/area above replaces the ticket's. Out of scope: the other "
            f"slices' files ({', '.join(others) or 'none'}). Slice verify: {mine[0]['verify']}. Dev server port: {port}.")
    return new, note, mine[0]


def api_gate(repo: str, text: str, row: "dict | None") -> "tuple[list[tuple[str, str]], list[tuple[str, str]]]":
    """(why the front-end brief cannot be built yet, warnings); no findings when `.forge/api-evidence.md` passes `tools/api_evidence.py`."""
    path = Path(repo, api.EVIDENCE)
    if not path.is_file():
        return [("no-evidence", f"{path.as_posix()} not found: the back-end slice writes it first (templates/api-evidence.md)")], []
    mark = row.get("api") if row else None
    return api.check(repo, gate.read_text(path), text, (mark or {}).get("acs") or None, needs=True)


def git(repo: str, *args: str) -> str:
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        raise BriefError(f"git {args[0]} failed: {res.stderr.strip()}")
    return res.stdout.strip()


def build(repo: str, role: str, baseline: str, slice_id: "str | None" = None, notes: "str | None" = None,
          cards: "list[str]" = (), worktree: "str | None" = None) -> str:
    worktree = worktree or repo
    text = gate.read_text(Path(repo, ".forge", "task.md"))
    base = git(repo, "rev-parse", "--verify", "--quiet", baseline + "^{commit}")
    body = text.strip("\n")
    slice_note, row = "", None
    if slice_id:
        body, slice_note, row = apply_slice(body, repo, slice_id)
    mode = api_mode(text, row)
    if mode == "fe":
        findings, warnings = api_gate(repo, text, row)
        if findings:
            raise BriefRefused(findings)
        for rule, message in warnings:
            print(f"warning: api-evidence {rule} {message}", file=sys.stderr)
    title = body.split("\n", 1)[0].lstrip("# ").strip()
    preamble = (ROOT / "templates" / "worker-preamble.md").read_text(encoding="utf-8").strip("\n")
    preamble = preamble.replace("<absolute worktree path>", worktree).replace("<worktree>", worktree)
    preamble = preamble.replace("<what the brief is about>", title.replace('"', "'"))
    parts = [preamble, f"## Run\n- Role: {role}\n- Worktree: {worktree}\n- Baseline: {base}\n- Frozen brief: {repo}/.forge/task.md"]
    if role == "arbiter":
        parts[-1] += f"\n- Verdict file: {repo}/.forge/arbiter.md"
    if role == "sentinel":
        parts[-1] += f"\n- Verdict file: {repo}/.forge/sentinel.md"
    if role == "ui-qa":
        parts[-1] += f"\n- Verdict file: {repo}/.forge/ui-qa.md"
    if mode == "fe":
        parts[-1] += f"\n- API evidence: {repo}/.forge/api-evidence.md (passed tools/api_evidence.py; read it, never edit it)"
    elif mode == "be" and role in WORKERS:
        parts[-1] += f"\n- API evidence (write): {worktree}/.forge/api-evidence.md"
    parts.append(re.sub(r"^## Verify command.*?(?=^## |\Z)", lambda m: m.group().replace("<baseline>", base).replace("<worktree>", worktree),
                        body, flags=re.S | re.M))
    if slice_note:
        parts.append(slice_note)
    if notes:
        parts.append("## Notes for this run\n" + gate.read_text(notes).strip("\n"))
    names = card_names(text, role, list(cards), mode if role in WORKERS else None)
    if names:
        parts.append("# Cards\nRules for this kind of work; they replace loading the matching skill." if role in WORKERS else
                     "# Cards\nFaults this kind of work has had before. Look for each one; do not report what you did not check.")
        parts += [read_card(n) for n in names]
    if role in WORKERS:
        parts.append("## Report\nThis brief asks you to commit: new commits, explicit paths, never push. Commit before the Verify command, "
                     "which refuses uncommitted work. Use your own return format: every AC with its raw evidence, the exact commands with results, the commit SHA "
                     "(`git log --oneline -1`) and `git status --short`.")
    return "\n\n".join(parts) + "\n"


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="brief.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("lint", "build"):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
        if name == "build":
            p.add_argument("--role", required=True, choices=ROLES)
            p.add_argument("--baseline", required=True)
            p.add_argument("--slice")
            p.add_argument("--worktree")
            p.add_argument("--notes")
            p.add_argument("--cards", default="")
            p.add_argument("--out")
    ns = parser.parse_args(argv)
    try:
        repo = git(ns.repo, "rev-parse", "--show-toplevel")
        task = Path(repo, ".forge", "task.md")
        if not task.is_file():
            raise BriefError(f"{task.as_posix()}: no frozen brief")
        forge = Path(repo, ".forge")
        if os.path.realpath(forge) != os.path.join(os.path.realpath(repo), ".forge"):
            raise BriefError(".forge is a link")
        text = gate.read_text(task)
        found = lint(text)
        old = gate.is_legacy(gate.parse_task(text))
        stop = [f for f in found if not old or f[0] == "broken-text" or (f[0] == "missing-section" and "Mandate" in f[1])]
        warn_only = ns.cmd == "build" and not stop
        for rule, message in found:
            print(f"{'warning: ' if warn_only else ''}{rule} {message}", file=sys.stderr if warn_only else sys.stdout)
        if found and not warn_only:
            return 1
        if ns.cmd == "lint":
            print("BRIEF_PASS")
            return 0
        worktree = git(ns.worktree, "rev-parse", "--show-toplevel") if ns.worktree else repo
        if ns.slice and worktree == repo:
            raise BriefError("--slice needs --worktree: each slice works in its own worktree")
        common = [git(w, "rev-parse", "--path-format=absolute", "--git-common-dir") for w in (repo, worktree)]
        if common[0] != common[1]:
            raise BriefError("--worktree belongs to another repository")
        out = Path(repo, ns.out or f".forge/brief-{ns.role}{'-' + ns.slice if ns.slice else ''}.md")
        if os.path.normpath(out.parent) != os.path.normpath(forge) or not re.fullmatch(r"brief[\w.-]*\.md", out.name) or out.is_symlink():
            raise BriefError("--out must be a brief*.md directly under .forge/ of the ticket worktree")
        notes = os.path.join(repo, ns.notes) if ns.notes else None
        if notes and (os.path.dirname(os.path.realpath(notes)) != os.path.realpath(forge) or not os.path.isfile(notes)):
            raise BriefError(f"{ns.notes}: notes must be an existing file directly under .forge/")
        text = build(repo, ns.role, ns.baseline, ns.slice, notes, gate._split_list(ns.cards), worktree)
        out.write_text(text, encoding="utf-8", newline="\n")
    except BriefRefused as exc:
        for rule, message in exc.findings:
            print(f"{rule} {message}")
        print("brief: not built: a front-end brief needs `python E:/config_harmess/tools/api_evidence.py --repo <ticket worktree>` to print API_EVIDENCE_PASS", file=sys.stderr)
        return 1
    except (BriefError, OSError) as exc:
        print(f"brief: {exc}", file=sys.stderr)
        return 2
    print(f"{out.as_posix()} ({len(text.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
