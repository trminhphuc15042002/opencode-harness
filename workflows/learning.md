# Evidence-Gated Learning

Create a lesson candidate only for a verified, reusable correction. Include ticket, scope, evidence, proposed promotion target, owner and expiry. Project-local promotion needs reviewer/owner approval; global promotion needs explicit human approval. Prefer a test/rule/skill over uncontrolled free-form memory.

Every technical lesson is a **learning card** with Context, Problem, Root cause, Solution, Verification, Lesson and Prevention.

## PR / MR review feedback

Push does not create a lesson. After review feedback is received and fixes are verified:

1. Classify and sanitize (skill `pr-review-learning`).
2. Capture with `tools/capture-review-feedback.py` ΓåÆ `memory/candidates/review-feedback/`.
3. Promote with `tools/promote-review-lesson.py` (named approver + fix verification).
4. Obsidian/global destinations ΓÇö and global-scoped candidates ΓÇö require `--human-approved` and must never store raw review text.

## Future session retrieval

At ticket intake, load only relevant accepted lessons:

```bash
python tools/retrieve-review-lessons.py --project <name> --query "<task>" --tags <t1,t2>
```

Project rules/tests outrank prose. Expired lessons are skipped by default. This evolves session context/policy; it is not model-weight fine-tuning.

See `workflows/pr-review-learning.md`.

