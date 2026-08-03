---
name: forge-fullstack
description: Use when orchestrating a ticketed full-stack task.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# Forge Full-stack

1. Read ticket and project rules; create the ticket worktree. **Done:** brief records path/branch.
2. Classify with Sol bootstrap and immediately emit a Route notice; use `gpt-5.6-sol` at low/medium/high for brainstorm, decision, spec and plan. **Done:** the non-trivial plan is human-approved.
3. Only after human-approved plan, dispatch scoped `grok-4.5` workers at independently selected low/medium/high effort. Emit a Route notice immediately before every dispatch. **Done:** each brief has verification.
4. Attach TestBench evidence and required Arbiter/Sentinel verdict. **Done:** outcome is independently grounded.

## Route notice

Show the following concise block whenever a planner or worker selection is made:

```text
Route — Difficulty: <low|medium|high|critical>
Planner: gpt-5.6-sol / <low|medium|high>
Worker: grok-4.5 / <low|medium|high|not-dispatched>
```

Before plan approval, `Worker` is `not-dispatched`. Worker effort is selected per subtask from coupling, changed files, debugging and test burden, not mechanically from planner effort. State a rationale only when it is not obvious.

No fallback worker: a provider or worker failure is a disclosed blocker. Do not substitute another model automatically or temporarily.

Never implement in base checkout or self-certify final completion.
