# HARNESS-2 Implementation Plan

**Planning authority:** User-approved continuity/Obsidian plan plus Sol review session `20260731_101041_87dc46`.

## Scope
Documentation/template-only. No Hermes config, runtime code, vault write, automatic ingest, or HARNESS-1 activation.

## Slices
1. Expand `workflows/context-continuity.md` into a mechanism decision table and four procedures: normal continuation, focused compact, hard reset and recovery.
2. Expand `templates/session-handoff.md` with identity, Git state, evidence, security, approvals and next-action fields.
3. Align `OPERATING-GUIDE.md`, `obsidian/README.md` and `memory/ARCHITECTURE.md` on raw-review trust transition and optional approved publication.
4. Add narrow documentation contract tests only if the current test convention supports them; otherwise use validator + explicit testbench assertions.

## Acceptance-to-evidence map
| Acceptance | Evidence |
|---|---|
| Mechanisms distinguishable | Focused text assertions for `/compact`, `/clear`, `/rollback`, `/snapshot`, Git and handoff |
| Handoff is safe and complete | Template headings/assertions include state/evidence/next action and prohibition of secret/raw logs |
| Raw review boundary | Docs assert untrusted session input → evidence-backed sanitized Learning Card → human approval → optional publication |
| No runtime claim | Diff scope plus assertions forbid vault write/automatic ingestion/active HARNESS-1 claims |
| Harness health | `validate-harness.py`, unittest discovery, `git diff --check` |

## Stop conditions
Stop and return to user if implementation needs real vault access, changes runtime config, treats unmerged HARNESS-1 as active, or baseline tests fail unrelated to this branch.

## Independent gates
TestBench checks acceptance/document contracts; Arbiter reviews scope and consistency. Sentinel is selective because this ticket changes security-sensitive knowledge-boundary guidance but has no runtime change.
