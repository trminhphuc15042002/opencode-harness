#!/usr/bin/env python3
"""Pre-push gate for a ticket worktree: scope, sensitive paths, the recorded checks, the UI-QA and the arbiter verdict.

Usage: python E:/config_harmess/tools/forge_gate.py --repo <worktree> [--pre-review] <baseline> <head>

Reads `<repo>/.forge/task.md` (the frozen brief; HTML comments and code fences in it do not count).
Exit 0 prints FORGE_GATE_PASS, exit 1 prints one finding per line, exit 2 is a usage/git error. It fails
closed: a missing task file, a Mandate without Files/area, or an unreadable verdict is a finding, never a pass.
The baseline must be in the target branch, or be named by SHA on the brief's `- Base:` line (stacked ticket).

Verdict files: `.forge/ui-qa.md` (`Verdict: pass`) and, for a brief with `- Gate: v2`, `.forge/arbiter.md`
(`Verdict: approve`). Line 1 is `Verdict:`, line 2 is `SHA:`, and no other line states another verdict. A brief
without any Gate line is an old one and needs no arbiter file until LEGACY_UNTIL. The same briefs need
`.forge/checks.md` (written by `tools/verify.py`) with `Verdict: PASS` when the project has a check. A verdict counts at HEAD, or at an ancestor of HEAD when
everything changed since then is documentation (for ui-qa: documentation or tests), or when the human
wrote `- Delta accepted: <who> <YYYY-MM-DD> <HEAD sha> <reason>` in the Mandate. Arbiter and checks are not needed
for `Difficulty: trivial` with exactly one changed, non-sensitive file.
A brief whose Mandate has a `- Sentinel:` line other than an exact `no` also needs `.forge/sentinel.md`
(`Verdict: approve`) covering HEAD, unless the human wrote `- Sentinel risk accepted: <who> <YYYY-MM-DD> <reason>`;
a brief without that line predates this gate and is not checked for it.
The whole UI gate is off only with `- UI gate waived: all — <who> <YYYY-MM-DD> <reason>`; a partial
waiver is `- UI items waived: <who> <YYYY-MM-DD> <items and reason>` and leaves the gate on.

`--pre-review` skips the verdict files and the baseline checks (after a freeze, on a slice branch, inside a
review); when clean it prints FORGE_GATE_PRE_REVIEW_PASS and exits 3, so `&& git push` cannot follow it.
"""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import importlib.util
import os
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("forge_guard", ROOT / "tools" / "guard" / "guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

_spec = importlib.util.spec_from_file_location("recall", ROOT / "tools" / "recall.py")
recall = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(recall)

TASK_FILE = ".forge/task.md"
UI_QA_FILE = ".forge/ui-qa.md"
ARBITER_FILE = ".forge/arbiter.md"
SENTINEL_FILE = ".forge/sentinel.md"
CHECKS_FILE = ".forge/checks.md"
CHECKS_DIR = ROOT / "checks"
DATE = r"\d{4}-\d{2}-\d{2}"
# Briefs frozen before the arbiter gate existed have no Gate line; after this date they need one too.
LEGACY_UNTIL = datetime.date(2026, 12, 10)
# The name is short and plain, so a sentence about exceptions cannot sit between "all" and the date.
WHO = r"[^\W\d_][^\W\d_ .]*(?:[ .]+[^\W\d_]+){0,5}"
WAIVE_ALL = re.compile(rf"all[ \t]*[—–-][ \t]*{WHO}[ \t]+{DATE}[ \t]+\S", re.I)
# Words that make a waiver partial, read without accents. Plain "chi" and "only" are not here: "chi phí",
# "địa chỉ" and "backend only" are ordinary reasons. A guess at free text, so the finding names the word.
PARTIAL = re.compile(r"\b(tru|ngoai tru|khong mien|khong bao gom|except|excluding|but not|other than|"
                     r"chi (?:man|cho|mien|ap dung|phan|muc|rieng|s?\d)|rieng man|only (?:the|for|on|items?))\b", re.I)
WAIVE_ITEMS = re.compile(rf"{WHO}[ \t]+{DATE}[ \t]+\S", re.I)
DELTA = re.compile(rf"{WHO}[ \t]+{DATE}[ \t]+([0-9a-f]{{7,40}})[ \t]+\S", re.I)
MARKUP = r"[ \t>*+\-•#_`|\d.)\[\]xX]*"
GATE_LIKE = re.compile(rf"^{MARKUP}(?:<!--)?{MARKUP}['\"]?gates?\b['\"*_` \t]*(?:\([^)\n]*\))?['\"*_` \t]*(?:[:=|→]|[-–—] *v\d|v\d|$)", re.I | re.M)
VERDICT_LIKE = re.compile(rf"^{MARKUP}(?:[\w-]+[ \t]+){{0,3}}(?:verdict|disposition)(?:[ \t]*\([^)]*\))?[\s*_`]*(?P<sep>[:|=—–-]?)[\s*_`|]*(?P<value>.*)$", re.I)
VERDICT_LINE = re.compile(r"[\W_]*(approved?|request[ _]changes(?=:)|request[ _]changes|blocked|pass(?:ed)?|fail(?:ed)?|proposal|rejected?)(?:[\W_]*|(?<=changes):.*)", re.I)
TARGETS = ("origin/HEAD", "origin/main", "origin/master", "origin/dev", "origin/develop", "main", "master", "dev", "develop")
# Changes after a review that need no new one. Narrow on purpose: Markdown elsewhere can be behaviour
# (agent prompts, skills, AGENTS.md).
DOC_PATHS = ("docs/**/*.md", "docs/*.md")
DOC_ROOT_FILES = ("readme.md", "changelog.md")
PROMPT_NAMES = ("agents.md", "claude.md", "gemini.md", "skill.md", "copilot-instructions.md")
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


def read_text(path: "str | Path") -> str:
    """UTF-8 with or without a BOM, or UTF-16 with one (PowerShell's default redirection)."""
    raw = Path(path).read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return raw.decode(encoding, errors="replace").replace("\r\n", "\n")


def visible(text: str) -> str:
    """The brief without HTML comments and code fences: what is inside them grants nothing."""
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
    return re.sub(r"^[ \t]*(```+|~~~+).*?(?:^[ \t]*\1[`~]*[ \t]*$|\Z)", "", text, flags=re.S | re.M)


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c))


