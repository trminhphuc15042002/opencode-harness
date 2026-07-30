---
name: ticket-worktree
description: Use when starting a named Huly or Jira code ticket.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# Ticket Worktree

Capture identity and acceptance criteria, verify base repository safety, then run `tools/new-ticket-worktree.py`. Work only in the returned worktree. Reject duplicate branch/worktree or dirty base unless explicitly allowed.
