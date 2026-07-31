# HARNESS-3 Implementation Plan

**Planning authority:** User-approved Hermes-native/read-only-first plan plus Sol review session `20260731_101157_73e45d`.

## Scope
Version-controlled policy/skill/agent/workflow/template contract only. No provider credentials, APIs, webhooks, CI, remote comments, merge/push, PR-Agent install or dependency change.

## Slices
1. Add one canonical working-principles/precedence policy and a trusted-project-instruction template.
2. Add `writing-skills` behavioral TDD skill with pinned Superpowers provenance, deliberately complementary to existing structural authoring skill.
3. Add cross-review report schema/template.
4. Add callable `cross-review` reviewer role and `cross-pr-review` skill; enforce read-only, pinned SHAs, untrusted-content handling, stale-head invalidation and Sentinel routing.
5. Add cross-review orchestration workflow and narrow contract tests.

## Acceptance-to-evidence map
| Acceptance | Evidence |
|---|---|
| Precedence/trust boundary | Contract assertions inspect canonical policy and reviewer skill |
| Skills non-overlap | Assertions check cross-reference and distinct scope |
| Read-only review | Contract forbids remote mutation/API/token/merge/comment language |
| SHA/evidence schema | Template and skill assertions require base/head, location, evidence, impact, verification |
| Stale/injection/Sentinel | Synthetic contract cases cover each decision path |
| Harness health | `validate-harness.py`, unittest discovery, `git diff --check` |

## Stop conditions
Stop if repository convention is ambiguous, any work needs credentials/network/API/write integration, or a new framework/dependency is proposed without a concrete second use case.

## Independent gates
TestBench runs contract suite; Arbiter checks boring scope/consistency; Sentinel reviews untrusted-input/security-routing contract. Human gate remains required before merge and any future remote posting.
