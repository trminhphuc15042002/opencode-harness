---
name: worker-dispatch
description: Use when delegating an approved implementation subtask.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# Worker Dispatch

Dispatch only from a human-approved plan in its ticket worktree. State worktree, allowed paths, exclusions, acceptance criteria, verification and stop conditions. Worker returns evidence and requests evaluation; never final done.

## Route notice

Immediately before each implementation dispatch, show this exact shape, replacing placeholders with the approved planner selection and the selected worker effort:

```text
Route — Difficulty: <low|medium|high|critical>
Planner: gpt-5.6-sol / <low|medium|high>
Worker: grok-4.5 / <low|medium|high|not-dispatched>
```

Choose Difficulty and Worker effort independently for each subtask from implementation coupling, changed files, debugging and test burden; give a brief rationale when the choice is not obvious. The worker must use only the stated worktree and allowed paths.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
