# HARNESS-5 — Integrate reviewed harness tickets

## Workspace
- Ticket type: Internal integration ticket explicitly approved by the owner.
- Base: `E:\config_harmess` `main` @ `9a232c5`.
- Branch: `ticket/harness-5-integrate-reviewed-harness-tickets`.
- Worktree: `E:\worktrees\config_harmess\HARNESS-5-integrate-reviewed-harness-tickets`.

## Goal
Prepare one isolated integration candidate that combines HARNESS-1 (`5fcca56`), HARNESS-2 (`c043f46`), HARNESS-3 (`6b63513`) and HARNESS-4 (`ea21047`), resolves the known H1/H2 `OPERATING-GUIDE.md` conflict intentionally, then obtains fresh integration evidence and independent review before any human merge decision.

## Acceptance criteria
1. Merge parents are pinned to the four stated immutable commits; no remote operation or `main` mutation.
2. Resolve H1/H2 documentation conflict by preserving all verified operational content without treating unmerged/optional capabilities as active incorrectly.
3. Preserve H4 guide status semantics after integration: integrated H1/H2/H3 capabilities must be described as present in the resulting branch, while runtime activation remains independently qualified.
4. Run the union test suite and validator; preserve any blocked evaluator/provider evidence rather than fabricating it.
5. Fresh Arbiter and Sentinel review the final integration diff and resolution.
6. Final output remains an integration branch only; human decides whether it becomes `main` and whether runtime skill/profile/vault activation occurs.

## Non-goals
- Do not write remote PR comments, change Huly/Jira, merge into `main`, deploy, enable plugins/MCPs, activate profiles/skills, write/index Obsidian, or bypass H1 TestBench capacity gate.

## Known risk
- H1 and H2 both edit `OPERATING-GUIDE.md`; a simulated sequence H1 → H2 conflicts there. The resolution must be reviewed as documentation/policy integration, not treated as a mechanical conflict choice.

## Required evidence
- `git log --parents`, `git diff --check`, merge-parent verification.
- `python -m unittest discover -s tests -v`.
- `python tools/validate-harness.py`.
- Focused review-learning, continuity, cross-review and guide contract tests.
- Fresh Arbiter/Sentinel final verdicts.

## Human gates
The owner decides: (a) accept/waive the known H1 independent TestBench provider-capacity blocker, (b) merge the reviewed integration candidate to `main`, and (c) perform any separate runtime activation.
