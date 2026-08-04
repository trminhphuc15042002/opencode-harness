# Methodology Provenance

## Superpowers adapter

- Upstream: https://github.com/obra/superpowers
- Adopted concepts: discovery before design, executable plan, TDD where appropriate, fresh-context review.
- Installation decision: use a small local adapter instead of importing all upstream skills/hooks until a pinned revision receives a dedicated static/semantic supply-chain review.

## Ponytail guardrail

- Upstream: https://github.com/DietrichGebert/ponytail
- Adopted concept: YAGNI / anti-overengineering decision filter.
- Installation decision: use a local guardrail adapter; it does not override security, accessibility, observability or required domain complexity.

## Matt Pocock skills (vendored)

- Upstream: https://github.com/mattpocock/skills (MIT)
- Pinned revision: `2ab958093e83e0ec752e6c1c5932da465bf23e0c` (main)
- Installed: `skills/matt-pocock/engineering` (17 skills) + `skills/matt-pocock/productivity` (5 skills), vendored as-is for the dedicated `matt` agent. `skills/deprecated/*` and `skills/in-progress/*` excluded.
- License file: `skills/matt-pocock/LICENSE`.
- Update: re-clone upstream at a pinned revision and replace the two directories; keep `LICENSE` and this entry in sync.

## Impeccable UI skill (vendored)

- Upstream: https://github.com/pbakaus/impeccable (Apache-2.0)
- Installed: `skills/impeccable` from the repo's `.opencode/skills/impeccable` provider build (the OpenCode-tailored build). Node >= 22.18 required (system has v24.18).
- Purpose: frontend design/shape/critique/audit/polish for FE work routed from `matt` or `forge`.
- License: Apache-2.0 (see `skills/impeccable` SKILL.md frontmatter; upstream repo LICENSE).
