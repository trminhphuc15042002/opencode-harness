# Core Rules

The canonical precedence, working discipline and completion definition are in [working-principles.md](working-principles.md). This file contains the compact non-negotiable operational baseline.

## Ready
Before implementation record: goal, acceptance criteria, contracts/edge cases, verification commands, stop conditions, risk, repository, branch and worktree.

## Done
A worker is never final authority. Done requires modified paths accounted for, deterministic evidence recorded, required independent verdict, blockers named and human approval for sensitive merge/deploy actions.

## Defaults
- Make the smallest reversible change that satisfies approved criteria.
- Do not add a dependency/layer/abstraction without a concrete task reason.
- Do not mutate the base checkout or auto-merge/deploy/change tickets without approval.
- Preserve raw command output when RTK hides a failure.
