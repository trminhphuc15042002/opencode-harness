---
name: forge-fullstack
description: Use when orchestrating a ticketed full-stack task.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Forge Full-stack

1. Read ticket and project rules; dispatch `agentgit` to create the ticket worktree/branch. **Done:** brief records path/branch.
2. Classify in Forge and immediately emit a Route notice; use `brainstorm-low` (easy) or `brainstorm` (medium-hard) for decision, spec and plan; moderate+ plans pass `plan-review` (Forge's Plan review gate) before the human sees them. **Done:** the non-trivial plan is human-approved.
3. Only after human-approved plan, dispatch scoped `worker-low` / `worker-medium` / `worker-high` (`claude-code/claude-sonnet-5-5[1m]`, variant low/medium/high). Emit a Route notice immediately before every dispatch. **Done:** each brief has verification.
4. Dispatch `agentgit` for low-risk Git/PR execution: stage only approved paths, commit, push, read/create/update PRs, and send an explicitly approved PR/ticket comment or ping. **Done:** exact remote mutation has a human gate and `agentgit` returns the remote reference/evidence.
5. Worker self-checks (tests/lint/typecheck/build) and returns raw evidence; attach it with the required Arbiter/Sentinel verdict. **Done:** outcome is independently grounded.

## Route notice

Show the following concise block whenever a planner or worker selection is made:

```text
Route - Difficulty: <trivial|standard|moderate|hard|critical>
Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>
Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

Before plan approval, `Worker` is `not-dispatched`. Worker effort is selected per subtask from coupling, changed files, debugging and test burden, not mechanically from planner effort. State a rationale only when it is not obvious.

No fallback worker: a provider or worker failure is a disclosed blocker. Do not substitute another model automatically or temporarily.

Never implement in base checkout or self-certify final completion.
