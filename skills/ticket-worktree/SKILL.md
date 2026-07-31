---
name: ticket-worktree
description: Use when starting a named Huly or Jira code ticket.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# Ticket Worktree

Capture identity and acceptance criteria, verify base repository safety, then run `tools/new-ticket-worktree.py`. Work only in the returned worktree (`SESSION_CWD`). Reject duplicate branch/worktree or dirty base unless explicitly allowed.

## Durable session binding (OpenChamber-like)

- One **repository** may map to one Hermes Project.
- One **ticket/PR** maps to one **persistent** named Git worktree + branch.
- One or more Hermes chat sessions use that same worktree as CWD (not a new random worktree per chat).
- Optional: `--hermes-project <slug>` runs `hermes project add-folder <project> <worktree> --label <ticket>`.
- Optional: `--activate-project` runs `hermes project use <project>` only when explicitly requested.
- `--dry-run` prints `SESSION_CWD` / `BRANCH` / `PROJECT` and must not mutate git or Hermes.
- Do **not** use native `hermes -w` for ticket/PR lifecycle (it creates disposable `.worktrees/hermes-<random>`).
- Ensure `.forge/` stays local-only (tool excludes it before writing `task.md`).