def _why(line: str) -> str:
    hit = PARTIAL.search(_plain(line)) if line.startswith("UI gate waived: all") else None
    return f" reads as partial because of {hit.group()!r}" if hit else ""


def _waives_all(value: str) -> bool:
    return bool(WAIVE_ALL.match(value)) and not PARTIAL.search(_plain(value))


def _mandate_fields(mandate: str, label: str) -> "list[str]":
    # Exact label, optionally followed by a "(...)" hint: "- UI/UX notes:" must not read as "- UI:".
    found = re.findall(rf"^- {re.escape(label)}(?:[ \t]*\([^)\n]*\))?:[ \t]*(.*)$", mandate, re.M)
    return [v.strip() for v in found]


def _mandate_field(mandate: str, label: str) -> "str | None":
    return next(iter(_mandate_fields(mandate, label)), None)


def _split_list(value: "str | None") -> "list[str]":
    if not value or value.strip().lower() in ("", "none", "-", "n/a"):
        return []
    return [p.strip().strip("`").strip() for p in value.split(",") if p.strip().strip("`").strip()]


def parse_task(text: str) -> dict:
    raw = text
    text = visible(text)
    parts = re.split(r"^## Mandate[ \t]*$", text, maxsplit=1, flags=re.M)
    if len(parts) < 2:
        return {"error": "task file has no '## Mandate' section"}
    mandate = re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0]
    ui = _mandate_field(mandate, "UI")
    waivers = _mandate_fields(mandate, "UI gate waived")
    items = _mandate_fields(mandate, "UI items waived")
    deltas = _mandate_fields(mandate, "Delta accepted")
    sentinel = _mandate_field(mandate, "Sentinel")
    accepted = _mandate_fields(mandate, "Sentinel risk accepted")
    bad = [f"UI gate waived: {w}" for w in waivers if not _waives_all(w) or items]
    bad += [f"UI items waived: {w}" for w in items if not WAIVE_ITEMS.match(w)]
    bad += [f"Delta accepted: {d}" for d in deltas if not DELTA.match(d)]
    bad += [f"Sentinel risk accepted: {a}" for a in accepted if not WAIVE_ITEMS.match(a)]
    return {
        "scope": _split_list(_mandate_field(mandate, "Files/area")),
        "allow": _split_list(_mandate_field(mandate, "Protected changes allowed")),
        # Only an exact "no" turns the UI gate off; "no Figma: <path>" or anything else is UI work.
        "ui_line": ui is not None and ui != "",
        "ui_declared": (ui or "").strip().strip("`").lower() != "no",
        "ui_waived": bool(waivers) and not items and all(_waives_all(w) for w in waivers),
        "bad_waivers": bad,
        # A brief without the line predates the security gate. With the line, only an exact "no" turns it off.
        "sentinel_declared": sentinel is not None and sentinel.strip().strip("`").lower() != "no",
        "sentinel_accepted": bool(accepted) and all(WAIVE_ITEMS.match(a) for a in accepted),
        "deltas": [m.group(1).lower() for d in deltas if (m := DELTA.match(d))],
        "gate": [v.strip("`").lower() for v in _mandate_fields(mandate, "Gate")],
        "gate_line": bool(_mandate_fields(mandate, "Gate")) or bool(GATE_LIKE.search(raw)),
        "base": _mandate_field(parts[0], "Base") or "",
        "difficulty": (_mandate_field(mandate, "Difficulty") or "").strip("`").lower(),
    }


