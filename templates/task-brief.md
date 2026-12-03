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
- Gate: v2
- Difficulty: trivial|standard|moderate|hard|critical
- Files/area (allowed path globs): <glob>, <glob>   (comma-separated, no `{a,b}` braces)
- Out of scope: anything not needed by an AC above, plus: <named items>
- Protected changes allowed: none   (exact repo-relative paths, comma-separated; needed for migrations, Docker/compose, CI, ADR)
- UI: no | yes — Figma: <file> nodes <id>, <id> | yes — no Figma: <reference screenshot path>   (only an exact `no` turns the UI gate off)
- Sentinel: no | yes — <surface: auth, authorization, secrets, PII, payments, migration, untrusted input, command execution, crypto, dependency trust, deployment>   (only an exact `no` turns the security gate off)
- Review route:
- Cards: auto
- Reuse gate: on
<!-- API work only (move the lines out of this comment to use them; a brief without them is unchanged):
"- API-first: on"                  the ACs below that a live request must prove are listed next
"- API ACs: AC1, AC3"              numbered ACs that exist in ## Intent
"- API paths: <glob>, <glob>"      optional: where the API code lives, to date the evidence (default for a back-end brief: Files/area)
"- Needs API evidence: yes"        front-end brief: `tools/brief.py build` refuses until `.forge/api-evidence.md` passes `tools/api_evidence.py`
Evidence format: templates/api-evidence.md -->
<!-- Only the human may add (one line each, the gate checks the format):
"- Mock-ok: <path> — <reason>"                                   clears a `## Mock data` FAIL for that path (front-end brief)
"- UI gate waived: all — <who> <YYYY-MM-DD> <reason>"          turns the whole UI gate off
"- UI items waived: <who> <YYYY-MM-DD> <items and reason>"      gate stays on, ui-qa skips those rows
"- Delta accepted: <who> <YYYY-MM-DD> <HEAD sha> <reason>"      pushes a commit made after the reviews -->


## Goal

## Assumptions
- [ok|ask]

## Acceptance checklist
- [ ] AC1 → <observable pass/fail check>

## Reuse
Required while the Mandate has `- Reuse gate: on` (the only valid value; workers then get the `reuse` card). From context-explorer's `## Reuse candidates`: one row per thing the change needs (function, component, hook, query, validator, config, test helper). Write `n/a — no new code` when nothing is added.
| need | candidate path:symbol | decision (reuse/extend/new) | reason |
|---|---|---|---|
| <need> | <path:symbol or none found> | reuse | <one-line reason> |
<!-- A copy of >= 12 lines that must stay fails `tools/verify.py` unless the human adds, one per line:
"duplicate-ok: <path> — <reason>" -->

## Verify command
```text
python E:/config_harmess/tools/verify.py --repo <worktree> <baseline>
```

## Design checks (when the plan touches data, an API, a background job, load or partial failure)
Copied verbatim from the plan's `## Design checks` (skill `system-design-review`); each line is checkable in code.

## Contract and edge cases (optional)

## Risk / rollback (optional)

## Prior lessons

## Changes log
(moderate+ only. Every ticket has Intent and Mandate, because `tools/forge_gate.py` reads them before any push; trivial/standard omit only the Changes log and plan-review.)
