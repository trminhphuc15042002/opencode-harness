# HARNESS-4 Comprehensive Vietnamese Operating Guide — Implementation Plan

**Goal:** Produce a durable Vietnamese operator manual for the Forge/Hermes harness, with a clear boundary between `main`, ready-but-unmerged work, runtime snapshot and deferred capability.

**Decision:** Keep the change intentionally small and reversible: rewrite one guide, add one standard-library static contract test, and preserve detailed policy in linked canonical documents. Do not change runtime configuration, profiles, plugins, MCP servers, vault state or remote systems.

## Verified input inventory
- Base: `main` at `9a232c5`; HARNESS-4 is isolated at `ticket/harness-4-comprehensive-vietnamese-operating-guide`.
- Profiles observed: `default`, `forge`, `luna-ops`, `testbench`, `arbiter`, `sentinel`, `ui-qa`.
- Default-profile MCP observed: `codegraph` enabled.
- Plugin snapshot: `rtk-rewrite` enabled; bundled plugins are not enabled by default.
- Built-in memory is enabled; external memory provider is none.
- Compression/checkpoint settings and toolset state are captured as a runtime snapshot in the guide, not as permanent truth.
- HARNESS-1/HARNESS-2/HARNESS-3 have reviewed commits but are not merged into `main`; their content must be visibly labelled `READY/UNMERGED`.

## Steps
1. Add a focused static test that requires essential headings, status distinctions, Mermaid diagrams, safe recipes and valid relative links.
2. Run it before the guide rewrite to record the expected failure.
3. Replace `OPERATING-GUIDE.md` with Vietnamese sections for status conventions, source-of-truth map, folders/files, live configuration snapshot, profiles/roles, skills, MCP/tools/plugins, ticket lifecycle, continuity, review, learning/Obsidian, UI QA, cookbook and troubleshooting.
4. Use Mermaid diagrams; do not add a separate visual runtime or dependency.
5. Link canonical Markdown documents rather than duplicating their policy verbatim.
6. Run focused/full tests, validator and Git diff checks.
7. Commit an immutable final diff and request fresh Arbiter/Sentinel review.

## Changed paths
- `OPERATING-GUIDE.md`
- `tests/test_operating_guide_contract.py`
- `plans/HARNESS-4-task-brief.md`
- `plans/HARNESS-4-implementation-plan.md`

## Stop conditions
- Any claim about a live provider/profile/plugin/MCP cannot be verified.
- A required behaviour would activate config, profile, vault, or remote mutation.
- The content would expose credentials or imply a pending branch is active.

## Verification
```bash
cd E:/worktrees/config_harmess/HARNESS-4-comprehensive-vietnamese-operating-guide
python -m unittest discover -s tests -p 'test_operating_guide_contract.py' -v
python -m unittest discover -s tests -v
python tools/validate-harness.py
git diff --check main...HEAD
```