def is_legacy(task: dict) -> bool:
    return not task.get("gate_line") and datetime.date.today() <= LEGACY_UNTIL


def _is_test(path: str) -> bool:
    """A UI file counts as a test by its name only: a folder called spec/ can hold real screens."""
    if not guard.is_test_path(path):
        return False
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    if not guard._matches_any([guard._normalize_glob(g) for g in UI_FILES], guard._norm_rel(path)):
        return True
    return any(fnmatch.fnmatchcase(base, pat) for pat in guard._TEST_BASENAMES)


def _is_doc(norm: str) -> bool:
    parts = norm.split("/")
    if parts[-1] in PROMPT_NAMES or any(p.startswith(".") for p in parts):
        return False
    if guard._matches_any([guard._normalize_glob(g) for g in SENSITIVE], norm):
        return False
    return norm in DOC_ROOT_FILES or bool(guard._matches_any([guard._normalize_glob(g) for g in DOC_PATHS], norm))


def _changed_paths(repo: str, old: str, new: str) -> "list[str]":
    rows = guard._name_status(guard._git(repo, "diff", "--name-status", "-M", "-z", "--no-ext-diff", old, new))
    return list(dict.fromkeys(p for _, a, b in rows for p in (a, b)))


def _covers(repo: str, sha: str, head_sha: str, tests_ok: bool) -> "tuple[bool, str]":
    """Whether a verdict given at `sha` still covers HEAD, and why not."""
    if head_sha.startswith(sha):
        return True, ""
    try:
        full = guard._git(repo, "rev-parse", "--verify", "--quiet", sha + "^{commit}").decode().strip()
        base = guard._git(repo, "merge-base", full, head_sha).decode().strip()
    except guard._CliError:
        return False, "is not a commit of this branch"
    if base != full:
        return False, "is not an ancestor of HEAD (rebased or another branch)"
    rest = [p for p in _changed_paths(repo, full, head_sha)
            if not (_is_doc(guard._norm_rel(p)) or (tests_ok and _is_test(p)))]
    return not rest, f"is older than changes in {', '.join(rest[:3])}{' ...' if len(rest) > 3 else ''}"


def _other_verdict(lines: "list[str]", want: str) -> str:
    """The first later line that states a different verdict ("## Verdict" may have its word on the next line)."""
    for i, line in enumerate(lines):
        m = VERDICT_LIKE.match(line)
        if not m:
            continue
        value = m.group("value").strip()
        if value and m.group("sep"):
            same = re.match(rf"[\W_]*{want}(?:ed)?\b(?![\W_]*(?:with|if|but|after|pending|once)\b)", value, re.I)
            if not same:
                return value
        elif not value and i + 1 < len(lines):
            alone = VERDICT_LINE.fullmatch(lines[i + 1])
            if alone and not alone.group(1).lower().startswith(want):
                return lines[i + 1]
    return ""


