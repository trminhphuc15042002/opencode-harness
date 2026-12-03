---
name: sentinel-risk
description: Use when a task touches a security-sensitive surface.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Sentinel Risk

Trigger on the surfaces of the `- Sentinel:` line in `templates/task-brief.md`: auth, authorization, secrets, PII, payments, migration, untrusted input, command execution, crypto, dependency trust, deployment. A public API counts as untrusted input plus authorization; infrastructure counts as deployment. Record evidence, severity and remediation/accepted-risk decision.

An accepted risk names the finding, who is exposed and until when; only the human accepts it, with their own `- Sentinel risk accepted: <who> <YYYY-MM-DD> <reason>` line in the brief's Mandate.

For guards that restrict an agent's tool calls (pre-tool hooks, shell/git rules, diff scanners, secret detectors), work through `references/agent-guard-bypasses.md` and probe each item with a real call through the guard. Before asking for a wider guard, read `references/guard-scope-accidental-vs-deliberate.md`: a fence built for an accident is not judged as if it had to stop a deliberate bypass.

Prefer coarse fail-closed rules over emulating shell semantics. When a remediation round's own fix is the source of the next finding (a regression versus the previous SHA), recommend replacing that mechanism with a coarse block rule rather than patching it again; compare every probe against the previous SHA so regressions are named as such.
