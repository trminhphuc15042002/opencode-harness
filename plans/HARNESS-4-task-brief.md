# HARNESS-4 — Comprehensive Vietnamese operating guide

## Workspace
- URL / owner: Internal harness documentation ticket created from explicit user request.
- Repository / base: `E:\config_harmess` @ `main` (`9a232c5`).
- Worktree: `E:\worktrees\config_harmess\HARNESS-4-comprehensive-vietnamese-operating-guide`.
- Branch: `ticket/harness-4-comprehensive-vietnamese-operating-guide`.

## Goal
Rewrite `OPERATING-GUIDE.md` in Vietnamese as a durable, navigable operator manual that consolidates verified current harness/Hermes configuration, workspace lifecycle, roles, skills, MCP/plugins/tools, context continuity, learning/Obsidian boundaries and practical command recipes.

## Acceptance criteria
1. Retains useful existing guidance and incorporates approved HARNESS-2/HARNESS-3 operating semantics without claiming their branches are merged/activated.
2. Distinguishes verified current state from planned/pending/optional features and never exposes secrets or credentials.
3. Covers repository/worktree, active profiles/models, configuration guardrails, skills, agents, MCP, plugins/runtime tooling, ticket flow, review flow, `/compact`/handoff/rollback/Git, learning/Obsidian and troubleshooting.
4. Includes concise Mermaid flow/mindmap diagrams rendered by Markdown; no external diagram dependency.
5. Includes copyable Windows Git-Bash commands that do not mutate remote systems by default.
6. Adds focused documentation contract tests; `validate-harness.py`, tests and `git diff --check` pass.
7. Independent Arbiter and Sentinel review approve the immutable final diff.

## Non-goals / hard boundaries
- Do not modify live Hermes config, profiles, MCP/plugins, OAuth, vault content, or any external service.
- Do not merge HARNESS-1/2/3, activate their skills, or claim those ticket features are active on `main`.
- Do not install PR-Agent or add remote provider integrations.

## Verification
- `python -m unittest discover -s tests -v`
- `python tools/validate-harness.py`
- `git diff --check main...HEAD`
- fresh-context Arbiter and Sentinel verdicts.

## Human gates
Merge, profile/skill activation, plugin/MCP configuration changes, vault wiring/writes and remote actions remain explicit owner decisions.