def check_verdict(repo: str, head_sha: str, role: str, path: str, want: str, deltas: "list[str]",
                  tests_ok: bool) -> "list[tuple[str, str, int, str]]":
    full = os.path.join(repo, path)
    if not os.path.isfile(full):
        return [(f"{role}-missing", path, 0, f"no {role} verdict file; run {role} at HEAD first")]
    lines = [ln.strip() for ln in read_text(full).split("\n") if ln.strip()] + ["", ""]
    verdict = re.match(r"Verdict:[ \t]*(\S.*)$", lines[0], re.I)
    sha = re.match(r"SHA:[ \t]*([0-9a-f]{7,40})\b", lines[1], re.I)
    out = []
    if not verdict or verdict.group(1).strip().lower() != want:
        out.append((f"{role}-not-{want}", path, 0, f"line 1 must be exactly 'Verdict: {want}', it is {lines[0][:60]!r}"))
    other = _other_verdict(lines[1:], want)
    if other:
        out.append((f"{role}-conflict", path, 0, f"another line states a verdict ({other[:40]!r}); the file holds one verdict only"))
    if any(head_sha.startswith(d) for d in deltas):
        return out
    ok, why = _covers(repo, sha.group(1).lower(), head_sha, tests_ok) if sha else (False, "is missing")
    if not ok:
        out.append((f"{role}-stale", path, 0, f"verdict SHA {sha.group(1) if sha else ''} {why}; HEAD is {head_sha[:12]}: "
                    f"re-run {role}, or the human adds 'Delta accepted' for this HEAD"))
    return out


def own_check(repo: str) -> Path:
    """The harness-owned check of this project (it may not exist)."""
    table = recall.json.loads(recall.TAGS_FILE.read_text(encoding="utf-8"))
    return CHECKS_DIR / f"{recall.canonical(recall.repo_name(repo), table)}.sh"


def has_check(repo: str, base_sha: str) -> bool:
    return own_check(repo).is_file() or bool(guard._git(repo, "ls-tree", base_sha, "--", "scripts/check.sh").strip())


def check_checks(repo: str, head_sha: str, deltas: "list[str]") -> "list[tuple[str, str, int, str]]":
    """Only the first two lines of checks.md are read: the rest quotes the log."""
    full = os.path.join(repo, CHECKS_FILE)
    if not os.path.isfile(full):
        return [("checks-missing", CHECKS_FILE, 0, "run tools/verify.py on this commit in the ticket worktree first")]
    lines = read_text(full).split("\n") + ["", ""]
    if lines[0].strip() != "Verdict: PASS":
        return [("checks-failed", CHECKS_FILE, 0, f"line 1 is {lines[0][:40]!r}, needs 'Verdict: PASS'")]
    if any(head_sha.startswith(d) for d in deltas):
        return []
    sha = re.fullmatch(r"SHA: ([0-9a-f]{40})", lines[1].strip())
    ok, why = _covers(repo, sha.group(1), head_sha, tests_ok=False) if sha else (False, "is missing")
    if sha and f"Baseline: {sha.group(1)}" in (ln.strip() for ln in lines[2:4]):
        return [("checks-failed", CHECKS_FILE, 0, "the check ran with HEAD as its own baseline; run it with the target branch")]
    return [] if ok else [("checks-stale", CHECKS_FILE, 0, f"the checked SHA {why}; HEAD is {head_sha[:12]}: run tools/verify.py again")]


def _known_baseline(repo: str, base_sha: str, base_line: str) -> bool:
    if any(base_sha.startswith(s.lower()) for s in re.findall(r"\b[0-9a-f]{7,40}\b", base_line, re.I)):
        return True
    full = [f"refs/remotes/{r}" if r.startswith("origin/") else f"refs/heads/{r}" for r in TARGETS]
    # A pattern also matches as a path prefix ("dev" matches "dev/T1"), so keep exact names only.
    names = lambda *args: set(guard._git(repo, "for-each-ref", "--format=%(refname)", *args, *full).decode("utf-8", "replace").split()) & set(full)
    return bool(names("--contains", base_sha)) or not names()  # no target branch at all: a scratch repo


