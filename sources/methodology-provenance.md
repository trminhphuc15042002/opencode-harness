# Methodology Provenance

## Superpowers adapter

- Upstream: https://github.com/obra/superpowers
- Adopted concepts: discovery before design, executable plan, TDD where appropriate, fresh-context review.
- Installation decision: use a small local adapter instead of importing all upstream skills/hooks until a pinned revision receives a dedicated static/semantic supply-chain review.

## Ponytail guardrail

- Upstream: https://github.com/DietrichGebert/ponytail
- Adopted concept: YAGNI / anti-overengineering decision filter.
- Installation decision: use a local guardrail adapter; it does not override security, accessibility, observability or required domain complexity.
