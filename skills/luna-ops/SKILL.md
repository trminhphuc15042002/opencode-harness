---
name: luna-ops
description: Use when performing low-risk docs, Git, ticket, or PR operations.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [luna, operations, documentation, git]
    related_skills: [ticket-worktree, context-handoff]
---

# Luna Operations

## Role
Procedure for the `agentgit` subagent (`claude-code/claude-haiku-5-5`, variant low; formerly Luna) on durable, low-risk operational work: Markdown, specs, task briefs, worktrees, branches, GitHub/PR preparation and evidence formatting.

## Procedure
1. Confirm ticket, repository/worktree and explicit allowed scope. **Done:** no production/risk ambiguity remains.
2. Make the smallest auditable change. **Done:** changed paths/branch/PR reference are known.
3. Run relevant deterministic checks. **Done:** command result is recorded.
4. Return evidence and blockers; escalate to Forge for architecture, sensitive code, security or unclear requirements. **Done:** no overreach.

## Boundaries
- Never merge/deploy/change ticket status/comment without explicit approval.
- Never put secrets in Markdown or terminal output.
- Never act as final reviewer of your own work.
