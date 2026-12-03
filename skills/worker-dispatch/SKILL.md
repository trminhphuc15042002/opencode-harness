---
name: worker-dispatch
description: Use when delegating an approved implementation subtask.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Worker Dispatch

Dispatch only from a human-approved plan in its ticket worktree. State worktree, allowed paths, exclusions, acceptance criteria, verification and stop conditions. The worker runs the named verification itself (tests/lint/typecheck/build) and returns raw evidence and failures; it requests evaluation but never declares final done. Self-check is not certification — `arbiter` verifies the evidence. Nothing blocks state-changing git in the base checkout at runtime, so the worker must gate on `git rev-parse --show-toplevel` and pass `workdir` on every call (`E:/config_harmess/templates/worker-preamble.md`); the last net is a base-checkout snapshot before/after each batch.

## Route notice

Immediately before each implementation dispatch, show the Route notice block from `E:\config_harmess\agents\forge.md` (`## Route notice`), filled with the approved planner selection and the selected worker effort.

Choose Difficulty and Worker effort independently for each subtask from implementation coupling, changed files, debugging and test burden; give a brief rationale when the choice is not obvious. The worker must use only the stated worktree and allowed paths.

## Dispatch

Dispatch through the coordinator's `subagent` tool, one worker per subtask, with the bounded brief as the prompt:

| Difficulty | Agent | Model |
|---|---|---|
| trivial/standard | `worker-low` | `claude-agent/sonnet` + `variant: low` |
| moderate | `worker-medium` | `claude-agent/sonnet` + `variant: medium` |
| hard/critical | `worker-high` | `claude-agent/sonnet` + `variant: high` |

The worker's returned text is the dispatch record: it must carry the exact commands it ran and their raw output. A non-zero worker or provider exit is blocked after exactly one retry at the same tier.

Every `subagent` call needs `agent` (the worker/arbiter/ui-qa name), also for a one-line docs fix: Forge itself cannot edit files, so a child that does not run as a worker cannot write and the round is wasted.

Brief must also carry: baseline SHA, the repo path for codegraph, pre-existing dirty files the worker must not touch or commit, instruction to read the framework warning file first when one exists (e.g. an `AGENTS.md` saying the framework version has breaking changes) and to check installed tool versions instead of copying older configs, plus the lockfile rule (commit it, minimal churn, CI uses frozen lockfile). Require per-checklist-item raw evidence and a commit SHA/branch in the report. If the host's package-manager wrapper is broken the worker may invoke it via node directly, but must say so and change nothing in the repo for it. Forge can fix the host once: a pnpm 12 wrapper whose install script was blocked leaves a shell-script placeholder that cmd.exe cannot run ("not recognized"); run `node install.js` inside `%LOCALAPPDATA%/pnpm/.tools/pnpm/<ver>/node_modules/pnpm` to hard-link the native binary, then confirm `pnpm --version` in bash and cmd.

