---
name: boring-guardrail
description: Use when evaluating whether a proposed solution is over-engineered.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [ponytail, yagni, simplicity, architecture]
    related_skills: [forge-fullstack, arbiter-review]
---

# Boring Solution Guardrail

## Decision questions
Before adding a dependency, abstraction, layer, feature flag, framework or generic utility, ask:

1. What approved acceptance criterion requires it now?
2. What is the smallest local alternative?
3. What maintenance and rollback cost does it add?
4. Is the abstraction supported by at least two concrete current use cases?

## Rule
Reject speculative flexibility and cleverness that do not buy present verified value. Do not use this guardrail to remove necessary accessibility, security, observability, validation or domain complexity.

## Completion
The plan/review either names the concrete reason for added complexity or chooses the simpler path.
