---
name: sentinel-risk
description: Use when a task touches a security-sensitive surface.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Sentinel Risk

Trigger on auth, payments, PII, migrations, untrusted input, command execution, public APIs, secrets or infrastructure. Record evidence, severity and remediation/accepted-risk decision.

For guards that restrict an agent's tool calls (pre-tool hooks, shell/git rules, diff scanners, secret detectors), work through `references/agent-guard-bypasses.md` and probe each item with a real call through the guard.

Prefer coarse fail-closed rules over emulating shell semantics. When a remediation round's own fix is the source of the next finding (a regression versus the previous SHA), recommend replacing that mechanism with a coarse block rule rather than patching it again; compare every probe against the previous SHA so regressions are named as such.