def run(repo: str, baseline: str, head: str, pre_review: bool = False) -> "list[tuple[str, str, int, str]]":
    task_path = os.path.join(repo, TASK_FILE)
    if not os.path.isfile(task_path):
        return [("no-task", TASK_FILE, 0, "no frozen brief; the gate cannot know the scope")]
    task = parse_task(read_text(task_path))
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
    for line in task["bad_waivers"]:
        findings.append(("waiver-format", TASK_FILE, 0, f"{line[:80]!r}{_why(line)}: use 'UI gate waived: all - <who> <YYYY-MM-DD> <reason>', "
                         "'UI items waived: <who> <YYYY-MM-DD> <items>' (gate stays on) or "
                         "'Delta accepted: <who> <YYYY-MM-DD> <HEAD sha> <reason>' or "
                         "'Sentinel risk accepted: <who> <YYYY-MM-DD> <reason>'"))
    if task["gate_line"] and task["gate"] != ["v2"]:
        findings.append(("bad-gate", TASK_FILE, 0, "the Gate line must be exactly '- Gate: v2', once"))
    if not task["gate_line"] and not is_legacy(task):
        findings.append(("no-gate", TASK_FILE, 0, f"briefs without '- Gate: v2' were accepted until {LEGACY_UNTIL}"))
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
    ui_changed = sensitive_hit = False
    for _, old, new in changed:
        for path in dict.fromkeys((old, new)):
            norm = guard._norm_rel(path)
            hit = guard._matches_any(sensitive, norm)
            sensitive_hit |= bool(hit)
            if hit and norm not in allowed:
                findings.append(("sensitive-path", path, 0, f"matches {hit!r}; needs 'Protected changes allowed' in the brief"))
            if guard._matches_any(ui_globs, norm) and not _is_test(path):
                ui_changed = True
    if pre_review:
        return findings
    if not changed:
        findings.append(("empty-diff", "-", 0, f"nothing between {baseline} and {head}: wrong baseline?"))
    if not _known_baseline(repo, base_sha, task["base"]):
        findings.append(("bad-baseline", "-", 0, f"{baseline} ({base_sha[:12]}) is not in the target branch and the brief's Base line does "
                         "not name that SHA; a baseline inside the ticket hides earlier commits"))
    if (ui_changed or task["ui_declared"]) and not task["ui_waived"]:
        findings += check_verdict(repo, head_sha, "ui-qa", UI_QA_FILE, "pass", task["deltas"], tests_ok=True)
    if task["sentinel_declared"] and not task["sentinel_accepted"]:
        findings += check_verdict(repo, head_sha, "sentinel", SENTINEL_FILE, "approve", task["deltas"], tests_ok=False)
    one_file = len({p for _, old, new in changed for p in (old, new)}) == 1
    trivial = task["difficulty"] == "trivial" and one_file and not sensitive_hit
    if not is_legacy(task) and changed and not trivial:
        docs_only = all(_is_doc(guard._norm_rel(p)) for _, old, new in changed for p in (old, new))
        if not docs_only and has_check(repo, base_sha):
            findings += check_checks(repo, head_sha, task["deltas"])
        findings += check_verdict(repo, head_sha, "arbiter", ARBITER_FILE, "approve", task["deltas"], tests_ok=False)
    return findings


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="backslashreplace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="forge_gate.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
    parser.add_argument("--pre-review", action="store_true", help="skip the verdict files; never allows a push")
    parser.add_argument("baseline")
    parser.add_argument("head")
    ns = parser.parse_args(argv)
    try:
        findings = run(ns.repo, ns.baseline, ns.head, ns.pre_review)
    except guard._CliError as exc:
        print(f"forge_gate: {exc}", file=sys.stderr)
        return 2
    for rule, path, line, message in findings:
        print(f"{rule} {path}:{line} {message}")
    if findings:
        return 1
    print("FORGE_GATE_PRE_REVIEW_PASS" if ns.pre_review else "FORGE_GATE_PASS")
    return 3 if ns.pre_review else 0


if __name__ == "__main__":
    sys.exit(main())
