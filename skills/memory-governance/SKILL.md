---
name: memory-governance
description: Use when proposing a reusable lesson from task evidence.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: [pr-review-learning]
---

# Memory Governance

Promote only evidence-backed, scoped lessons with owner/expiry. Project-local needs reviewer approval; global needs explicit human approval. Prefer a regression test or canonical rule over free-form memory.

## PR/MR review path

When the evidence is pasted PR/MR review feedback, use skill `pr-review-learning` and:

- `tools/capture-review-feedback.py` for learning-card candidates under `memory/candidates/review-feedback/`;
- `tools/promote-review-lesson.py` for gated promotion (`--human-approved` for global/Obsidian **and** for `scope=global` / `proposed_target=global_rule`);
- `tools/retrieve-review-lessons.py` at ticket/session intake (project/domain/tags/query; skip expired).

Every accepted technical lesson is a learning card (Context → Prevention). Prefer regression tests/rules/skills over free-form prose. Never store secrets or raw review dumps in accepted memory or Obsidian.