Also put in every brief: stop any dev/standalone server you start before running `build` and confirm the port is free at the end (a lingering server locks `.next/standalone` and makes the next build, or the arbiter's, fail with EBUSY); show the FULL `pnpm -r test` per-package summary lines, not the tail, and the exit code of typecheck and lint (a worker that only saw output tails gives the arbiter thin evidence, so it must re-run them); no props, messages or features beyond the brief (unrequested changes fail unless the worker lists them under `drive_by` and Forge accepts them).

Re-read the assembled `prompt` before sending `subagent`: it must end with the checklist, the verify commands and the report format, never on a heading. A brief cut off after its last heading (frozen Mandate section sent empty) made the worker stop with a `mandate:` blocker in seconds and cost a dispatch round, and a follow-up on its `sessionID` cannot repair it because the child has already finished. When the brief is longer than a few lines, write it to a file first (rule below) so the dispatched text is a short pointer that cannot be truncated mid-way. Never leave an unexpanded `<placeholder>` (e.g. `<corepack dir>`) or an HTML tag written in prose (`<a download>`) in a brief: write the tag in words ("thẻ a có thuộc tính download") and resolve host paths first (the pnpm shim lives under `%LOCALAPPDATA%/node/corepack/v1/pnpm/<ver>/bin/pnpm.mjs`) and paste the literal value, so a dispatch is not wasted. Build the whole brief (Mandate body, items, verify, report format) BEFORE the first `subagent` call, and never dispatch 'then send the rest later': a worker given an empty Mandate finishes in seconds, so there is no live child to follow up. The same rule applies to the Step 0 line: use `git reset --keep <SHA>`, not `--hard` (held for approval, see Step 0 rules below).

Long Vietnamese text inside a `subagent` `prompt` has arrived garbled (mojibake, random symbols) in the middle of the brief, and the child then works from nonsense without saying so. For any brief longer than a few lines, build it with `python E:/config_harmess/tools/brief.py build ...` (it copies the frozen text byte for byte and refuses broken characters), or write it with the write tool to a UTF-8 file, then read it back and check it equals the content (no mojibake), make `prompt` a short pointer ("read <absolute path> first and follow it" plus repo path and baseline SHA), and put the file where the child can read it by absolute path (a git-ignored `.forge/` file in the ticket worktree works for read-only roles and for a worker briefed to work directly inside that ticket worktree; a worker that gets its own auto worktree gets the text pasted or a committed path, since ignored files are absent from it). When a child's report quotes the brief wrongly or asks about text you did not write, ignore its result and re-dispatch a new child from the file instead of following up.

The worker runs the Verify command (default `python E:/config_harmess/tools/verify.py --repo <worktree> <baseline>`, only on a clean commit, as a background shell when it may exceed the shell timeout); it records `.forge/checks.md`, which the arbiter reads instead of running everything again. When the worker had its own worktree, the same command runs once more in the ticket worktree after the merge, because the push gate reads the file there. A project without `checks/<project>.sh` in the harness or `scripts/check.sh` of its own gets a ticket to add one from `templates/check.sh`; project quirks (a broken pnpm shim, command order) belong in that check, not in briefs.

## Parallel waves (two or more slices)

1. `python E:/config_harmess/tools/split_check.py --repo <ticket worktree>` on `.forge/split.md` must print `SPLIT_PASS`; it prints the waves. An `overlap` or `shared-dir` error means two slices could write the same file: narrow the globs or give the area one owner, never dispatch around it.
2. Per slice, before the wave: `git worktree add <repo>/.worktrees/<ticket>-<slice> -b <type>/<TICKET>-<slice> <wave base SHA>` (wave 0 base = the ticket baseline; later waves = the ticket branch after the previous wave's merges). When two or more slices of a wave migrate or write the database (or a UI check runs beside a writer), each of their worktrees gets its own copy: `python E:/config_harmess/tools/ticket_db.py create --worktree <slice worktree>` (local Docker Postgres only; writes a git-ignored `.env`), then the branch's migrations; `drop` with the same arguments before the worktree is removed. The brief's Files/area is exactly the slice's `files`; dev servers use port `3100 + slice number`; the brief names the other slices' globs as Out of scope.
3. Build each slice's prompt with `brief.py build --repo <ticket worktree> --slice <id> --worktree <slice worktree> --baseline <wave base SHA> ...`, then dispatch each slice of the wave as its own `subagent` call, a few seconds apart. A child that dies at start with `Bun is not defined` is re-dispatched once with the same brief.
4. When the wave is back: check each report and diff stat, run `forge_gate.py --pre-review` (exit 3 = clean) on each slice branch, merge the branches into the ticket branch one by one (`git merge --no-ff`), run the verify command after each merge. A merge conflict means the split was wrong: stop and re-plan that slice, do not hand-resolve across slices.
5. Next wave from the new ticket-branch SHA. After the last wave: one arbiter (+ ui-qa) over `<baseline>..<ticket branch>`; fix rounds go to the owning slice's tier.

## When to read a reference

Read the file (absolute path, `read` tool) before drafting the brief when its trigger matches; skipping it repeats a mistake already paid for once.

- Brief needs framework/library claims, perf counters, an image probe, a preventive refactor, test-only or pinning tests, a bundled Minor MR, PO feedback on an open or stacked MR, a non-HEAD base or a branch the human already started, dependent unmerged tickets, load simulation, docs-only test cases, or a PO-ordered test or stub deletion: `E:\config_harmess\skills\worker-dispatch\references\brief-patterns.md`.
- PO asks to split an MR, merge main into an MR branch, batch MRs or rebase a ticket branch: `E:\config_harmess\skills\worker-dispatch\references\po-mr-branch-ops.md`.
- A large UI ticket split into a sequential worker chain: `E:\config_harmess\skills\worker-dispatch\references\large-ui-ticket-chain.md`.
- The human asks for an hour estimate: `E:\config_harmess\skills\worker-dispatch\references\estimating-hours.md`.
- Once per batch before the first dispatch on this Windows host, and whenever `glab`/`git push` hangs, the QA browser is unreachable, a child hits a pty/stdin error, a server stays orphaned, or worktrees need cleanup (holds the per-batch base-checkout fence and the every-brief install rule): `E:\config_harmess\skills\worker-dispatch\references\windows-host-pitfalls.md`.

## Interrupted or overloaded workers

- A notice saying a child ended without a terminal result ("outcome unknown") does not mean the work is lost. Inspect the worker's worktree before re-dispatching: `git worktree list`, then `git -C .worktrees/subagent-<id> log/status/diff --stat`. Uncommitted edits can be complete. Read the diff yourself, then dispatch a NEW worker whose brief names that old worktree path as READ-ONLY, tells it to copy the finished files into its own worktree, re-run the checks and commit. Do not trust or reuse the interrupted worker's log claims. When the worker was briefed to work in a worktree Forge created (named path, branch already cut), the simpler recovery is a NEW worker briefed to continue in that SAME worktree: it reads the whole uncommitted diff, checks every checklist item again, re-runs all checks and mutations, then commits. Tell it that restoring a mutation with `git checkout -- <file>` wipes uncommitted work, so it must restore from a backup copy (`cp` and `cmp`) until the first commit, and that CRLF/LF mixing from the interrupted run must be checked (count CR bytes with `tr -cd '\r' | wc -c`; `grep -c $'\r'` is unreliable in this shell).
- Heavy commands (`install`, `lint`, `typecheck`, `test`, `build`) run one at a time, foreground, timeout 600s, each logging to its own uniquely named file in `$TMPDIR` (a shared `test.log` gets overwritten by other sessions). Running build next to vitest overloads the host and gives `Failed to start forks worker ... Timeout waiting for worker to respond` plus a timed-out test. Brief: re-run when the machine is idle; if one test still fails, run its file alone 3 times; only if it stays red, compare against the baseline SHA. Never edit tests, timeouts or vitest config to get green. Ask the arbiter for the same sequencing and one baseline control run so a load flake is told apart from a regression.
- Dependency-bump briefs: pin the exact version with `npm view <pkg>@<major> version` and its publish date, require both the framework and its eslint-config twin on the same pin, and make the checklist `git diff --stat <sha>..HEAD` = manifest + lockfile only and the lockfile diff limited to the package family.

- A worker that reports "done" without committing loses everything: the worktree is pruned when it finishes and the branch holds no commits. Every brief says "commit with explicit paths, then report `git log --oneline -1` and `git status --short`", and Forge verifies `git log <baseline>..<worker-branch>` is non-empty before accepting the report; a first miss gets one same-tier re-dispatch with the commit step in capitals.
- When the target files include an UNTRACKED file in the base checkout (a new skill folder, say), the worker's worktree does not contain it: tell the worker to copy it in first and commit it. Before `git merge --ff-only`, move the untracked original aside (`mv` to `$TMPDIR`, never delete) or the merge refuses to overwrite it.
- Forge cannot edit files outside `.forge/` (edit/write denied there): small edits go to `worker-low`; the freeze of `.forge/task.md` is one write with the `write` tool, never a shell here-string/heredoc, plus a `read` read-back (`agents/forge.md` Mandate item 2).

Workers write only inside the git repo: for deliverables that are not committed (MR description draft), brief them to leave an untracked file in their own worktree and report the path. Interrupted-worker recovery: check the old worktree first (`git -C .worktrees/subagent-<id> log -1/status`); if it never moved off the baseline there is nothing to salvage, so re-dispatch once at the same tier.

## Fix iteration (arbiter `request_changes`)

A finished worker cannot be resumed, so dispatch a NEW worker whose brief (1) names the previous worker branch + SHA and first runs `git merge --ff-only <that branch>` in its own worktree, after the `rev-parse --show-toplevel` gate and with `workdir=<its worktree>` on every call (see the Step 0 rule under Host pitfalls: this ff-merge is the command that once ran in the base checkout); when the previous tip is already merged into the ticket branch, Forge instead creates the worker worktree at that pinned SHA and the worker needs no merge at all (the worker prompt forbids merging other branches, so a brief that does ask for the ff-merge states it as an explicit exception; do not offer `git reset --hard` as the way to get there, because the unattended worker cannot answer an approval prompt, and the round ends in a `guard:` blocker with nothing done) (its worktree starts from the baseline and lacks those commits; if ff fails because that branch was rebased and diverged, `git reset --keep <that branch SHA>` in the fresh worktree, per the Step 0 rule above), (2) commits the fix as a new commit on top (no amend), (3) lists ONLY the arbiter's failed items with the allowed fallback for each if the preferred fix proves impossible, and (4) restates the checklist. Re-review with a fresh arbiter on the full range from the original baseline. Shared UI components take screen-specific wording (empty/error texts, labels) as props; the demo or the screen supplies the spec strings.

A comment-only or commit-message-only `request_changes` (no code delta) is a quick round: brief the worker to `git commit --amend` the still-unpushed commit (fall back to `git reset --soft HEAD~1` and recommit) so the range stays one commit, re-run lint/typecheck/the touched test dir, and skip the build. Before the fresh arbiter, Forge proves the delta itself with `git diff <old sha> <new sha>` (only the intended lines). Give the new arbiter the earlier measured evidence and the proven delta, but the full Verify command still runs once on the new SHA (its `.forge/checks.md` is what the arbiter reads), and the arbiter re-reads the comment and commit body.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
