# <ID> — <Title>
- Branch:
- Base:
- Worktree:
- Ticket URL:
- Status: draft|accepted · Revision: <n> · Accepted by: <human> "<quote>" <time>

## Intent
Source: huly <ID> read <time> | chat <time>. Problem and users in one line, then the acceptance criteria verbatim, numbered:
- AC1: <verbatim>
- AC2: <verbatim>

## Mandate
- Difficulty: trivial|standard|moderate|hard|critical
- Files/area (allowed path globs): <glob>, <glob>   (comma-separated, no `{a,b}` braces)
- Out of scope: anything not needed by an AC above, plus: <named items>
- Protected changes allowed: none   (exact repo-relative paths, comma-separated; needed for migrations, Docker/compose, CI, ADR)
- UI: no | yes — Figma: <file> nodes <id>, <id> | yes — no Figma: <reference screenshot path>   (only an exact `no` turns the UI gate off)
- Review route:
<!-- Only the human may add: "- UI gate waived: <who> <date> <reason>" -->


## Goal

## Assumptions
- [ok|ask]

## Acceptance checklist
- [ ] AC1 → <observable pass/fail check>

## Verify command
```text
bash scripts/check.sh <baseline>
```

## Design checks (when the plan touches data, an API, a background job, load or partial failure)
Copied verbatim from the plan's `## Design checks` (skill `system-design-review`); each line is checkable in code.

## Contract and edge cases (optional)

## Risk / rollback (optional)

## Prior lessons

## Changes log
(moderate+ only. Every ticket has Intent and Mandate, because `tools/forge_gate.py` reads them before any push; trivial/standard omit only the Changes log and plan-review.)
