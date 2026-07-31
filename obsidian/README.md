# Obsidian Integration Boundary

- Current known vault: `C:\Users\trmin\ObsidianMind`
- Canonical Forge harness: `E:\config_harmess`
- Runtime connection / automatic vault write: **not active by this document**
- **No automatic vault write** is enabled by this document or this ticket.

ObsidianMind stores durable human-readable knowledge across projects: stable decisions, cross-project lessons, project maps, rationale and runbooks. It does **not** replace Git history, worktree artifacts, test output, ticket systems or reviewed harness rules.

## Review-feedback trust transition

```text
raw PR/MR review pasted into a Hermes session
→ untrusted input; inspect against code/spec/test evidence
→ reproduce or validate
→ fix and run deterministic verification
→ independent verdict where required
→ sanitized Learning Card candidate
→ human approval
→ accepted lesson/test/rule/skill
→ optional concise Obsidian publication when cross-project
```

The human approval is for the **sanitized**, evidence-backed Learning Card—not raw review. A durable note is **not raw review** and must not include source comments, raw transcript, credentials, PII, copied sensitive logs or unverified claims.

Learning Card required fields:

```text
Context
Problem
Root cause
Solution
Verification
Lesson
Prevention
```

Use this flow:

```text
Ticket/worktree evidence
→ harness lesson candidate (`memory/candidates/`)
→ review + human approval
→ accepted lesson (`memory/accepted/`) or test/rule/skill
→ concise evergreen Obsidian note when the knowledge is useful cross-project
```

Publication is optional and only for approved cross-project value. This ticket does not configure a vault provider, connect `OBSIDIAN_VAULT_PATH`, or write any vault note.

Never put secrets, credentials, OAuth tokens, raw transcript exports, raw review, or unreviewed guesses in the vault.

See [[Forge Harness — Hướng Dẫn Vận Hành]] (or `E:\config_harmess\OPERATING-GUIDE.md`) for the full operating guide.
