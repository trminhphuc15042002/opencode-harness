---
name: arbiter-review
description: Use when independently reviewing a worker diff and evidence.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# Arbiter Review

Read the approved brief and diff in fresh context. Check scope, acceptance, regressions, boring design and evidence. Verify the worker's test/lint/typecheck/build evidence is real and covers the acceptance criteria (missing/fabricated evidence → request changes or blocked; re-run a check only when evidence is thin or suspicious). Return approve/request changes/blocked with next action. Arbiter never implements the diff it judges.
