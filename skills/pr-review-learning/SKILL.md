---
name: pr-review-learning
description: Use when pasting PR/MR review feedback to capture reusable lessons.
version: 1.0.0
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

## Required intake JSON

```json
{
  "ticket": "APP-123",
  "project": "my-repo",
  "pr_url": "https://example.com/repo/pull/1",
  "reviewer": "name-or-handle",
  "date": "YYYY-MM-DD",
  "classification": "reusable_correction",
  "scope": "project",
  "title": "Short lesson title",
  "correction": "Reusable rule in plain language",
  "rationale": "Why the review mattered",
  "fix_evidence": "command or review proof that fix landed",
  "source_comments": ["optional paraphrased review points"],
  "proposed_target": "test",
  "owner": "team-or-person",
  "expiry": "YYYY-MM-DD"
}
```

`proposed_target`: `test` | `project_rule` | `skill` | `accepted_lesson` | `global_rule`.

Template: `templates/review-feedback-intake.json`.

## Capture (deterministic CLI)

```bash
python tools/capture-review-feedback.py --json path/to/intake.json --harness-root .
```

Behavior:

1. Validates required provenance/evidence fields.
2. Rejects secret-like content (tokens, private keys, password assignments).
3. Accepts only reusable classifications.
4. Writes Markdown under `memory/candidates/review-feedback/`.
5. Dedupes via deterministic fingerprint (`project|scope|title|correction`).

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
- `--human-approved` required for `global` or `obsidian`.
- Obsidian note is **concise** and **excludes raw review / source_comments**.
- Do not write outside configured harness/vault roots.

Default Obsidian path is documentation only until a human runs promotion after merge; automation in this repo must not touch the live vault during ticket work.

## Flow

```text
push → PR/MR opened → review pasted into Hermes
→ sanitize + classify → fix code → tests/review evidence
→ capture candidate (deduped)
→ named approver + fix verification
→ accepted lesson / test / rule / skill
→ optional Obsidian evergreen note (--human-approved)
```

## Stop conditions

- Secret-like content detected.
- Missing verification or approver.
- Global/Obsidian without `--human-approved`.
- Ambiguous destination or path outside allowed roots.
- Classification is nit/question/one-off.

## Related

- `workflows/pr-review-learning.md`
- `workflows/learning.md`
- `skills/memory-governance`
- `memory/ARCHITECTURE.md`
