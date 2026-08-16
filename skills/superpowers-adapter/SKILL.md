---
name: superpowers-adapter
description: Use when applying the core spec, TDD, review delivery discipline.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [workflow, superpowers, tdd, review]
    related_skills: [forge-fullstack, test-driven-development, requesting-code-review]
---

# Superpowers Methodology Adapter

## Scope
This is a deliberately small adapter for the workflow principles adopted from `obra/superpowers`; it does not blindly import its whole skill pack or hooks.

## Flow
1. Brainstorm/discover before committing to a design. **Done:** decision and alternatives are written.
2. Create an executable plan/spec before production code. **Done:** acceptance, verification and stop conditions are explicit.
3. Prefer TDD when behavior changes: get a targeted failure, implement minimally, rerun and refactor only with green evidence. **Done:** relevant evidence exists.
4. Use fresh-context review before claiming completion. **Done:** worker self-check evidence plus an Arbiter verdict are attached.

## Guardrail
Project rules and the user ticket outrank this adapter. Do not invoke a large framework process for a one-line low-risk correction.
