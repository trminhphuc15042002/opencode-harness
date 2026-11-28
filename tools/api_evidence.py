#!/usr/bin/env python3
"""Check the live API evidence a ticket's front-end work is built from.

Usage: python E:/config_harmess/tools/api_evidence.py --repo <ticket worktree> [--brief .forge/task.md]
                                                      [--evidence .forge/api-evidence.md] [--acs 1,3]

Reads `.forge/api-evidence.md` (format: `templates/api-evidence.md`) and prints `API_EVIDENCE_PASS` (exit 0) or one
finding per line (exit 1). It never calls the API: the back-end work captures the requests and responses, this tool
checks the file. Checked: header (`Base URL:`, `Commit:`, `Captured:`, `Source: live`), one section per API-backed AC
with at least one case (a request block, then a `response` block with an HTTP status line and, for a 2xx/4xx body
that claims JSON, parseable JSON), no secret that is not a placeholder, the commit being HEAD or one of its ancestors
and not older than the last change to the API paths. `--brief` (default `.forge/task.md` when it exists) says which ACs
are API-backed (`- API-first: on`, `- API ACs: AC1, AC3`); `--acs` overrides that list (a slice's own ACs).
Warnings (`warning <rule> ...`) never change the exit code. Exit 2 is a usage or git error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ".forge/api-evidence.md"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load("forge_gate")

METHODS = "GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS"
REQUEST_LANGS = {"http", "bash", "sh", "shell", "curl"}
NOT_LIVE = re.compile(r"mock|stub|fixture|record|hand[\s_-]*written|fake|simulat|sample|canned|\bmsw\b|wiremock|prism|json-server|\bdummy\b", re.I)
ERROR_WORDS = re.compile(r"\b(lỗi|invalid|error|forbidden|unauthori[sz]ed|not found|40[0-9]|422|từ chối|không hợp lệ|không có quyền|không tìm thấy)\b", re.I)
TRUNCATED = re.compile(r"(?:…|\.\.\.)\[truncated \d+ bytes\]")
PLACEHOLDER = re.compile(r"<[^<>\s]+>|\$\{?\w+\}?")
FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})[ \t]*([^\s`~]*)[^\n]*$")
AC_HEAD = re.compile(r"^##[ \t]+AC(\d+)\b[ \t]*(?:[—–:-]+[ \t]*)?(.*)$")
HEADER_KEY = re.compile(r"^[-*\s]*(Base URL|Commit|Captured|Source)[ \t]*:[ \t]*(.*?)[ \t]*$", re.I)
SECRET_KEYS = (r"password|passwd|secret|client[_-]?secret|secret[_-]?key|private[_-]?key|api[_-]?key|access[_-]?token|refresh[_-]?token|"
               r"id[_-]?token|auth[_-]?token|session[_-]?token|token")
JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")


def mandate_of(text: str) -> str:
    parts = re.split(r"^## Mandate[ \t]*$", gate.visible(text), maxsplit=1, flags=re.M)
    return re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0] if len(parts) > 1 else ""


def intent_acs(text: str) -> "dict[int, str]":
    parts = re.split(r"^## Intent[ \t]*$", gate.visible(text), maxsplit=1, flags=re.M)
    body = re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0] if len(parts) > 1 else ""
    return {int(n): t.strip() for n, t in re.findall(r"^- AC(\d+):[ \t]*(.*)$", body, re.M)}


def brief_api(text: str) -> dict:
    """What the Mandate says about API-first work: `first` (exactly one `- API-first: on`), `acs`, `needs`, `paths`."""
    mandate = mandate_of(text)
    lines = re.findall(r"^[-*\s]*api[\s_-]*first\b.*$", mandate, re.I | re.M)
    values = [v.strip("`").lower() for v in gate._mandate_fields(mandate, "API-first")]
    acs = sorted({int(n) for v in gate._mandate_fields(mandate, "API ACs") for n in re.findall(r"\bAC(\d+)\b", v, re.I)})
    needs = [v.strip("`").lower() for v in gate._mandate_fields(mandate, "Needs API evidence")]
    return {"first": values == ["on"] and len(lines) == 1, "mentioned": bool(lines), "acs": acs,
            "needs": "yes" in needs, "paths": gate._split_list(gate._mandate_field(mandate, "API paths"))}


def lint(text: str, numbers: "list[int]") -> "list[tuple[str, str]]":
    """Findings for the API lines of a Mandate; a Mandate with none of them has none."""
    mandate, info = mandate_of(text), brief_api(text)
    other = re.search(r"^[-*\s]*(api[\s_-]*acs|needs[\s_-]*api|api[\s_-]*paths)\b", mandate, re.I | re.M)
    if not info["mentioned"] and not other:
        return []
    if not info["first"]:
        if info["mentioned"]:
            return [("bad-api-first", "Mandate needs exactly one '- API-first: on' line (no other value or hint)")]
        return [("api-first-off", "API lines in the Mandate need '- API-first: on'")]
    found = []
    lines = gate._mandate_fields(mandate, "API ACs")
    items = [i.strip("`").strip() for v in lines for i in v.split(",") if i.strip("`").strip()]
    bad = [i for i in items if not re.fullmatch(r"AC\d+", i, re.I)]
    if len(lines) != 1 or not items or bad:
        found.append(("bad-api-acs", "'- API-first: on' needs exactly one '- API ACs: AC1, AC3' line listing numbered ACs" + (f" (not: {bad[0]})" if bad else "")))
    else:
        found += [("bad-api-acs", f"API ACs lists AC{n}, which is not in ## Intent") for n in brief_api(text)["acs"] if n not in numbers]
    needs = gate._mandate_fields(mandate, "Needs API evidence")
    if len(needs) > 1 or any(v.strip("`").lower() not in ("yes", "no") for v in needs):
        found.append(("bad-needs-api", "'- Needs API evidence:' is one line, yes or no"))
    paths = gate._mandate_fields(mandate, "API paths")
    if paths and (len(paths) > 1 or not info["paths"] or "{" in paths[0] or "}" in paths[0]):
        found.append(("bad-api-paths", "'- API paths:' is one comma-separated list of globs (no braces)"))
    return found


def _blocks(text: str):
    """(header values, sections, problems): `## AC<n> — <title>` sections hold fenced blocks (lang, body, line number)."""
    header: "dict[str, list[str]]" = {}
    sections: "list[dict]" = []
    problems: "list[tuple[str, str]]" = []
    fence = None
    for no, line in enumerate(text.split("\n"), 1):
        if fence:
            if re.fullmatch(rf"[ \t]*{fence[0][0]}{{{len(fence[0])},}}[ \t]*", line):
                if sections:
                    sections[-1]["blocks"].append((fence[1].lower(), "\n".join(fence[2]), fence[3]))
                fence = None
            else:
                fence[2].append(line)
            continue
        m = FENCE.match(line)
        if m:
            fence = (m[1], m[2], [], no)
            continue
        head = AC_HEAD.match(line)
        if head:
            sections.append({"n": int(head[1]), "title": head[2].strip(), "line": no, "blocks": []})
        elif line.startswith("## "):
            sections.append({"n": None, "title": line[3:].strip(), "line": no, "blocks": []})
        elif not sections and (kv := HEADER_KEY.match(line)):
            header.setdefault(kv[1].lower(), []).append(kv[2].strip("` "))
    if fence:
        problems.append(("unclosed-fence", f"the fenced block opened on line {fence[3]} never closes"))
    return header, [s for s in sections if s["n"] is not None], problems


def _response(body: str):
    """(status or None, headers {lower name: value}, body text)."""
    lines = body.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    m = re.match(r"HTTP/\d(?:\.\d)?[ \t]+(\d{3})\b", lines[0]) if lines else None
    if not m:
        return None, {}, body
    headers, i = {}, 1
    while i < len(lines):
        h = re.match(r"([A-Za-z][\w-]*)[ \t]*:[ \t]*(.*)$", lines[i])
        if not h:
            break
        headers[h[1].lower()] = h[2].strip()
        i += 1
    if i < len(lines) and not lines[i].strip():
        i += 1
    return int(m[1]), headers, "\n".join(lines[i:])


def _request_ok(lang: str, body: str) -> "str | None":
    """None when the block is a request, else why not."""
    if lang == "http":
        first = next((ln.strip() for ln in body.split("\n") if ln.strip() and not ln.strip().startswith("#")), "")
        return None if re.match(rf"({METHODS})[ \t]+\S+", first) else "an ```http block starts with 'METHOD /path'"
    return None if re.search(r"\bcurl\b", body) else "a bash block holds the curl command"


def _secrets(text: str) -> "list[int]":
    """Line numbers that hold a credential that is not a `<placeholder>`."""
    hits = set()

    def real(value: str) -> bool:
        value = value.strip("'\",;")
        return bool(value) and not PLACEHOLDER.fullmatch(value)

    for no, line in enumerate(text.split("\n"), 1):
        if JWT.search(line):
            hits.add(no)
        for m in re.finditer(r"(?i)authorization[ \t]*:[ \t]*([^\r\n'\"]+)", line):
            parts = m[1].split()
            if parts and real(parts[-1]):
                hits.add(no)
        for m in re.finditer(r"(?i)\bbearer[ \t]+([^\s'\",;]{16,})", line):
            if real(m[1]):
                hits.add(no)
        for m in re.finditer(r"(?i)(?:^|[\s'\"])(?:(?:set-)?cookie|x-api-key|x-auth-token)[ \t]*:[ \t]*([^'\"\r\n]+)", line):
            if not PLACEHOLDER.search(m[1]):
                hits.add(no)
        for m in re.finditer(rf"(?i)[\"']?\b(?:{SECRET_KEYS})\b[\"']?[ \t]*[:=][ \t]*(?:\"([^\"]*)\"|'([^']*)'|([^\s\"',&}}\]\[{{]+))", line):
            value = next((g for g in m.groups() if g is not None), "")
            if " " not in value.strip() and real(value) and value not in ("null", "true", "false"):
                hits.add(no)
        for m in re.finditer(r"(?:^|\s)(?:-u|--user)(?:[ \t]+|=)(?:\"([^\"]*)\"|'([^']*)'|(\S+))", line):
            login = next(g for g in m.groups() if g is not None)
            if ":" in login and real(login.split(":", 1)[1]):
                hits.add(no)
        for m in re.finditer(r"://[^/\s:@]+:([^/\s@]+)@", line):
            if real(m[1]):
                hits.add(no)
    return sorted(hits)


def _git(repo: str, *args: str) -> "tuple[int, str]":
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return res.returncode, res.stdout.strip()


def _pathspecs(globs: "list[str]") -> "list[str]":
    return [":(glob)" + g.replace("\\", "/").removeprefix("./") for g in globs]


def check(repo: str, text: str, brief: "str | None" = None, acs: "list[int] | None" = None,
          needs: "bool | None" = None) -> "tuple[list[tuple[str, str]], list[tuple[str, str]]]":
    """(errors, warnings) for the evidence `text`. `acs`: the ACs it must prove (default: the brief's `API ACs`);
    `needs`: True for a front-end slice (default: the brief's `Needs API evidence`)."""
    errors: "list[tuple[str, str]]" = []
    warnings: "list[tuple[str, str]]" = []
    info = brief_api(brief) if brief else None
    wanted = list(acs) if acs is not None else (info["acs"] if info and info["first"] else [])
    front = info["needs"] if needs is None and info else bool(needs)
    ac_text = intent_acs(brief) if brief else {}
    if not brief and acs is None:
        warnings.append(("no-brief", "no brief given: the ACs the evidence must cover were not checked"))
    header, sections, problems = _blocks(text)
    errors += problems

    def one(key: str, label: str) -> "str | None":
        values = [v for v in header.get(key, []) if v]
        if not values:
            errors.append(("header", f"missing '{label}:' line before the first '## AC' section"))
        return values[0] if values else None

    base = one("base url", "Base URL")
    if base and not re.match(r"https?://\S+$", base):
        errors.append(("header", f"Base URL {base!r} must be an http(s) URL"))
    captured = one("captured", "Captured")
    if captured:
        try:
            dt.datetime.fromisoformat(captured.replace("Z", "+00:00"))
        except ValueError:
            errors.append(("header", f"Captured {captured!r} is not an ISO time (2026-11-28T10:15:00+07:00)"))
    sources = header.get("source", [])
    if not sources:
        errors.append(("not-live", "missing 'Source: live' line before the first '## AC' section"))
    for value in sources:
        if value.lower() != "live":
            errors.append(("not-live", f"Source is {value!r}: evidence must be captured live from the running API ('Source: live')"))
    if base and NOT_LIVE.search(base):
        errors.append(("not-live", f"Base URL {base!r} looks like a mock or stub service"))
    sha = one("commit", "Commit")
    if sha:
        errors += _freshness(repo, sha, brief, info, front, warnings)

    cases: "dict[int, list[dict]]" = {}
    for sec in sections:
        pending = None
        label = f"AC{sec['n']}"
        done = cases.setdefault(sec["n"], [])
        for lang, body, no in sec["blocks"]:
            if lang in REQUEST_LANGS:
                if pending:
                    errors.append(("no-response", f"{label}: request on line {pending[1]} has no 'response' block after it"))
                why = _request_ok(lang, body)
                if why:
                    errors.append(("bad-request", f"{label} line {no}: {why}"))
                pending = (body, no)
            elif lang == "response":
                if not pending:
                    errors.append(("no-request", f"{label}: 'response' block on line {no} has no request block before it"))
                    continue
                case = {"request": pending[0], "line": pending[1]}
                pending = None
                status, headers, rest = _response(body)
                if status is None:
                    errors.append(("no-status", f"{label} line {no}: the response must start with an HTTP status line ('HTTP/1.1 200 OK')"))
                    continue
                case["status"] = status
                errors += [("bad-json", f"{label} line {no}: {m}") for m in _json_problem(status, headers, rest)]
                done.append(case)
        if pending:
            errors.append(("no-response", f"{label}: request on line {pending[1]} has no 'response' block after it"))
        if not done:
            errors.append(("no-case", f"{label} (line {sec['line']}) has no request and response case"))
    for n in sorted(set(wanted)):
        if n not in cases:
            errors.append(("missing-ac", f"AC{n} is API-backed but the evidence has no '## AC{n} — <title>' section"))
        elif cases[n] and ERROR_WORDS.search(ac_text.get(n, "")) and not any(400 <= c["status"] < 500 for c in cases[n]):
            warnings.append(("no-negative-case", f"AC{n} names an error condition but no case returns a 4xx status"))
    errors += [("secret", f"line {no}: a credential that is not a <token> or <redacted> placeholder") for no in _secrets(text)]
    return errors, warnings


def _json_problem(status: int, headers: "dict[str, str]", body: str) -> "list[str]":
    if not (200 <= status < 300 or 400 <= status < 500) or status in (204, 205):
        return []
    claims = "json" in headers.get("content-type", "").lower()
    if not claims and not body.lstrip().startswith(("{", "[")):
        return []
    if TRUNCATED.search(body):
        return []
    if not body.strip():
        return ["the Content-Type says JSON but the body is empty"]
    try:
        json.loads(body)
    except ValueError as exc:
        return [f"the body claims JSON but does not parse ({exc})"]
    return []


def _freshness(repo: str, sha: str, brief: "str | None", info: "dict | None", front: bool, warnings: list) -> "list[tuple[str, str]]":
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", sha):
        return [("header", f"Commit {sha!r} is not a git sha")]
    code, full = _git(repo, "rev-parse", "--verify", "--quiet", sha + "^{commit}")
    if code != 0:
        return [("commit-unknown", f"Commit {sha} is not a commit of this repository (or the abbreviation is ambiguous): capture again from a commit that is HEAD or one of its ancestors")]
    if _git(repo, "merge-base", "--is-ancestor", full, "HEAD")[0] != 0:
        return [("commit-not-ancestor", f"Commit {sha[:12]} is neither HEAD nor one of its ancestors: capture again on this branch")]
    globs = (info["paths"] if info else []) or ([] if front or not brief else list(gate.parse_task(brief).get("scope", [])))
    if not globs:
        warnings.append(("stale-unknown", "the brief names no '- API paths:' (and this is not a back-end brief), so the age of the evidence was not checked"))
        return []
    specs = _pathspecs(globs)
    code, last = _git(repo, "log", "-1", "--format=%H", "HEAD", "--", *specs)
    if code != 0:
        warnings.append(("stale-unknown", "git could not list the history of the API paths, so the age of the evidence was not checked"))
        return []
    found = []
    if last and _git(repo, "merge-base", "--is-ancestor", last, full)[0] == 1:
        found.append(("stale-evidence", f"the API paths changed in {last[:12]} after the evidence commit {sha[:12]}: capture again"))
    if _git(repo, "status", "--porcelain", "--", *specs)[1]:
        found.append(("uncommitted-api", "API paths have uncommitted changes: commit them, then capture again"))
    return found


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="api_evidence.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
    parser.add_argument("--brief", help="the frozen brief (default .forge/task.md when it exists)")
    parser.add_argument("--evidence", default=EVIDENCE)
    parser.add_argument("--acs", help="comma-separated AC numbers the evidence must cover (default: the brief's API ACs)")
    ns = parser.parse_args(argv)
    code, top = _git(ns.repo, "rev-parse", "--show-toplevel")
    if code != 0:
        print(f"api_evidence: {ns.repo} is not a git worktree", file=sys.stderr)
        return 2
    acs = None
    if ns.acs is not None:
        try:
            acs = sorted({int(n.strip().upper().removeprefix("AC")) for n in ns.acs.split(",") if n.strip()})
        except ValueError:
            print("api_evidence: --acs is a comma-separated list of AC numbers", file=sys.stderr)
            return 2
    brief_path = Path(top, ns.brief or ".forge/task.md")
    brief = gate.read_text(brief_path) if brief_path.is_file() else None
    if ns.brief and brief is None:
        print(f"api_evidence: {brief_path.as_posix()} not found", file=sys.stderr)
        return 2
    if brief and acs is None:
        found = lint(brief, sorted(intent_acs(brief)))
        if found:
            for rule, message in found:
                print(f"{rule} {message}")
            return 1
        if not brief_api(brief)["first"]:
            print("API_EVIDENCE_SKIP the brief has no '- API-first: on' line")
            return 0
    path = Path(top, ns.evidence)
    if not path.is_file():
        print(f"no-evidence {path.as_posix()} not found: the back-end work writes it (format: templates/api-evidence.md)")
        return 1
    errors, warnings = check(top, gate.read_text(path), brief, acs)
    for rule, message in warnings:
        print(f"warning {rule} {message}")
    for rule, message in errors:
        print(f"{rule} {message}")
    if errors:
        return 1
    print("API_EVIDENCE_PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
