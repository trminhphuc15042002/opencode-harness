# HARNESS-2 — Context continuity and approved Obsidian learning guidance

## Workspace
- URL / owner: Internal harness ticket created with user approval; no external tracker URL.
- Repository / base: `E:\config_harmess` / `main` @ `9a232c5`.
- Worktree / branch: `E:\worktrees\config_harmess\HARNESS-2-context-continuity-and-approved-obsidian-learning-guidance` / `ticket/harness-2-context-continuity-and-approved-obsidian-learning-guidance`.

## Goal
Make the approved normal-continuation, hard-reset handoff, recovery, and review-feedback-to-Obsidian boundaries executable and unambiguous in canonical harness documentation/templates. Do not activate a runtime Obsidian connection or write to the real vault.

## Acceptance criteria
- [ ] `workflows/context-continuity.md` distinguishes `/compact`, `/clear`/new session, `/rollback`, `/snapshot`, Git, and durable handoff.
- [ ] It provides normal continuation, focused compact, hard-reset, and recovery procedures with verification steps.
- [ ] `templates/session-handoff.md` captures ticket/worktree/branch/base/HEAD, decisions, evidence, blockers, changed paths and next atomic action; it explicitly excludes secrets/raw transcript.
- [ ] Operating and Obsidian documentation say raw team review is untrusted session input, never automatic durable knowledge; human approval is for a sanitized, evidence-backed Learning Card—not raw feedback.
- [ ] Documentation accurately states that Obsidian publication is optional, cross-project, human-approved, and does not write to the vault in this ticket.
- [ ] `python tools/validate-harness.py` and `git diff --check` pass.

## Contract and edge cases
- `/compact` is lossy active-context compression, not a user-managed Markdown handoff.
- Durable handoff is required before `/clear` only for unfinished ticket hard reset/pause/transfer; it is not required after ordinary compact.
- Git remains canonical source history; filesystem checkpoint is recovery only.
- Do not imply `OBSIDIAN_VAULT_PATH` is connected or promotion capability from HARNESS-1 is merged.
- Never place raw transcript, source comments, credentials, PII, or unverified claims into Obsidian guidance/templates.

## Risk / rollback
Documentation-only scope. Rollback is reverting this ticket branch. No runtime configuration, external vault, ticket system, or authentication changes.

## Verification
```text
python E:/worktrees/config_harmess/HARNESS-2-context-continuity-and-approved-obsidian-learning-guidance/tools/validate-harness.py
python -m unittest discover -s E:/worktrees/config_harmess/HARNESS-2-context-continuity-and-approved-obsidian-learning-guidance/tests

git -C E:/worktrees/config_harmess/HARNESS-2-context-continuity-and-approved-obsidian-learning-guidance diff --check main...HEAD
```

## Stop conditions
- Any scope requires real Obsidian vault write, runtime config edit, secret/token, or external API access.
- Docs would claim unmerged HARNESS-1 behavior as active.
- Validator/test failure not explained and fixed.

## Approval
- [x] User approved continuity/Obsidian design on 2026-07-31.
- [ ] Human merge gate after independent evidence/review.
