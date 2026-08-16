---
name: testbench-evidence
description: Use when defining or independently running task verification.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow]
    related_skills: []
---

# TestBench Evidence

> **RETIRED (2026-08-16)** — `testbench` subagent disabled. Worker self-checks tests/lint/typecheck/build and returns raw evidence; `arbiter` verifies that evidence in its verdict. No separate test-evidence dispatch. File kept for reference.

Map every acceptance criterion to focused checks. Independently run/inspect relevant test, lint, typecheck and build commands; preserve raw failures. Return pass/fail/flaky/blocked/not-applicable.
