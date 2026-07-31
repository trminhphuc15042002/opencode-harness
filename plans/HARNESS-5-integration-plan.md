# HARNESS-5 Integration Plan

**Goal:** Build a reviewable integration candidate from H1 `5fcca56`, H2 `c043f46`, H3 `6b63513`, and H4 `ea21047` without moving `main`, remote writes, runtime activation or vault writes.

## Merge order

1. H1 — review-learning tooling/security gates and durable ticket-session behavior.
2. H2 — continuity/Obsidian boundary; resolve its guide conflict with H1 preserving both policy sets.
3. H3 — working principles and local read-only cross-review artifacts.
4. H4 — comprehensive guide; reconcile it as the final operator-guide structure.

Use merge commits, not rebase/squash/cherry-pick, to retain the four approved immutable parent tips in provenance.

## Final-guide reconciliation contract

The final guide must say all of the following simultaneously:

- H1/H2/H3/H4 are **present in HARNESS-5 integration candidate**.
- The candidate is **not `main`** until a separate human decision.
- Git presence does not prove profile/skill/plugin/MCP/Obsidian runtime activation.
- H1 review-learning security gates, H2 compact/handoff/rollback/publication boundaries, H3 untrusted read-only cross-review boundaries and H4 operator cookbook remain present.
- No automatic vault write, no remote mutation, no credential content.

## Evidence sequence

1. Verify exact merge parents and conflict-marker absence.
2. Focused H1/H2/H3/H4 tests.
3. Full unittest discovery, harness validator and `git diff --check` from `9a232c5` to final integration HEAD.
4. Fresh Arbiter and Sentinel review of the final integration diff.
5. Record H1 TestBench capacity blocker honestly; only a named human may accept/waive it.

## Explicit non-goals

No merge to `main`, no push/PR API, no Huly/Jira mutation, no profile/skill/MCP/plugin activation, no Obsidian write/indexing, and no bypass of the H1 TestBench gate.
