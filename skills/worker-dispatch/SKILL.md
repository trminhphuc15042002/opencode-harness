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

Immediately before each implementation dispatch, show this exact shape, replacing placeholders with the approved planner selection and the selected worker effort:

```text
Route - Difficulty: <trivial|standard|moderate|hard|critical>
Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>
Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

Choose Difficulty and Worker effort independently for each subtask from implementation coupling, changed files, debugging and test burden; give a brief rationale when the choice is not obvious. The worker must use only the stated worktree and allowed paths.

## Dispatch

Dispatch through the coordinator's `subagent` tool, one worker per subtask, with the bounded brief as the prompt:

| Difficulty | Agent | Model |
|---|---|---|
| trivial/standard | `worker-low` | `claude-code/claude-sonnet-5-5[1m]` + `variant: low` |
| moderate | `worker-medium` | `claude-code/claude-sonnet-5-5[1m]` + `variant: medium` |
| hard/critical | `worker-high` | `claude-code/claude-sonnet-5-5[1m]` + `variant: high` |

The worker's returned text is the dispatch record: it must carry the exact commands it ran and their raw output. A non-zero worker or provider exit is blocked after exactly one retry at the same tier.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
