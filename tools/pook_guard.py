#!/usr/bin/env python3
"""PreToolUse hook for the Pook agent (Claude Code main thread, AgentKit skills and agents).

Pook's frontmatter runs this hook. Claude Code also runs a main-thread agent's hooks for every
subagent it spawns, so the git rules below cover the AgentKit agents Pook dispatches too.

    python tools/pook_guard.py            # reads the PreToolUse JSON on stdin

Exit 0 allows the call; exit 2 blocks it and stderr goes back to the model.

Rules
1. Recall first (main thread only, a call without `agent_id`): until a shell command that runs
   `python tools/recall.py --repo ...` has been seen in this session, Agent, Task, Skill, the edit tools and every
   other shell command are refused (hard rule 3: recall is the first tool call). A command that only mentions recall.py (echo, a comment, `python -c`) does not count.
2. No merge, anywhere: `gh|gh-nexora pr merge`, `glab mr merge` or an MR auto-merge flag, a `gh api` /
   `glab api` call on a merge endpoint, or a merge/auto-merge GraphQL mutation.
3. No push to a protected branch (main, master, develop, dev, staging, production, release*), no
   `--mirror`/`--all`, no `--force`/`-f` (`--force-with-lease` is fine). A bare `git push` is checked
   against the current branch of the working directory.
4. Team repo (a path under Nexora_system in the working directory or the command): bare `gh` is
   refused; use `gh-nexora` with the same arguments.
7. Skills: only `ak-*`, `anthropic-skills:*` and SKILLS_ALLOWED; Forge's procedures, the process
   skills AgentKit replaces, and the AgentKit pipeline skills in SKILLS_BLOCKED are refused.
5. No agent names in text other people read: commit messages (`-m`, `-F`), PR/issue titles, bodies and
   comments (`--title`, `--body`, `--body-file`, `gh api -f body=`), and new branch names are scanned with
   the global rule-1 pattern.
6. `code-reviewer` subagents only read: git and gh commands that change anything are refused.
8. AgentKit-owned files are not edited in place (Edit/Write tools): `.claude/skills/ak-*`, `.agentkit/adapters/`,
   `~/.agentkit/`, `~/.claude/hooks/`, and the AgentKit agents in `.claude/agents/`. Kit skills improve through
   `/ak-dogfood`'s personal-fork lane.
9. `ak host gate [flags] -- <cmd>` is checked as `<cmd>`, so the gate is no way around rules 2-6.
11. Skill first (main thread): until a skill has been loaded in this session (a Skill call, a `/skill` anh Phúc
    typed, or `ak skills route`), editing files, shell writes outside temp/scratch/.forge and `git commit` are
    refused. `git push` and opening a PR/MR also need `ak-ship` or `ak-git` loaded. Subagents are not gated.
10. Opening a PR/MR (`gh|gh-nexora pr create`, `glab mr create`) needs `.forge/review.md` at the worktree root with
    `Verdict: approve` and `SHA:` matching HEAD. Only a `code-reviewer` subagent may write that file.
12. Figma spec before UI code: `fullstack-developer` has no Figwright tools, so a brief for it that names Figma node
    ids (`305:30594`) must point to a `.forge/figma/` directory that already holds at least one file. The same holds
    for an `ak-cook` or `ak-fix` call, read from its args and the plan files it names, since that code is written
    in the main thread.
13. Skill security decisions stay with anh Phúc: `ak skills security trust add|remove|revoke` and setting a mode with
    `ak skills security policy <mode>` are refused (reading the policy or trust list is fine).

Commands are split on unquoted `;`, `|`, `&&`, `||` and newlines only (quotes and PowerShell here-strings stay
whole), git's global options (`--no-pager`, `--git-dir=...`, `-C`, `-c`...) are skipped before the subcommand, and
here-document bodies are scanned as text when the command writes text (commit, PR/MR/issue, API); `-F -` reads them.

Any unreadable payload or internal error blocks the call (exit 2) with the reason.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

AGENT_NAMES = re.compile(r"arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|pook|kongming|\bagent\b|\bsubagents?\b|\bAI\b", re.IGNORECASE)
PROTECTED = re.compile(r"^(?:main|master|develop|dev|staging|production|prod|release(?:[/-].*)?)$", re.IGNORECASE)
GH = {"gh", "gh-nexora"}
SHELL_TOOLS = {"Bash", "PowerShell"}
GATED_TOOLS = {"Agent", "Task", "Skill", "Edit", "Write", "MultiEdit", "NotebookEdit"}
TEAM_REPOS = (("nexora_system", "gh-nexora"),)
# Skills Pook may load: every AgentKit skill, Anthropic's document skills, and the few harness skills that have
# no AgentKit counterpart. Forge's procedures and the process skills AgentKit replaces stay out.
SKILL_PREFIXES = ("ak-", "anthropic-skills:")
# AgentKit skills that run their own end-to-end pipeline (and may merge); Pook's flow is the pipeline.
SKILLS_BLOCKED = {"ak-vibe", "ak-atoz", "ak-orchestrate", "ak-team", "ak-loop", "ak-bootstrap"}
SKILLS_ALLOWED = {
    "huly", "ui-qa-browser-use", "diagram-design", "miro-code-explain-on-board", "miro-code-review", "miro-code-spec",
    "impeccable", "humanizer-vi", "grammar-checker-vi", "insecure-defaults", "semgrep", "differential-review",
    "artifact-design",  # built-in: publishes a shareable claude.ai artifact page
    "codebase-harden-audit",
}
# AgentKit-owned files: an in-place edit drifts them from the kit, so `ak update` skips them from then on.
AK_AGENTS = {"planner", "fullstack-developer", "debugger", "tester", "code-reviewer", "code-simplifier", "researcher",
             "explore", "brainstormer", "advisor", "kongming", "docs-manager", "project-manager", "journal-writer",
             "git-manager", "ui-ux-designer"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
REVIEWER_GIT_WRITE = {"commit", "push", "merge", "rebase", "reset", "cherry-pick", "am", "apply", "stash",
                      "checkout", "switch", "restore", "clean", "tag", "branch", "worktree"}
GH_WRITE_VERBS = {"create", "edit", "comment", "review", "merge", "close", "reopen", "ready", "delete", "lock"}


class Block(Exception):
    pass


def marker_dir() -> Path:
    return Path(os.environ.get("POOK_GUARD_STATE") or Path(tempfile.gettempdir()) / "pook-recall")


def marker(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", session_id or "no-session")[:120]
    return marker_dir() / safe


def tokens_of(segment: str) -> list[str]:
    try:
        toks = shlex.split(segment, posix=True)
    except ValueError:
        toks = segment.split()
    while toks and (re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", toks[0]) or toks[0] in ("&", "call", "command", "exec")):
        toks.pop(0)
    return toks


def prog_name(token: str) -> str:
    name = re.split(r"[\\/]", token)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|ps1)$", "", name)


def team_wrapper(text: str) -> str | None:
    low = text.replace("\\", "/").lower()
    for needle, wrapper in TEAM_REPOS:
        if needle in low:
            return wrapper
    return None


def option_values(args: list[str], names: set[str]) -> list[str]:
    """Values of options such as -m X, --message=X, -mX (single-letter only)."""
    out: list[str] = []
    shorts = {n[1] for n in names if len(n) == 2 and n.startswith("-")}
    for i, a in enumerate(args):
        if a in names and i + 1 < len(args):
            out.append(args[i + 1])
            continue
        if re.fullmatch(r"-[A-Za-z]{2,}", a) and a[-1] in shorts and not set(a[1:-1]) & shorts and i + 1 < len(args):  # combined flags: -am "msg"
            out.append(args[i + 1])
            continue
        for n in names:
            if n.startswith("--") and a.startswith(n + "="):
                out.append(a[len(n) + 1:])
            elif len(n) == 2 and not n.startswith("--") and a.startswith(n) and len(a) > 2 and not a.startswith("--"):
                out.append(a[2:])
    return out


def split_segments(command: str) -> list[str]:
    """Split on unquoted `;`, `|`, `&&`, `||` and newlines. Quotes and PowerShell here-strings (@'...'@, @"..."@)
    stay inside their segment, so `-m "fix; done"` keeps its whole message."""
    segments, buf, quote, i, n = [], [], None, 0, len(command)
    while i < n:
        c = command[i]
        if quote:
            if quote in ("@'", '@"'):
                if command.startswith(quote[1] + "@", i) and (i == 0 or command[i - 1] in "\r\n"):
                    buf.append(command[i:i + 2])
                    quote, i = None, i + 2
                    continue
            elif c == "\\" and quote == '"' and i + 1 < n:
                buf.append(command[i:i + 2])
                i += 2
                continue
            elif c == quote:
                quote = None
            buf.append(c)
            i += 1
            continue
        if command.startswith(("@'", '@"'), i):
            quote = command[i:i + 2]
            buf.append(quote)
            i += 2
            continue
        if c in "'\"":
            quote = c
        elif command.startswith(("&&", "||"), i):
            segments.append("".join(buf))
            buf, i = [], i + 2
            continue
        elif c in ";|\n":
            segments.append("".join(buf))
            buf, i = [], i + 1
            continue
        buf.append(c)
        i += 1
    segments.append("".join(buf))
    return [s for s in (s.strip() for s in segments) if s]


HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def strip_heredocs(command: str) -> tuple[str, list[str]]:
    """Remove here-document bodies from the command and return them, so they are scanned as text, not run as commands."""
    lines, out, bodies, i = command.split("\n"), [], [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for _, delim in HEREDOC.findall(line):
            body = []
            while i < len(lines) and lines[i].strip() != delim:
                body.append(lines[i])
                i += 1
            i += 1  # the terminator line
            bodies.append("\n".join(body))
    return "\n".join(out), bodies


# Per-command context: what `-F -` reads (heredoc bodies, else the rest of the command) and whether the command
# writes text other people read (then every heredoc body is scanned).
CTX: dict = {"stdin": "", "text": False, "vars": {}, "cd_unknown": False, "skills": None}
STDIN_PATHS = {"-", "/dev/stdin"}


def is_recall(command: str) -> bool:
    """True only for a real run of tools/recall.py, not for a command that merely mentions it."""
    for segment in split_segments(command):
        toks = tokens_of(segment.replace("\\", "/"))  # Windows paths: shlex would eat the backslashes
        if not toks or prog_name(toks[0]) not in ("python", "python3", "py"):
            continue
        args = toks[1:]
        while args and args[0].startswith("-"):
            args = args[1:]
        if args and args[0].replace("\\", "/").endswith("tools/recall.py") and "--repo" in toks:
            return True
    return False


def read_file(path: str, cwd: str) -> str:
    if path in STDIN_PATHS:
        return CTX["stdin"]
    p = Path(path)
    if not p.is_absolute():
        p = Path(cwd or ".") / p
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


CAT_SUB = re.compile(r"\$\(\s*cat\s+[\"']?([^\"')]+?)[\"']?\s*\)")


def expand(texts: list[str], cwd: str) -> list[str]:
    """A value written as "$(cat <file>)" (the usual way to pass an MR/commit body) is scanned as that file."""
    out = []
    for t in texts:
        out.append(CAT_SUB.sub(lambda m: read_file(m.group(1).strip(), cwd), t or ""))
    return out


def scan(texts: list[str], what: str) -> None:
    for t in texts:
        m = AGENT_NAMES.search(t or "")
        if m:
            raise Block(
                f"pook-guard: the {what} contains `{m.group(0)}`. Hard rule 1: text other people read never names an "
                "agent or tool and never says an AI/agent did or approved the work. Rewrite it with only the result "
                "and the evidence, then run the command again.")


GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env",
                       "--super-prefix", "--list-cmds", "--attr-source"}


PUSH_OPTS_WITH_VALUE = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}


def git_globals(args: list[str]) -> tuple[list[str], list[str]]:
    """Split `git <global options> <subcommand> ...` into the global options and the rest."""
    rest, globs = list(args), []
    while rest and rest[0].startswith("-"):
        take = 2 if rest[0] in GIT_OPTS_WITH_VALUE else 1
        globs += rest[:take]
        rest = rest[take:]
    return globs, rest


def current_branch(cwd: str, globs: list[str]) -> str:
    keep = [g for g in globs if g not in ("--no-pager", "-p", "--paginate", "-P")]
    try:
        r = subprocess.run(["git", *keep, "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd or None,
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def check_git(args: list[str], cwd: str, reviewer: bool) -> None:
    globs, rest = git_globals(args)
    if not rest:
        return
    sub, sub_args = rest[0], rest[1:]
    if sub == "commit":
        CTX["text"] = True
    if reviewer and sub in REVIEWER_GIT_WRITE and not (sub == "branch" and all(a.startswith("-") and a in ("-a", "-r", "--list", "-v", "-vv", "--show-current") for a in sub_args)) \
            and not (sub == "worktree" and sub_args[:1] == ["list"]) and not (sub == "stash" and sub_args[:1] == ["list"]):
        raise Block(f"pook-guard: code-reviewer only reads; `git {sub}` changes the repository. Report the finding instead.")
    if sub == "commit":
        scan(expand(option_values(sub_args, {"-m", "--message"}), cwd), "commit message")
        for f in option_values(sub_args, {"-F", "--file"}):
            scan([read_file(f, cwd)], "commit message file")
    if sub in ("checkout", "switch", "branch", "worktree"):
        names = option_values(sub_args, {"-b", "-B", "-c", "-C"})
        if sub == "branch":
            names += [a for a in sub_args if not a.startswith("-")][:1]
        scan(names, "branch name")
    if sub == "push":
        push_opts = option_values(sub_args, {"-o", "--push-option"})
        if any(re.match(r"merge_request\.(merge_when_pipeline_succeeds|auto_merge)", o, re.I) for o in push_opts):
            raise Block("pook-guard: a push option that turns on auto-merge is refused; reviewers merge the MR.")
        scan([o.split("=", 1)[1] for o in push_opts if re.match(r"merge_request\.(title|description)=", o, re.I)],
             "MR text in a push option")
        flags = [a for a in sub_args if a.startswith("-")]
        if any(f in ("--force", "-f") or (f.startswith("-") and not f.startswith("--") and "f" in f[1:]) for f in flags):
            raise Block("pook-guard: force push is refused. Use `--force-with-lease` on your own feature branch, or ask anh Phúc.")
        if any(f in ("--mirror", "--all") for f in flags):
            raise Block("pook-guard: `git push --mirror/--all` is refused; push only the ticket branch.")
        positional, skip = [], False
        for a in sub_args:  # option values (-o ci.skip) are not the remote or a refspec
            if skip:
                skip = False
            elif a in PUSH_OPTS_WITH_VALUE:
                skip = True
            elif not a.startswith("-"):
                positional.append(a)
        refspecs = positional[1:]
        for spec in refspecs:
            if spec.startswith("+"):
                raise Block("pook-guard: a `+` refspec is a force push. Use `--force-with-lease` on your own feature branch.")
            dst = spec.split(":")[-1].lstrip("+")
            dst = re.sub(r"^refs/heads/", "", dst)
            if PROTECTED.match(dst) or (":" not in spec and dst.upper() == "HEAD" and PROTECTED.match(current_branch(cwd, globs))):
                raise Block(f"pook-guard: pushing to `{dst}` is refused. Push the ticket branch and open a PR; reviewers merge it.")
            scan([dst], "branch name")
        if not refspecs:
            branch = current_branch(cwd, globs)
            if branch and PROTECTED.match(branch):
                raise Block(f"pook-guard: the current branch is `{branch}`; pushing it is refused. Work on a ticket branch.")
            if branch:
                scan([branch], "branch name")
        need_skill("`git push`", ship=True)
    if sub == "commit":
        need_skill("`git commit`")


def check_gh(prog: str, args: list[str], segment: str, cwd: str, reviewer: bool, wrapper: str | None) -> None:
    if prog == "gh" and wrapper:
        raise Block(f"pook-guard: this is a team repo; bare `gh` uses the wrong account. Run the same command with `{wrapper}` instead of `gh`.")
    words = [a for a in args if not a.startswith("-")]
    group, verb = (words + ["", ""])[:2]
    if group == "pr" and verb == "merge":
        raise Block("pook-guard: merging is refused. Leave the PR ready for review; reviewers merge it.")
    if group == "pr" and verb == "create" and not reviewer:
        need_skill("opening a PR", ship=True)
        check_review_verdict(cwd)
    if group == "api":
        low = segment.lower()
        if re.search(r"/merges?\b|/merge(?:[\s\"'?]|$)", low) or "mergepullrequest" in low or "automerge" in low:
            raise Block("pook-guard: a merge through `gh api` is refused; reviewers merge the PR.")
    if reviewer and (verb in GH_WRITE_VERBS or (group == "api" and re.search(r"-X\s*(POST|PATCH|PUT|DELETE)|(^|\s)-(f|F)\s|--field|--raw-field", segment, re.I))):
        raise Block("pook-guard: code-reviewer only reads; it does not post, edit or merge on GitHub. Return the verdict instead.")
    if (group in ("pr", "issue") and verb in ("create", "edit", "comment", "review")) or group == "api":
        CTX["text"] = True
    if group in ("pr", "issue") and verb in ("create", "edit", "comment", "review"):
        scan(expand(option_values(args, {"-t", "--title", "-b", "--body"}), cwd), f"{group} {verb} text")
        for f in option_values(args, {"-F", "--body-file"}):
            scan([read_file(f, cwd)], f"{group} {verb} body file")
    if group == "api":
        fields = option_values(args, {"-f", "--raw-field", "-F", "--field"})
        scan([v.split("=", 1)[1] for v in fields if re.match(r"(body|title|message)=", v) and not v.split("=", 1)[1].startswith("@")], "API text")
        for v in fields:
            if re.match(r"(body|title|message)=@", v):
                scan([read_file(v.split("=@", 1)[1], cwd)], "API text file")


GLAB_WRITE_VERBS = {"create", "update", "note", "approve", "merge", "close", "reopen", "revoke", "delete", "rebase"}


def check_glab(args: list[str], segment: str, cwd: str, reviewer: bool) -> None:
    words = [a for a in args if not a.startswith("-")]
    group, verb = (words + ["", ""])[:2]
    low = segment.lower()
    if group == "mr" and (verb == "merge" or "--auto-merge" in low or "merge-when-pipeline-succeeds" in low):
        raise Block("pook-guard: merging is refused. Leave the MR ready for review; reviewers merge it.")
    if group == "api" and (re.search(r"/merge(?:[\s\"'?]|$)", low) or "merge_when_pipeline_succeeds" in low):
        raise Block("pook-guard: a merge through `glab api` is refused; reviewers merge the MR.")
    if reviewer and (verb in GLAB_WRITE_VERBS or (group == "api" and re.search(r"-X\s*(POST|PATCH|PUT|DELETE)|--method\s+(POST|PATCH|PUT|DELETE)|(^|\s)-(f|F)\s|--field|--raw-field", segment, re.I))):
        raise Block("pook-guard: code-reviewer only reads; it does not post, edit or merge on GitLab. Return the verdict instead.")
    if (group in ("mr", "issue") and verb in ("create", "update", "note")) or group == "api":
        CTX["text"] = True
    if group == "mr" and verb == "create" and not reviewer:
        need_skill("opening an MR", ship=True)
        check_review_verdict(cwd)
    if group in ("mr", "issue") and verb in ("create", "update", "note"):
        scan(expand(option_values(args, {"-t", "--title", "-d", "--description", "-m", "--message"}), cwd), f"{group} {verb} text")
    if group == "api":
        fields = option_values(args, {"-f", "--raw-field", "-F", "--field"})
        scan(expand([v.split("=", 1)[1] for v in fields if re.match(r"(body|title|description|message)=", v)], cwd), "API text")


REVIEW_FILE = ".forge/review.md"


def check_review_verdict(cwd: str) -> None:
    """Opening a PR/MR needs the independent review verdict for the current HEAD."""
    if CTX.get("cd_unknown"):
        raise Block("pook-guard: cannot tell which worktree this PR/MR command runs in (a `cd` to a path the hook cannot "
                    "resolve). Write the path literally: `cd \"<worktree>\" && <command>`.")
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd or None, capture_output=True, text=True, timeout=10)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd or None, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return
    if top.returncode != 0 or head.returncode != 0:
        return  # not a git worktree: nothing to compare against
    text = read_file(str(Path(top.stdout.strip()) / REVIEW_FILE), "")
    verdict = re.search(r"^Verdict:\s*(\S+)", text, re.M | re.I)
    sha = re.search(r"^SHA:\s*([0-9a-f]{7,40})", text, re.M | re.I)
    if not (verdict and verdict.group(1).lower() == "approve" and sha and head.stdout.strip().startswith(sha.group(1).lower())):
        raise Block(
            f"pook-guard: no independent review for this HEAD. Opening a PR/MR needs `{REVIEW_FILE}` written by a new "
            "`code-reviewer` with `Verdict: approve` and `SHA: <git rev-parse HEAD>`. Run the review gate (step 6.4) on "
            "the current HEAD first.")


GATE_OPTS_WITH_VALUE = {"--max-wait", "--max-pause"}


def gated_command(args: list[str]) -> list[str]:
    """The command `ak host gate [flags] [--] <cmd>` runs; the `--` is optional."""
    if "--" in args:
        return args[args.index("--") + 1:]
    rest = list(args)
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in GATE_OPTS_WITH_VALUE else rest[1:]
    return rest


CD_PROGS = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}


ASSIGN = re.compile(r"^\s*(?:export\s+|\$)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$", re.S)


def follow_cd(segment: str, cwd: str) -> str:
    """`cd <dir> && gh pr create` runs in <dir>: later segments of the same command are checked there.
    `W=<dir>; cd "$W"` (and PowerShell `$W = "<dir>"; Set-Location $W`) are followed too."""
    flat = segment.replace("\\", "/")  # Windows paths: shlex would eat the backslashes
    m = ASSIGN.match(flat)
    if m and (flat.lstrip().startswith("$") or not tokens_of(flat)):  # a bare assignment, not `VAR=x cmd`
        vals = tokens_of(m.group(2))
        CTX["vars"][m.group(1)] = vals[0] if vals else ""
        return cwd
    toks = tokens_of(flat)
    if not toks or prog_name(toks[0]) not in CD_PROGS:
        return cwd
    args = [a for a in toks[1:] if a.lower() not in ("-path", "-literalpath")]
    target = next((a for a in args if not a.startswith("-")), "")
    target = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda v: CTX["vars"].get(v.group(1), v.group(0)), target)
    if not target or "$" in target:
        CTX["cd_unknown"] = True
        return cwd
    p = Path(target).expanduser()
    return str(p if p.is_absolute() else Path(cwd or ".") / p)


def check_command(command: str, cwd: str, reviewer: bool) -> None:
    wrapper = team_wrapper(cwd) or team_wrapper(command)
    body_free, bodies = strip_heredocs(command)
    CTX["stdin"], CTX["text"] = ("\n".join(bodies) if bodies else command), False
    CTX["vars"], CTX["cd_unknown"] = {}, False
    for segment in split_segments(body_free):
        cwd = follow_cd(segment, cwd)
        toks = tokens_of(segment)
        if len(toks) > 2 and prog_name(toks[0]) == "ak" and toks[1:3] == ["host", "gate"]:
            toks = gated_command(toks[3:])  # check the command the gate runs
        if not toks:
            continue
        prog = prog_name(toks[0])
        if prog == "ak" and toks[1:3] == ["skills", "security"] and len(toks) > 3 and (
                toks[3] == "trust" and len(toks) > 4 and toks[4] in ("add", "remove", "revoke")
                or toks[3] == "policy" and any(t in ("advisory", "guarded", "strict") for t in toks[4:])):
            raise Block("pook-guard: trusting a skill digest or changing the skill security policy is anh Phúc's call. "
                        "Show him the `ak skills audit` findings and the exact command; he runs it.")
        if prog == "git":
            check_git(toks[1:], cwd, reviewer)
        elif prog in GH:
            check_gh(prog, toks[1:], segment, cwd, reviewer, wrapper)
        elif prog == "glab":
            check_glab(toks[1:], segment, cwd, reviewer)
    if CTX["text"] and bodies:  # e.g. -m "$(cat <<'EOF' ... EOF)" or -F - <<EOF
        scan(bodies, "here-document text")


def check_vendor_path(path: str) -> None:
    if not path:
        return
    p = path.replace("\\", "/").lower()
    home = str(Path.home()).replace("\\", "/").lower().rstrip("/")
    agent = re.search(r"/\.claude/agents/([^/]+)\.md$", p)
    if ("/.claude/skills/ak-" in p or "/.agentkit/adapters/" in p or p.startswith(home + "/.agentkit/")
            or p.startswith(home + "/.claude/hooks/") or (agent and agent.group(1) in AK_AGENTS)):
        raise Block(
            "pook-guard: this file belongs to AgentKit; an in-place edit drifts it and `ak update` stops refreshing it. "
            "Improve a kit skill through `/ak-dogfood` (its personal-fork lane), change an agent's model with "
            "`ak agents model set`, and its effort with `python E:/config_harmess/tools/ak_agent_effort.py`.")


SHIP_SKILLS = {"ak-ship", "ak-git"}
TYPED_SKILL = re.compile(r"<command-name>/?([A-Za-z0-9:_-]+)</command-name>")
EXEMPT = re.compile(r"(?i)\.forge(/|\\)|/dev/null|\$null|^nul$|^&\d")
REDIRECT = re.compile(r"(?:^|[^0-9&<>=])>>?\s*(\"[^\"]+\"|'[^']+'|[^\s;&|]+)")
SHELL_WRITE = re.compile(r"\btee\b|\bsed\s+-i|\bpython3?\s+(?:-\w+\s+)*-\s*<<|open\([^)]*['\"][wa]b?['\"]|Set-Content|Add-Content|"
                         r"Out-File|WriteAllText|New-Item\b[^;|&]*-ItemType\s+File|\bcp\s|\bmv\s|Copy-Item|Move-Item|"
                         r"\bgit\s+apply\b|\bpatch\s+-", re.I)


def skills_file(session_id: str) -> Path:
    return marker(session_id).with_name(marker(session_id).name + ".skills")


def loaded_skills(session_id: str, transcript: str) -> set[str]:
    """Skills this session loaded: Skill tool calls recorded by this hook, plus skills anh Phúc typed (`/ak-...`),
    which reach the model without a tool call and are found in the transcript."""
    f = skills_file(session_id)
    names = set(f.read_text(encoding="utf-8").split()) if f.exists() else set()
    if transcript:
        try:
            names |= {n for n in TYPED_SKILL.findall(Path(transcript).read_text(encoding="utf-8", errors="replace"))
                      if n.startswith(SKILL_PREFIXES) or n in SKILLS_ALLOWED}
        except OSError:
            pass
    return names


def remember_skill(session_id: str, name: str) -> None:
    f = skills_file(session_id)
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("a", encoding="utf-8") as out:
        out.write(name + "\n")


def need_skill(what: str, ship: bool = False) -> None:
    """Main thread only (CTX["skills"] is None for subagents): the lane's or step's skill comes before the work."""
    if CTX.get("skills") is None:
        return
    skills = CTX["skills"]
    if (not skills or (ship and not skills & SHIP_SKILLS)) and CTX.get("transcript"):
        skills = CTX["skills"] = loaded_skills(CTX["session"], CTX["transcript"])  # a skill anh Phúc typed
    if ship and not (skills & SHIP_SKILLS):
        raise Block(f"pook-guard: {what} goes through the ship skill. Load `ak-ship` (GitHub PR) or `ak-git` (commits, the "
                    "GitLab push) first, then run it from inside that skill. Hand-typed git/gh skips its checks.")
    if not skills:
        raise Block(f"pook-guard: {what} before any skill. After recall, the next call is the skill that owns this step "
                    "(the lane table in your prompt: e.g. `ak-debug` then `ak-fix` for a bug, `ak-cook --fast` for a clear "
                    "small change, `ak-docs` for docs). No skill fits: run `ak skills route \"<what this step needs>\"`; "
                    "a NONE answer unlocks plain tools.")


def in_repo(path: str, cwd: str) -> bool:
    """True when path (a file or directory, may not exist yet) lies inside a git work tree: that is project code.
    Scratch files, temp notes and anything outside a repository are not gated."""
    p = Path(path.strip("\"'") or ".").expanduser()
    if not p.is_absolute():
        p = Path(cwd or ".") / p
    d = p if p.is_dir() else p.parent
    while not d.exists() and d != d.parent:
        d = d.parent
    try:
        r = subprocess.run(["git", "-C", str(d), "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() == "true"
    except (OSError, subprocess.SubprocessError):
        return False


def shell_writes(command: str, cwd: str) -> bool:
    body, _ = strip_heredocs(command)
    if re.search(r"\bpython3?\s+(?:-\w+\s+)*-\s*<<", command):
        for segment in split_segments(body):  # the cwd the script runs in
            cwd = follow_cd(segment, cwd)
        return in_repo(cwd, cwd)
    for segment in split_segments(body):
        cwd = follow_cd(segment, cwd)
        for target in REDIRECT.findall(segment):
            target = target.strip("\"'")
            if not EXEMPT.search(target) and in_repo(target.replace("\\", "/"), cwd):
                return True
        if SHELL_WRITE.search(segment) and not EXEMPT.search(segment) and in_repo(cwd, cwd):
            return True
    return False


# Agents that write UI code but cannot call Figwright; their Figma values come from files.
NO_FIGWRIGHT_IMPLEMENTERS = {"fullstack-developer"}
# A Figma node id, checked only when the brief says Figma: 305:30594, I320:67131, 305%3A30594, a link's
# node-id=305-30594, or a short id (12:45, I1:2) right after "Figma", "node" or "frame" ("Figma node-id: 7:8").
# `file.ts:42`, `host:3000`, "at 19:48" and a bare 305-30594 (a date range, a number pair) do not match.
FIGMA_NODE = re.compile(
    r"(?<![\w.:/%])I?\d{1,6}(?::|%3A)\d{3,8}(?![\d:])"
    r"|node-id=I?\d{1,6}(?:-|:|%3A)\d{1,8}"
    r"|\b(?:figma|nodes?|frames?)(?:[\s-]*(?:node|frame)s?)?(?:[\s-]*ids?)?\s*(?:[:#=]\s*)?I?\d{1,6}(?::|%3A)\d{1,8}(?![\d:])",
    re.IGNORECASE)
# A path: a bare token, or text inside quotes, backticks or a markdown link target, so a path with spaces counts.
# A bare path is matched only from the start of a token; without that anchor a long token costs quadratic time.
TOKEN_START = r"""(?<![^\s"'`<>|()\[\]])"""
FIGMA_SPEC_DIR = re.compile(TOKEN_START + r"""((?:[A-Za-z]:)?[^\s"'`<>|()\[\]]*?)[\\/]?\.forge[\\/]figma\b""")
FIGMA_SPEC_QUOTED = re.compile(r"""["'`(]([^"'`()\n]*?\.forge[\\/]figma)\b""")


# Skills that write code in the main thread; their args (and the plan they are given) need the same spec.
CODE_SKILLS = {"ak-cook", "ak-fix"}
PLAN_MD = re.compile(TOKEN_START + r"""(?:[A-Za-z]:)?[^\s"'`<>|()\[\]]+?\.md\b""")
PLAN_MD_QUOTED = re.compile(r"""["'`(]([^"'`()\n]*?\.md)\b""")
# A plan directory (`plans/<dir>`), which ak-cook also takes as its plan path.
PLAN_DIR = re.compile(TOKEN_START + r"""((?:[A-Za-z]:)?[^\s"'`<>|()\[\]]*?(?<![^\\/\s"'`(])plans[\\/][^\s"'`<>|()\[\]]*)""",
                      re.IGNORECASE)
PLAN_DIR_QUOTED = re.compile(r"""["'`(]([^"'`()\n]*?(?<![^\\/"'`(])plans[\\/][^"'`()\n]*)""", re.IGNORECASE)


def is_plan_file(written: Path) -> bool:
    """Plan and phase files only, judged on the path as written in the args (not on where the worktree sits):
    a README or a doc named in the args is not the work's plan."""
    name = written.name.lower()
    return name == "plan.md" or name.startswith("phase") or "plans" in (part.lower() for part in written.parts)


def plan_text(args: str, cwd: str) -> str:
    """The plan files named in a cook/fix call: a plan directory brings its .md files, and so does a plan.md, since
    the Figma ids usually sit in the phase files beside it."""
    names = [m.group(0) for m in PLAN_MD.finditer(args)] + [m.group(1) for m in PLAN_MD_QUOTED.finditer(args)]
    names += [m.group(1) for m in PLAN_DIR.finditer(args)] + [m.group(1) for m in PLAN_DIR_QUOTED.finditer(args)]
    files: list[Path] = []
    for name in dict.fromkeys(names):
        written = Path(os.path.expanduser(name.strip().replace("\\", "/")))
        path = written if written.is_absolute() else Path(cwd or ".") / written
        if path.is_dir():
            files += sorted(path.glob("*.md"))
        elif path.suffix.lower() == ".md" and is_plan_file(written):
            files.append(path)
            if path.name.lower() == "plan.md" and path.is_file():
                files += sorted(path.parent.glob("*.md"))
    return "\n".join(read_file(str(f), cwd) for f in dict.fromkeys(files))


def check_figma_spec(tool_input: dict, cwd: str) -> None:
    if str(tool_input.get("subagent_type") or "") in NO_FIGWRIGHT_IMPLEMENTERS:
        need_figma_spec(str(tool_input.get("prompt") or ""), cwd,
                        "`fullstack-developer` cannot call Figwright and the brief points to")


def check_skill_figma_spec(name: str, tool_input: dict, cwd: str) -> None:
    if name in CODE_SKILLS:
        args = str(tool_input.get("args") or "")
        need_figma_spec(args + "\n" + plan_text(args, cwd), cwd,
                        f"`{name}` writes the UI code here and its args and plan point to")


def need_figma_spec(brief: str, cwd: str, who: str) -> None:
    if not (re.search(r"(?i)figma", brief) and FIGMA_NODE.search(brief)):
        return
    need = ("Export the frames first: spawn `general-purpose` (model sonnet, effort medium) to write Figwright's "
            "get_design_context, token_map, component_map, icon_map and get_motion_context per block into "
            "`<worktree>/.forge/figma/`, then name that directory in the brief.")
    dirs = [m.group(0) for m in FIGMA_SPEC_DIR.finditer(brief)] + [m.group(1) for m in FIGMA_SPEC_QUOTED.finditer(brief)]
    if not dirs:
        raise Block(f"pook-guard: this names Figma frames, but {who} no `.forge/figma/` spec. " + need)
    for d in dirs:
        path = Path(d.replace("\\", "/"))
        if not path.is_absolute():
            path = Path(cwd) / path
        if path.is_dir() and any(p.is_file() for p in path.rglob("*")):
            return
    raise Block(f"pook-guard: the Figma spec directory `{dirs[0]}` in this brief is missing or empty. " + need)


def handle(event: dict) -> None:
    tool = event.get("tool_name") or ""
    tool_input = event.get("tool_input") or {}
    cwd = event.get("cwd") or ""
    main_thread = not event.get("agent_id")
    reviewer = (event.get("agent_type") or "") == "code-reviewer"
    command = tool_input.get("command") if tool in SHELL_TOOLS else None
    session = event.get("session_id") or ""
    CTX["skills"] = loaded_skills(session, "") if main_thread else None
    CTX["session"], CTX["transcript"] = session, event.get("transcript_path") or ""

    if main_thread:
        flag = marker(event.get("session_id") or "")
        if command and is_recall(command):
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.touch()
        elif (tool in GATED_TOOLS or tool in SHELL_TOOLS) and not flag.exists():
            raise Block(
                "pook-guard: recall Hindsight first. Run `python E:/config_harmess/tools/recall.py --repo <repo or "
                "worktree> --rules \"<what the ticket is about>\"` as your first action (exit 3 = Hindsight down: say so "
                "to anh Phúc and continue).")
    if tool == "Skill":
        name = str(tool_input.get("skill") or tool_input.get("name") or tool_input.get("command") or "").strip().lstrip("/")
        name = name.split()[0] if name else ""
        if name in SKILLS_BLOCKED:
            raise Block(f"pook-guard: `{name}` runs its own end-to-end pipeline; Pook's flow is the pipeline here. "
                        "Use the step's own skill instead (ak-plan, ak-cook, ak-test, ak-code-review, ak-ship...).")
        if not (name.startswith(SKILL_PREFIXES) or name in SKILLS_ALLOWED):
            raise Block(
                f"pook-guard: skill `{name}` is outside Pook's set. Use the AgentKit equivalent (`ak skills route "
                "\"<task>\"` names one). Allowed: every `ak-*` and `anthropic-skills:*` skill, plus "
                + ", ".join(sorted(SKILLS_ALLOWED)) + ".")
        check_skill_figma_spec(name, tool_input, cwd)
        if main_thread:
            remember_skill(session, name)
        return
    if tool in ("Agent", "Task"):
        check_figma_spec(tool_input, cwd)
    if main_thread and command and re.search(r"\bak(\.exe)?\s+skills\s+route\b", command):
        remember_skill(session, "route")
    if tool in EDIT_TOOLS:
        target = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "").replace("\\", "/")
        if target and not EXEMPT.search(target) and in_repo(target, cwd):
            need_skill(f"editing `{target}`")
        if target.endswith("/" + REVIEW_FILE) or target == REVIEW_FILE:
            if not reviewer:
                raise Block(f"pook-guard: only a `code-reviewer` writes `{REVIEW_FILE}`; the verdict has to come from the "
                            "independent review, not from the session that made the change.")
            return
    if reviewer and tool in EDIT_TOOLS:
        raise Block("pook-guard: code-reviewer only reads; it does not edit files except its verdict, "
                    f"`{REVIEW_FILE}`.")
    if tool in EDIT_TOOLS:
        check_vendor_path(str(tool_input.get("file_path") or tool_input.get("notebook_path") or ""))
    if isinstance(command, str) and command.strip():
        if not reviewer and "review.md" in command and re.search(
                r">|\btee\b|Set-Content|Add-Content|Out-File|\bcp\b|\bmv\b|Copy-Item|Move-Item|sed\s+-i|WriteAllText", command):
            raise Block(f"pook-guard: only a `code-reviewer` writes `{REVIEW_FILE}`; the verdict has to come from the "
                        "independent review, not from the session that made the change.")
        check_command(command, cwd, reviewer)
        if main_thread and not is_recall(command) and shell_writes(command, cwd):
            need_skill("writing files from the shell")


def main() -> int:
    for stream in (sys.stdin, sys.stderr):  # Windows defaults to cp1252; the messages carry Vietnamese
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        event = json.loads(sys.stdin.read() or "{}")
        if not isinstance(event, dict):
            raise ValueError("payload is not an object")
        handle(event)
        return 0
    except Block as b:
        print(str(b), file=sys.stderr)
        return 2
    except Exception as e:  # fail closed, but say why
        print(f"pook-guard: internal error ({type(e).__name__}: {e}); the call was blocked.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
