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

Brief must also carry: baseline SHA, the repo path for codegraph, pre-existing dirty files the worker must not touch or commit, instruction to read the framework warning file first when one exists (e.g. an `AGENTS.md` saying the framework version has breaking changes) and to check installed tool versions instead of copying older configs, plus the lockfile rule (commit it, minimal churn, CI uses frozen lockfile). Require per-checklist-item raw evidence and a commit SHA/branch in the report. If the host's package-manager wrapper is broken the worker may invoke it via node directly, but must say so and change nothing in the repo for it.

Also put in every brief: stop any dev/standalone server you start before running `build` and confirm the port is free at the end (a lingering server locks `.next/standalone` and makes the next build, or the arbiter's, fail with EBUSY); show the FULL `pnpm -r test` per-package summary lines, not the tail; no props, messages or features beyond the brief (the arbiter treats unrequested additions as a failed item unless small, default-off and tested).

## Fix iteration (arbiter `request_changes`)

A finished worker cannot be resumed, so dispatch a NEW worker whose brief (1) names the previous worker branch + SHA and first runs `git merge --ff-only <that branch>` in its own worktree (its worktree starts from the baseline and lacks those commits), (2) commits the fix as a new commit on top (no amend), (3) lists ONLY the arbiter's failed items with the allowed fallback for each if the preferred fix proves impossible, and (4) restates the checklist. Re-review with a fresh arbiter on the full range from the original baseline. Shared UI components take screen-specific wording (empty/error texts, labels) as props; the demo or the screen supplies the spec strings.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
