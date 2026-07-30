# HARNESS-1 Steering — Hermes Session Worktree

User clarified that Hermes will be opened directly against each project folder and wants OpenChamber-like session isolation.

## Decision

Use **ticket/PR-scoped persistent worktrees**, not a new random worktree for every chat session.

```text
Repository (Hermes Project)
└── Ticket / PR (persistent named Git worktree + branch)
    ├── Hermes session A: implementation
    ├── Hermes session B: review feedback/fix
    └── Hermes session C: final verification
```

All sessions for the same ticket use the same worktree CWD and branch. New tickets/parallel implementations receive different worktrees.

Native `hermes -w` is useful for disposable parallel exploration, but it creates `<repo>/.worktrees/hermes-<random>` on branch `hermes/hermes-<random>` and cleans it on exit when no unpushed commits. It is not the canonical ticket/PR lifecycle.

OpenChamber advertises “isolated sessions per branch” and worktree merge-back. The Forge equivalent should preserve ticket identity, Huly/Jira URL, PR/MR evidence and handoff across session resume/compact.

## Required safety behavior

- `.forge/` task/session metadata must be locally ignored and never become PR content by default.
- Review feedback captured in a session resolves repository, ticket, branch and worktree from the bound workspace.
- `spec/`, `plans/`, `.forge/` and similar internal artifacts are not globally banned: repository policy decides what is versioned, while local-only harness artifacts stay outside the app diff.
