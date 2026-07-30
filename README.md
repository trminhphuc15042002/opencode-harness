# Full-stack AI Development Harness

Canonical Markdown-first workflow for a ticketed full-stack developer. Hermes runtime configuration, OAuth and secrets remain Hermes-managed; this repository never stores credentials.

## Principles
1. **No repeated explanation:** durable context is in tickets, repository docs, decisions and narrow handoffs.
2. **Decision-first:** write the decision/spec before production code.
3. **Evidence over assertion:** tests, typecheck, lint and build outputs are truth.
4. **Boring is beautiful:** minimize dependencies, layers and irreversible complexity.
5. **Ticket-first isolation:** every code task gets a named ticket and a durable isolated Git worktree used as Hermes `SESSION_CWD` (not disposable `hermes -w`).

## Source-of-truth boundary

| Source | Owns |
|---|---|
| Huly/Jira | Requirements, ownership, status |
| Project repo | Code, ADRs, project `AGENTS.md`, evidence |
| This repo | Reusable harness rules/workflows/templates |
| ObsidianMind | Cross-project durable knowledge |
| Hermes state | OAuth, session history, runtime config |

Start at `workflows/ticket-to-worktree.md`; run `tools/validate-harness.py` after changes. For agent/skill/MCP/folder/Obsidian operating procedures, read [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md).

## PR/MR review learning

Reusable review corrections are captured only after review feedback exists (not on push). Use skill `pr-review-learning`, `tools/capture-review-feedback.py`, gated `tools/promote-review-lesson.py`, and session intake `tools/retrieve-review-lessons.py`. Global scope/target or global/Obsidian promotion requires explicit `--human-approved`. Lessons use the learning-card schema. Tests: `python -m unittest discover -s tests -p 'test_review_feedback_memory.py' -v`.

## UI/UX evidence gate

UI work starts only after `templates/ui-evidence-matrix.md` identifies the approved reference, route/state, viewports and visual/interaction acceptance criteria. Use `workflows/ui-ux-evidence.md` for the gate.

`ui-qa` is a dedicated Hermes profile with the Browser Use MCP. It attaches only to the isolated local Chromium CDP endpoint (`127.0.0.1:9223`) launched with `tools/start-ui-qa-chrome`; it never attaches to a personal browser profile. Browser Use evidence supplements deterministic Playwright/a11y checks and independent review—it does not invent missing design intent.
