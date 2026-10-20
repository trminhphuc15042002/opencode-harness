---
name: ticket-worktree
description: Use when starting a named Huly or Jira code ticket.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Ticket Worktree

Capture identity and acceptance criteria, verify base repository safety, then run `tools/new-ticket-worktree.py`. Work only in the returned worktree (`SESSION_CWD`). Reject duplicate branch/worktree or dirty base unless explicitly allowed.

## Durable session binding (OpenChamber-like)

- One **ticket/PR** maps to one **persistent** named Git worktree + branch.
- One or more OpenChamber/OpenCode sessions use that same worktree as CWD (not a new random worktree per chat).
- `--dry-run` prints `SESSION_CWD` / `BRANCH` and must not mutate git.
- Do **not** use disposable worktrees (OpenChamber `session.moveToWorktree`) for the ticket/PR lifecycle.
- Ensure `.forge/` stays local-only (tool excludes it before writing `task.md`).
