# Lesson Candidate — <name>

Learning-card body (required sections after capture):

## Context
What ticket/project/PR/worktree and behavior were being changed?

## Problem
What was wrong, including impact and the reviewer/test evidence?

## Root cause
Why did it happen? Do not confuse the symptom with the cause.

## Solution
What changed?

## Verification
Which deterministic checks/reviewer evidence proved the fix?

## Lesson
What reusable insight follows, with scope and counterexample?

## Prevention
Which regression test, project rule, skill, `.gitignore`, secret scan or CI gate prevents recurrence?

Metadata (frontmatter): type (`bug_fix` | `review_feedback` | `pattern` | `decision` | `guardrail`), status, scope, project, ticket, PR/MR, branch/worktree, fingerprint, owner, created/accepted dates, expiry, domain, tags, evidence links.

For PR/MR review feedback, prefer structured intake
`templates/review-feedback-intake.json` and
`tools/capture-review-feedback.py` (writes under
`memory/candidates/review-feedback/`). Promote only via
`tools/promote-review-lesson.py` with named approver and fix
verification; global/Obsidian require `--human-approved`.

At ticket session start, retrieve relevant accepted lessons:

```bash
python tools/retrieve-review-lessons.py --project <name> --query "<task>"
```
