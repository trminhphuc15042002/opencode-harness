# Context Continuity

Use native Hermes `/compact` for normal continuation; do not `/clear` after ordinary compaction.

Before hard reset, long pause, ticket switch or agent transfer, write `memory/sessions/<project>/<ticket>/...-handoff.md` from the template. Verify ticket, worktree, branch, decisions, evidence and next atomic action. New sessions load only project `AGENTS.md`, ticket brief, relevant ADRs and this handoff.

A handoff indexes durable evidence; it is not a transcript replacement.
