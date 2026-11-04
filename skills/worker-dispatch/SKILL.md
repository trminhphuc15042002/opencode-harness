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

Dispatch only from a human-approved plan in its ticket worktree. State worktree, allowed paths, exclusions, acceptance criteria, verification and stop conditions. The worker runs the named verification itself (tests/lint/typecheck/build) and returns raw evidence and failures; it requests evaluation but never declares final done. Self-check is not certification — `arbiter` verifies the evidence.

## Route notice

Immediately before each implementation dispatch, show the Route notice block from `E:\config_harmess\agents\forge.md` (`## Route notice`), filled with the approved planner selection and the selected worker effort.

Choose Difficulty and Worker effort independently for each subtask from implementation coupling, changed files, debugging and test burden; give a brief rationale when the choice is not obvious. The worker must use only the stated worktree and allowed paths.

## Dispatch

Dispatch through the coordinator's `subagent` tool, one worker per subtask, with the bounded brief as the prompt:

| Difficulty | Agent | Model |
|---|---|---|
| trivial/standard | `worker-low` | `claude-code/claude-sonnet-5-5[1m]` + `variant: low` |
| moderate | `worker-medium` | `claude-code/claude-sonnet-5-5[1m]` + `variant: medium` |
| hard/critical | `worker-high` | `claude-code/claude-sonnet-5-5[1m]` + `variant: high` |

The worker's returned text is the dispatch record: it must carry the exact commands it ran and their raw output. A non-zero worker or provider exit is blocked after exactly one retry at the same tier.

Brief must also carry: baseline SHA, the repo path for codegraph, pre-existing dirty files the worker must not touch or commit, instruction to read the framework warning file first when one exists (e.g. an `AGENTS.md` saying the framework version has breaking changes) and to check installed tool versions instead of copying older configs, plus the lockfile rule (commit it, minimal churn, CI uses frozen lockfile). Require per-checklist-item raw evidence and a commit SHA/branch in the report. If the host's package-manager wrapper is broken the worker may invoke it via node directly, but must say so and change nothing in the repo for it. Forge can fix the host once: a pnpm 12 wrapper whose install script was blocked leaves a shell-script placeholder that cmd.exe cannot run ("not recognized"); run `node install.js` inside `%LOCALAPPDATA%/pnpm/.tools/pnpm/<ver>/node_modules/pnpm` to hard-link the native binary, then confirm `pnpm --version` in bash and cmd.

