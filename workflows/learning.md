# Evidence-Gated Learning

Create a lesson candidate only for a verified, reusable correction. Include ticket, scope, evidence, proposed promotion target, owner and expiry. Project-local promotion needs reviewer/owner approval; global promotion needs explicit human approval. Prefer a test/rule/skill over uncontrolled free-form memory.

## PR / MR review feedback

Push does not create a lesson. After review feedback is received and fixes are verified:

1. Classify and sanitize (skill `pr-review-learning`).
2. Capture with `tools/capture-review-feedback.py` → `memory/candidates/review-feedback/`.
3. Promote with `tools/promote-review-lesson.py` (named approver + fix verification).
4. Obsidian/global destinations require `--human-approved` and must never store raw review text.

See `workflows/pr-review-learning.md`.
