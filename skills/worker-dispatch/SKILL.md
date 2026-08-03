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

## Explicit-effort launcher

For an approved Grok implementation dispatch, use `tools/grok_worker_dispatch.py`, not `delegate_task`, so the requested effort is an actual Hermes child-process argument:

```bash
python tools/grok_worker_dispatch.py \
  --ticket <TICKET> --worktree <ticket-worktree> \
  --effort <low|medium|high> --prompt <bounded-worker-brief>
```

The launcher fixes `grok-4.5` / `xai-oauth`, passes `--reasoning <effort>`, uses the existing durable ticket worktree (never `hermes -w`), and writes a local ignored record under `.forge/evidence/`. That record proves the requested invocation, not correctness of the implementation or provider-side effective reasoning. A non-zero worker/provider exit is blocked after exactly one invocation.

No fallback worker: failure of the selected worker or provider is reported as blocked. Do not replace it with another model automatically or temporarily.