Also put in every brief: stop any dev/standalone server you start before running `build` and confirm the port is free at the end (a lingering server locks `.next/standalone` and makes the next build, or the arbiter's, fail with EBUSY); show the FULL `pnpm -r test` per-package summary lines, not the tail, and the exit code of typecheck and lint (a worker that only saw output tails gives the arbiter thin evidence, so it must re-run them); no props, messages or features beyond the brief (unrequested changes fail unless the worker lists them under `drive_by` and Forge accepts them).

Worker and arbiter run the same Verify command (default `bash scripts/check.sh <baseline>`). A repo without `scripts/check.sh` gets its own ticket to add it from `templates/check.sh`; project quirks belong in `check.sh`, not in briefs.

Any claim about framework or library semantics that a worker puts into a code comment or commit body (what a cache dedupes, when an env var is read, what a request boundary is) must be confirmed against `node_modules/<pkg>/dist/docs` or a measurement, and the brief lists it as a checklist item. An unverified claim fails review: React `cache` only dedupes inside one Server Components render pass, and a Server Action body runs outside that render, so it does not share results with the re-render after it. For performance briefs (query counts, request counts) require a temporary counter on a production build, before and after numbers, removal of the counter before commit, and a `git diff` showing it is gone; tell the worker that a mocked-`cache` unit test proves wiring only, not dedupe.

When a ticket asks to "check on image X" (e.g. a Node alpine image's ICU/timezone data), brief the worker to run a one-off `docker run --rm <image> node -e "..."` probe with fixed timestamps on both sides of the boundary, paste the raw output, and write only what was measured into the commit body (Docker Desktop may need starting first; ask the human). Ticket-cited counts ("called twice") can be off; the brief asks for the measured number and the MR reports that one.

For a preventive refactor (e.g. building a value from `formatToParts` instead of a locale's `.format()` output) a new test that also passes on the old code proves nothing: brief a test that fails on the old code (spy or override the API the old code relied on), or state in the MR that the change is preventive and the test only pins current behaviour.

Test-only briefs ("add the missing tests"): forbid edits to any non-test file; require the worker to read the code under test and assert what it actually does, listing every place the ticket's description of behaviour differs from the code (the MR then states the real behaviour and leaves any change to a separate decision); require temporary mutations of the product code (hard-code the flag, return the input, drop a branch), pasted red output for each, then `git checkout -- <file>` before committing; the final `git diff --stat` must show test files only. Ask the arbiter to run its own mutations and a shuffled-order run (`--sequence.shuffle`) when a test stubs environment variables.

Two items of one follow-up ticket that edit the same file (e.g. dropping a prop and fixing the same component's paging) conflict if both MRs branch from one SHA: land the small removal first, say so in both MR descriptions, and expect a trivial rebase for the second.

Never ask a worker to simulate load with `while(true){}` loops: a busy loop blocks its own `setTimeout` exit, so the processes run until killed. Tell workers to commit only the allowed paths and to run `git show --stat HEAD` before reporting, because scratch helpers (load scripts) have been committed while the report said one file changed; Forge re-checks the stat before merging.

When the base the worker needs is NOT the session's HEAD (an existing ticket branch for PO feedback, or `origin/main` while local main carries unpushed commits), the worker worktree still starts from session HEAD, so the brief's Step 0 must move it:

1. Forge resolves the base itself right before dispatch: `git fetch origin -q` then `git rev-parse origin/main` (or locate the ticket branch via `git log --all --oneline | grep <ticket>`, `git worktree list`; it may be checked out in a leftover subagent worktree). Put the full 40-char SHA in the brief, and use that SHA for the checklist's `git diff --stat <sha>..HEAD`. Never write "reset to origin/main, expect SHA X": the remote ref moves when the worker fetches, the SHA no longer matches, and the worker correctly stops.
2. Step 0 in the brief: `git reset --keep <SHA>`, falling back to `git checkout -B <current-branch> <SHA>`, then `git rev-parse HEAD` must equal the SHA or the worker stops. The fresh worktree is clean, so neither command loses work. Do not brief `git reset --hard`, because the runtime guard holds it for human approval and the worker can only stop.
3. Tell the worker to run git commands one per call, not chained with `&&` (a guarded command in a chain blocks the whole line, and the earlier parts may not run). Add install if `node_modules` is missing.

When the human chooses "branch from origin/main", that means the current remote tip at dispatch time. If it has moved since you last checked, look at `git log --oneline <old>..origin/main`, and if the new commits are unrelated (e.g. docs only), take the new tip as the base and tell the human in one line. Afterwards merge the worker branch into the ticket branch from the worktree that has it checked out; if the ticket branch is not checked out anywhere (base checkout is on `main` with dirty files), fast-forward it without a checkout: `git fetch . <worker-branch>:<ticket-branch>` (refuses non-ff), then push the ticket branch. When a PO review cites `file:line` numbers at a pinned SHA, Forge opens that file at the SHA (`git show <sha>:<path> | sed -n`) before briefing: a cited line may hold different code or no comment at all, and the worker otherwise invents the target. Name the real target in the brief. If a PO feedback lists "deferred" items, copy them into the brief's Out of scope verbatim so the worker does not touch them.

A worker may start with its cwd in the base checkout instead of a private worktree (isolation off, or the session cwd is not the repo): it then refuses Step 0 rather than reset a branch holding the human's dirty files, and the round is wasted. For any brief whose base is not session HEAD, Forge can create the worktree itself and avoid that dependency: `git worktree add -b <type>/<TICKET>-<slug> <ABSOLUTE repo>/.worktrees/<name> <pinned SHA>`, then brief "work only in this path, check `git -C <path> rev-parse --abbrev-ref HEAD` and an empty `git status` first, never touch the base checkout, commit on this branch". No Step 0 reset is needed then, and the branch already carries the convention's name. Put the pinned SHA on the SAME line as `git worktree add` and read back `git -C <path> rev-parse HEAD`: a stray newline before the SHA runs the add without it, so the branch silently starts from session HEAD (fix with `git reset --keep <SHA>` in the still-empty worktree).

When the work must stack on an UNMERGED MR (decisions or text exist only on its branch, not on `main`), do not use the session's worker worktree: `git fetch origin <mr-branch>`, create your own ticket worktree from it (`git worktree add -b <new-branch> .worktrees/<name> origin/<mr-branch>`), ask the human whether the new MR targets the unmerged branch or waits for its merge, and in the brief tell the worker to run every command and edit every file by absolute path inside that worktree (its auto worktree branches from the session HEAD, which is usually a different ticket with dirty files). Also check the target branch's current text before briefing: a reviewer's comment describing a change ("rebuilt X, closed Y") may not match what is on the branch, so grep the exact rows and brief only the delta.

For docs-only test-case work, the verify step is a script that checks every added table row has the same column count as its header and that TC ids are unique; real money amounts stay out of the repo, so decimal/rounding cases use invented, explicitly labelled test values.

Put this rule in the FIRST test-case brief and the arbiter brief, not after a failed round: every bullet of a mandatory expected result must trace to a line of the story/FO (AC or rule), and the AC column must list every source used. Anything that exists only in the wireframe or is inferred (default selector values, whether a date range survives navigation, extra banners checked "to be safe") is dropped from the expected result and becomes a PO question row instead. Typed inputs must not depend on an open question (e.g. type `33333,333`, not `33.333,333`, while the dot-vs-decimal question is open; the dotted form may appear only as displayed output). Do not compare the app to the legacy system's figures unless an AC demands it. Arbiters on these tasks fail on "expected result exceeds AC" one site per round, so after the first such finding ask the diagnosing brainstorm (or yourself) to sweep the whole diff for the same class and fix all sites in one round.

## PO asks to rebase a ticket branch

Forge may do the rebase itself in its own ticket worktree (`git worktree add .worktrees/<name> <ticket-branch>` when no worktree holds it, then `git fetch origin` and `git rebase origin/main`), then dispatch the worker on the rebased tip with its SHA pinned. Rebase-time rules:

- A conflict repeats on every later commit that touches the same lines (e.g. an env example file edited by two commits). Resolve each stop by keeping main's new lines plus the commit's own lines, `git add`, then `GIT_EDITOR=true git rebase --continue` as its own call with no `| tail` pipe on the same line as a resolve step; confirm with `git status | head -3` that no rebase is still in progress before reading the log.
- Verify with `git range-diff origin/main <old-tip> HEAD`: only the commits that conflicted should show `!`, every other line `=`.
- The branch pipeline tests only the branch, not the merge result. After a rebase, ask the worker (or the arbiter) to run the full db/unit tests on the rebased tip: tests that assert behaviour main has since changed (e.g. a decision removing a rule) only fail there, and the fix is the test assert, not the code.
- Rebasing rewrites the pushed branch: pushing needs `--force-with-lease` and the human's OK; tell the PO the old reviewed SHA and give the range-diff for them. Pin the lease to the reviewed SHA: `git push --force-with-lease=<branch>:<old-reviewed-sha> origin <branch>`, then confirm `git rev-parse HEAD origin/<branch>` match.
- After the push, when the human asks for a note to the PO, post it with `glab mr note <iid> -m "$(cat <abs-file>)"`. Write the body to a file with `execute_code` and `cat` it by native absolute path (`$TMPDIR`/`/tmp` do not resolve there; an empty body aborts with "empty message"). The note carries: new head SHA, what was done per PO item, evidence with the SHA it was actually run at (say so when the last commit was docs-only), limits found, and the post-merge steps.
- When the PO dictates an exact rule (a filter, a condition) and the arbiter finds a counterexample the rule cannot cover, keep the code as dictated, make README/comments state the exact semantics and the limit, and surface the limit to the PO in the MR note for a decision. A doc/comment-only arbiter fix goes to `worker-low` with `git commit --amend` on the unpushed commit; documentation of a per-row filter must say which row's state it reads (e.g. the row carrying the audit, in its own year, not the year being loaded).

## Host pitfalls (Windows)

- `ui-qa` fails with `BU_CDP_URL=http://127.0.0.1:9333 unreachable` when the QA browser is simply not running: run `python E:/config_harmess/hermes/qa_browser.py ensure` before dispatching it, and start the app server first (background `terminal` needs `pty=true`, otherwise it dies with "stdin is not a tty"). A Next `standalone` server also needs `.next/static` and `public/` copied into `.next/standalone/apps/web/`.
- Clean up subagent worktrees only after every subagent has finished, and check no top-level `node_modules` is a junction into the main checkout before deleting (`fs.lstatSync(p).isSymbolicLink()` / realpath). If `Directory not empty` or `Permission denied` persists, look for orphaned `bash.exe` / `node server.js` left by a finished subagent (`Get-CimInstance Win32_Process`) whose cwd sits inside the worktree; stop that PID, then `Remove-Item -Recurse -Force`. Never kill a PID you did not identify.
- Background subagents have no pty, so `pnpm --filter @nacc/web test` can die with "stdin is not a tty". Put the direct commands in the brief, run from `apps/web`: `npx vitest run`, `npx next typegen && npx tsc --noEmit`, `npx eslint`, `npx next build` (retry once on the Next security-notice failure). Arbiters need the same line.
- `agentgit` correctly refuses destructive cleanup while sibling subagents may still be running; run cleanup after the batch completes.
- A worker's "server stopped, port clear" claim has been wrong (an orphaned `node server.js` stayed listening and locked the worktree). Forge re-checks after each batch: `Get-NetTCPConnection -State Listen` for ports 3000-3999 and orphaned `node server.js` whose parent `bash.exe` belongs to a finished profile; stop only those PIDs.

## Interrupted or overloaded workers

- A batch notice saying the delegation owner exited without a terminal result ("outcome unknown") does not mean the work is lost. Inspect the worker's worktree before re-dispatching: `git worktree list`, then `git -C .worktrees/subagent-<id> log/status/diff --stat`. Uncommitted edits can be complete. Read the diff yourself, then dispatch a NEW worker whose brief names that old worktree path as READ-ONLY, tells it to copy the finished files into its own worktree, re-run the checks and commit. Do not trust or reuse the interrupted worker's log claims.
- Heavy commands (`install`, `lint`, `typecheck`, `test`, `build`) run one at a time, foreground, timeout 600s, each logging to its own uniquely named file in `$TMPDIR` (a shared `test.log` gets overwritten by other sessions). Running build next to vitest overloads the host and gives `Failed to start forks worker ... Timeout waiting for worker to respond` plus a timed-out test. Brief: re-run when the machine is idle; if one test still fails, run its file alone 3 times; only if it stays red, compare against the baseline SHA. Never edit tests, timeouts or vitest config to get green. Ask the arbiter for the same sequencing and one baseline control run so a load flake is told apart from a regression.
- Dependency-bump briefs: pin the exact version with `npm view <pkg>@<major> version` and its publish date, require both the framework and its eslint-config twin on the same pin, and make the checklist `git diff --stat <sha>..HEAD` = manifest + lockfile only and the lockfile diff limited to the package family.

Workers cannot write files outside the git repo (permission hook blocks scratch paths): for deliverables that are not committed (MR description draft), brief them to leave an untracked file in their own worktree and report the path. Interrupted-worker recovery: check the old worktree first (`git -C .worktrees/subagent-<id> log -1/status`); if it never moved off the baseline there is nothing to salvage, so re-dispatch once at the same tier.

## Fix iteration (arbiter `request_changes`)

A finished worker cannot be resumed, so dispatch a NEW worker whose brief (1) names the previous worker branch + SHA and first runs `git merge --ff-only <that branch>` in its own worktree (its worktree starts from the baseline and lacks those commits; if ff fails because that branch was rebased and diverged, `git reset --keep <that branch SHA>` in the fresh worktree, per the Step 0 rule above), (2) commits the fix as a new commit on top (no amend), (3) lists ONLY the arbiter's failed items with the allowed fallback for each if the preferred fix proves impossible, and (4) restates the checklist. Re-review with a fresh arbiter on the full range from the original baseline. Shared UI components take screen-specific wording (empty/error texts, labels) as props; the demo or the screen supplies the spec strings.

A comment-only or commit-message-only `request_changes` (no code delta) is a quick round: brief the worker to `git commit --amend` the still-unpushed commit (the guard allows amend; fall back to `git reset --soft HEAD~1` and recommit) so the range stays one commit, re-run lint/typecheck/the touched test dir, and skip the build. Before the fresh arbiter, Forge proves the delta itself with `git diff <old sha> <new sha>` (only the intended lines). Give the new arbiter the earlier measured evidence and the proven delta, but still require it to run the full Verify command once and re-read the comment and commit body.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
