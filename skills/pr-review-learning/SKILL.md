---
name: pr-review-learning
description: Use when pasting PR/MR review feedback to capture reusable lessons.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [forge, fullstack, workflow, review, memory]
    related_skills: [memory-governance, sentinel-risk, arbiter-review]
---

# PR / MR Review Learning

Turn **pasted PR/MR review corrections** into evidence-gated lesson candidates. Never auto-promote to global memory or Obsidian.

## When to use

- Cross-review feedback was received on a PR/MR (not at `git push` time).
- A correction is reusable after the code fix is verified.
- You need a durable candidate under `memory/candidates/review-feedback/`.
- Starting a ticket session and need relevant accepted lessons (retrieval).

## When not to use

- Push-only events (no review evidence yet).
- One-off nits, unanswered questions, pure style preference without a reusable rule.
- Anything containing credentials or secret-like strings — **stop**, rotate if real, do not capture.

## Classification

| Kind | Capture? |
|---|---|
| `blocking_correction` | Yes, after fix verified |
| `reusable_correction` | Yes |
| `local_convention` | Yes, keep `scope: project` |
| `one_off` / `question` / `nit` | No |

Project-scoped comments (e.g. “do not commit spec/plan here”) stay project-local unless an explicit global policy is human-approved. Prefer `.gitignore`, secret scan, or CI hooks for sensitive-file findings over prose-only memory.

## Learning card (required)

Every candidate/accepted lesson must include:

```text
## Context
## Problem
## Root cause
## Solution
## Verification
## Lesson
## Prevention
```

Metadata: `type` (`bug_fix` | `review_feedback` | `pattern` | `decision` | `guardrail`), status, scope, project, ticket, PR/MR, branch/worktree, fingerprint, owner, dates, expiry, domain, tags.

## Required intake JSON

Use `templates/review-feedback-intake.json`. Core fields: ticket, project, pr_url, reviewer, date (ISO `YYYY-MM-DD` only), classification, scope, title, correction, rationale, fix_evidence, proposed_target, owner, expiry. Optional learning-card fields and tags/domain/branch/worktree fill richer cards; missing card fields are synthesized from core fields.

`proposed_target`: `test` | `project_rule` | `skill` | `accepted_lesson` | `global_rule`.

## Capture (deterministic CLI)

```bash
python tools/capture-review-feedback.py --json path/to/intake.json --harness-root .
```

Behavior:

1. Validates required provenance/evidence fields and ISO dates.
2. Rejects secret-like content (GitHub/GitLab tokens, private keys, password assignments).
3. Accepts only reusable classifications.
4. Writes Markdown under `memory/candidates/review-feedback/` (path-confined).
5. Dedupes via deterministic fingerprint (`project|scope|title|correction`).
6. Renders the full learning-card section set.

No network, no API, no execution of review text.

## Promote (gated)

```bash
# Project/accepted lesson
python tools/promote-review-lesson.py \
  --candidate memory/candidates/review-feedback/<file>.md \
  --approver "human-name" \
  --fix-verification "tests/CI evidence" \
  --destination accepted

# Global or Obsidian — requires explicit human approval flag
python tools/promote-review-lesson.py \
  --candidate memory/candidates/review-feedback/<file>.md \
  --approver "human-name" \
  --fix-verification "tests/CI evidence" \
  --destination obsidian \
  --human-approved \
  --obsidian-lessons-dir "C:/Users/trmin/ObsidianMind/Forge/Lessons"
```

Gates:

- Named approver required.
- Non-empty fix verification required.
- `--human-approved` required for destination `global`/`obsidian` **and** for candidates with `scope: global` or `proposed_target: global_rule` (even if destination is `accepted`).
- Candidate must resolve under `memory/candidates/` (symlink escape rejected).
- Obsidian writes are always constrained to the configured vault root (default `C:\Users\trmin\ObsidianMind`).
- All gates/paths validated before durable writes; failed Obsidian promotion leaves no accepted artifact.
- Refuses overwrite of an existing accepted lesson path.
- Obsidian note is **concise** and **excludes raw review / source_comments**.

Default Obsidian path is documentation only until a human runs promotion after merge; automation in this repo must not touch the live vault during ticket work (use tempfile vault roots in tests).

## Retrieve (future session intake)

At ticket/session start, load only relevant accepted lessons — not the whole vault:

```bash
python tools/retrieve-review-lessons.py \
  --project config_harmess \
  --query "PR review learning path traversal" \
  --tags review,security \
  --limit 10
```

Project-local rules/tests still take precedence over retrieved prose. Retrieval is context/policy evolution, not model-weight training. Expired lessons are skipped unless `--include-expired`.

## Flow

```text
push → PR/MR opened → review pasted into Hermes
→ sanitize + classify → fix code → tests/review evidence
→ capture candidate (deduped learning card)
→ named approver + fix verification (+ human-approved if global)
→ accepted lesson / test / rule / skill
→ optional Obsidian evergreen note (--human-approved)
→ future ticket intake: retrieve-review-lessons.py
```

## Stop conditions

- Secret-like content detected.
- Missing verification or approver.
- Global scope/target or global/Obsidian without `--human-approved`.
- Ambiguous destination or path outside allowed roots.
- Non-ISO `date` / path traversal attempt.
- Classification is nit/question/one-off.

## Related

- `workflows/pr-review-learning.md`
- `workflows/learning.md`
- `skills/memory-governance`
- `memory/ARCHITECTURE.md`
