# Obsidian Integration Boundary

- Current known vault: `C:\Users\trmin\ObsidianMind`
- Canonical Forge harness: `E:\config_harmess`

ObsidianMind stores durable human-readable knowledge across projects: stable decisions, cross-project lessons, project maps, rationale and runbooks. It does **not** replace Git history, worktree artifacts, test output, ticket systems or reviewed harness rules.

Use this flow:

```text
Ticket/worktree evidence
→ harness lesson candidate (`memory/candidates/`)
→ review + human approval
→ accepted lesson (`memory/accepted/`) or test/rule/skill
→ concise evergreen Obsidian note when the knowledge is useful cross-project
```

Never put credentials, OAuth tokens, raw transcript exports, or unreviewed guesses in the vault.

See [[Forge Harness — Hướng Dẫn Vận Hành]] (or `E:\config_harmess\OPERATING-GUIDE.md`) for the full operating guide.
