# Reviewing a teammate's MR and commenting on it (direct user request)

Applies when the user says "review MR !N and comment on it" (not the pinned, non-executing `cross-pr-review` subagent mode). No ticket work, no worker dispatch, no code edits.

## Steps
1. `glab mr view N` for title/description/source branch; `git fetch origin`; diff with `git diff origin/main...origin/<source-branch>` (three dots, so a rebased branch shows only its own commits). The browser fetch of the MR page returns only a cookie banner; use glab.
2. Check every claim in the MR description against the branch: `git ls-tree -r --name-only <branch>` for files it says exist (e.g. a down/rollback script), counts (triggers, tests), lists of what is covered.
3. Read the ticket AC and the ADR/spec the MR cites; list deviations the MR did NOT declare.
4. For DB/trigger migrations, probe instead of only reading: install `@electric-sql/pglite` in `$TMPDIR/<probe>`, apply the migration files split on `--> statement-breakpoint`, run adversarial cases in a `node --input-type=module -` heredoc (Forge cannot write files; stdin execution avoids that). Cases that found real gaps: UPDATE/DELETE on non-append-only tables after lock; rows mixing company/period/date across parent-child tables (triggers keyed on ids without company_id); parent row with no child in a restricted state; non-superuser role (`CREATE ROLE`, `SET ROLE`) because `SELECT ... FOR SHARE` needs UPDATE privilege; `TRUNCATE ... CASCADE`.
   Fix the probe's own data bugs before reporting a case as "rejected"; a rejection by an unrelated trigger proves nothing.
5. Post with `glab mr note N -m "$(cat file.md)"` (the --message flag is deprecated but works). Write the note in the user's language (Vietnamese for Nexora).

## Comment shape
- Verdict line first: how many items block merge.
- State exactly what was and was not run (e.g. tests/lint/pipeline not run locally).
- What matched (briefly), then blockers, then should-fix/ledger items, each with the observed result of the probe, plus a concrete fix.
- Separate undeclared gaps from the ones the MR already lists as out of scope; do not repeat the latter.
