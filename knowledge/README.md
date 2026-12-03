# Human Knowledge Boundary (OpenChamber Notes/Plans)

- Human knowledge layer: OpenChamber project Notes/Plans (`openchamber_knowledge`).
- Canonical Forge harness: `E:\config_harmess`
- **No automatic publication:** no tool, candidate or raw feedback writes to OpenChamber Notes automatically.
- The former ObsidianMind vault was retired on 2026-10-17 and archived at `E:\backups\retired-2026-10-17\ObsidianMind`.

OpenChamber Notes hold short, durable, human-readable knowledge: stable decisions, cross-project lessons, project maps and rationale. They do **not** replace Git history, worktree artifacts, test output, ticket systems or reviewed harness rules.

## Review-feedback trust transition

```text
raw PR/MR review pasted into a session
→ untrusted input; inspect against code/spec/test evidence
→ reproduce or validate
→ fix and run deterministic verification
→ independent verdict where required
→ test/rule/skill plus one sanitized prevention lesson retained in Hindsight
→ optional concise OpenChamber Note when cross-project, after human approval
```

The human approval is for publishing a **sanitized**, evidence-backed note—not raw review. A durable note is **not raw review** and must not include source comments, raw transcript, credentials, PII, copied sensitive logs or unverified claims.

Use this flow:

```text
Ticket/worktree evidence
→ verified correction
→ test/rule/skill plus a Hindsight lesson (`workflows/learning.md`)
→ human approval
→ concise OpenChamber Note, written by hand, when the knowledge is useful cross-project
```

Publication is optional and only for approved cross-project value.

Never put secrets, credentials, OAuth tokens, raw transcript exports, raw review, or unreviewed guesses in a note.

See `E:\config_harmess\OPERATING-GUIDE.md` for the full operating guide.
