#!/usr/bin/env python3
"""Where a ticket stands, in one short read-only report.

Usage: python E:/config_harmess/tools/ticket_status.py --repo <ticket worktree> [--baseline <sha>]

Prints at most 40 lines: branch, HEAD, baseline, uncommitted files, diff stat, checks, verdicts, gate and the next
step, from git and the files under `.forge/` only, so a new session can pick the ticket up. It changes nothing.
Without `--baseline` it uses where the branch left the target branch. Exit 0 = reported, 2 = usage or git error.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_LINES = 40


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brief = _load("brief")
gate = brief.gate
guard = gate.guard


def git(repo: str, *args: str) -> str:
    return guard._git(repo, *args).decode("utf-8", "replace").strip()


def _try(repo: str, *args: str) -> str:
    try:
        return git(repo, *args)
    except guard._CliError:
        return ""


def find_baseline(repo: str, given: "str | None") -> str:
    if given:
        if given.startswith("-"):
            raise guard._CliError(f"{given}: invalid revision")
        return git(repo, "merge-base", given + "^{commit}", "HEAD")
    for ref in gate.TARGETS:
        base = _try(repo, "merge-base", ref, "HEAD") if _try(repo, "rev-parse", "--verify", "--quiet", ref) else ""
        if base:
            return base
    raise guard._CliError("no target branch found; pass --baseline")


def clean(text: str) -> str:
    """One printable line: file content must not be able to draw a line of this report."""
    return re.sub(r"[^\S ]|[\x00-\x1f\x7f-\x9f\u2028\u2029\u200b-\u200f\u202a-\u202e\u2066-\u2069]", "?", text)


def merged_into(repo: str, head: str) -> str:
    """The target branch that already holds `head` through a merge commit, or ''."""
    for ref in gate.TARGETS:
        if not _try(repo, "rev-parse", "--verify", "--quiet", ref):
            continue
        for line in _try(repo, "log", "--merges", "--format=%P", f"{head}..{ref}").splitlines():
            if head in line.split()[1:]:
                return ref
    return ""


def first_lines(repo: str, rel: str) -> str:
    path = os.path.join(repo, rel)
    if not os.path.isfile(path):
        return "missing"
    lines = [ln.strip() for ln in gate.read_text(path).split("\n") if ln.strip()][:2]
    return " | ".join(clean(ln)[:60] for ln in lines) or "empty"


def next_step(dirty: "list[str]", commits: int, task: bool, lint: list, findings: "list[tuple]", pushed: bool,
              merged: str, traces: bool) -> str:
    rules = {f[0] for f in findings}
    if merged:
        return f"already merged into {merged}: close out" + (" (uncommitted files are left: read them first)" if dirty else "")
    if not commits and traces and not dirty:
        return "nothing ahead of the target but review files exist: probably merged; check the MR before dispatching anyone"
    if not task:
        return "freeze the brief: .forge/task.md is missing"
    if rules & {"waiver-format"}:
        return "show the human the waiver line the gate cannot read"
    if lint:
        return clean(f"fix the frozen brief: {lint[0][0]} {lint[0][1]}")[:160]
    if not commits:
        return "dispatch the worker: no commit on this branch yet" if not dirty else "a worker left uncommitted work: read it before dispatching again"
    if dirty:
        return "uncommitted files: the worker commits them or explains them"
    for rule, step in (("bad-baseline", "use the target branch (or the SHA on the Base line) as baseline"),
                       ("out-of-scope", "send the out-of-scope files back to the worker, or ask the human to widen"),
                       ("sensitive-path", "ask the human about the sensitive paths, or have them reverted"),
                       ("protected-path", "ask the human about the protected paths, or have them reverted"),
                       ("secrets", "a secret is in the diff: stop and tell the human"),
                       ("test-weakening", "send the weakened test back to the worker, or have the brief allow it"),
                       ("checks-failed", "send .forge/checks.md to the worker: the check is red"),
                       ("checks-missing", "run tools/verify.py on this commit"), ("checks-stale", "run tools/verify.py again: HEAD moved"),
                       ("ui-qa-missing", "dispatch ui-qa"), ("ui-qa-stale", "dispatch ui-qa again: HEAD moved"),
                       ("ui-qa-not-pass", "send the ui-qa failures to the worker"), ("ui-qa-conflict", "dispatch ui-qa again: its file holds two verdicts"),
                       ("sentinel-missing", "dispatch sentinel"), ("sentinel-stale", "dispatch a new sentinel: code changed after its verdict"),
                       ("sentinel-not-approve", "send the sentinel findings to the worker, or the human adds 'Sentinel risk accepted'"),
                       ("sentinel-conflict", "dispatch a new sentinel: its file holds two verdicts"),
                       ("arbiter-missing", "dispatch arbiter"), ("arbiter-stale", "dispatch a new arbiter: code changed after its verdict"),
                       ("arbiter-not-approve", "send the arbiter findings to the worker"),
                       ("arbiter-conflict", "dispatch a new arbiter: its file holds two verdicts")):
        if rule in rules:
            return step
    if findings:
        return clean(f"resolve {findings[0][0]}: {findings[0][3]}")[:160]
    return "pushed: handle the MR and its review" if pushed else "ready to push (gate passes); the human approves remote actions"


def report(repo: str, baseline: "str | None") -> "list[str]":
    repo = git(repo, "rev-parse", "--show-toplevel")
    head = git(repo, "rev-parse", "HEAD")
    base = find_baseline(repo, baseline)
    dirty = [ln for ln in guard._git(repo, "--no-optional-locks", "status", "--porcelain=v1").decode("utf-8", "replace").splitlines()
             if not ln[3:].startswith((".forge/", ".qa/"))]
    commits = int(git(repo, "rev-list", "--count", f"{base}..{head}"))
    upstream = _try(repo, "rev-parse", "--verify", "--quiet", "@{upstream}")
    task_path = Path(repo, gate.TASK_FILE)
    has_task = task_path.is_file()
    text = gate.read_text(task_path) if has_task else ""
    lint = brief.lint(text) if has_task else []
    if lint and gate.is_legacy(gate.parse_task(text)):
        lint = [f for f in lint if f[0] in ("broken-text",) or (f[0] == "missing-section" and "Mandate" in f[1])]
    findings = gate.run(repo, base, head) if has_task else []
    stat = git(repo, "diff", "--stat=100", "--no-ext-diff", base, head).splitlines()
    merged = merged_into(repo, head) if not commits else ""
    traces = any(os.path.isfile(os.path.join(repo, rel)) for rel in (gate.CHECKS_FILE, gate.UI_QA_FILE, gate.ARBITER_FILE)) or bool(upstream)
    out = [f"worktree  {repo}", f"branch    {_try(repo, 'rev-parse', '--abbrev-ref', 'HEAD')}  head {head}",
           f"baseline  {base}  ({commits} commits)",
           f"upstream  {'none' if not upstream else 'up to date' if upstream == head else 'differs from HEAD'}",
           f"dirty     {len(dirty) or 'none'}", *[f"  {clean(ln)}" for ln in dirty[:5]]]
    out += [f"diff      {stat[-1].strip() if stat else 'empty'}", *[f"  {clean(ln.strip())}" for ln in stat[:-1][:8]]]
    if len(stat) > 9:
        out.append(f"  ... {len(stat) - 9} more files")
    out += [f"brief     {'missing' if not has_task else 'ok' if not lint else ', '.join(sorted({r for r, _ in lint}))}"]
    out += [f"{name:<9} {first_lines(repo, rel)}" for name, rel in (("checks", gate.CHECKS_FILE), ("ui-qa", gate.UI_QA_FILE), ("sentinel", gate.SENTINEL_FILE), ("arbiter", gate.ARBITER_FILE))]
    if not gate.has_check(repo, base):
        out = [f"checks    none configured for {gate.own_check(repo).stem}" if ln.startswith("checks ") else ln for ln in out]
    rules = ", ".join(dict.fromkeys(f"{f[0]} {f[1]}" if f[0] in ("out-of-scope", "sensitive-path") else f[0] for f in findings))
    out += [f"gate      {'not run (no brief)' if not has_task else 'PASS' if not findings else clean(rules)[:300]}",
            f"next      {next_step(dirty, commits, has_task, lint, findings, bool(upstream) and upstream == head, merged, traces)}"]
    return out[:MAX_LINES - 1] + out[-1:] if len(out) > MAX_LINES else out


def main(argv: "list[str] | None" = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(prog="ticket_status.py", description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="absolute path of the ticket worktree")
    parser.add_argument("--baseline")
    ns = parser.parse_args(argv)
    if not os.path.isdir(ns.repo):
        print(f"ticket_status: {ns.repo}: not a directory", file=sys.stderr)
        return 2
    try:
        print("\n".join(report(ns.repo, ns.baseline)))
    except guard._CliError as exc:
        print(f"ticket_status: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
