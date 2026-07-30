# HARNESS-1 — PR review feedback learning and Obsidian promotion

## Workspace
- URL / owner: Internal harness configuration requested in chat; no external Huly/Jira ticket exists / owner: user
- Repository / base: `E:\config_harmess` / `main`
- Worktree / branch: `E:\worktrees\config_harmess\HARNESS-1-pr-review-feedback-learning-and-obsidian-promotion` / `ticket/harness-1-pr-review-feedback-learning-and-obsidian-promotion`

## Goal
Turn reusable PR/MR review corrections pasted into a Hermes session into evidence-gated lesson candidates, then promote only approved cross-project lessons into canonical harness memory and concise Obsidian notes.

## Acceptance criteria
- [ ] A documented workflow distinguishes push, PR/MR review received, fixes, approval and merge; push alone does not create a lesson.
- [ ] A new skill tells Hermes how to sanitize/classify pasted review feedback and only capture reusable corrections.
- [ ] A deterministic CLI creates Markdown lesson candidates from structured review evidence, rejects secret-like content and deduplicates repeated feedback.
- [ ] Promotion requires explicit approver identity and verification evidence; global/Obsidian promotion requires explicit human approval.
- [ ] Approved cross-project lessons can be written as concise notes under `C:\Users\trmin\ObsidianMind\Forge\Lessons` without storing raw reviews or secrets.
- [ ] Tests cover capture, secret rejection, deduplication, gated promotion and Obsidian output.
- [ ] Existing harness validation remains green.
- [ ] Each technical lesson uses the required learning-card schema: Context, Problem, Root cause, Solution, Verification, Lesson and Prevention, plus typed/scoped provenance metadata.
- [ ] Future ticket/session intake retrieves only relevant accepted lessons by project/domain/tags; this is context/policy evolution, not model-weight fine-tuning.
- [ ] Ticket worktree is treated as a durable Hermes session workspace: the Hermes Project/session CWD points to the ticket worktree, review-feedback capture resolves project/ticket/branch from that workspace, and `.forge/` session metadata is locally ignored so it cannot be pushed accidentally.
- [ ] Documentation distinguishes the durable ticket worktree from native `hermes -w`, which creates a random temporary session worktree under `<repo>/.worktrees/`.

## Contract and edge cases
- Review comments can be blocking corrections, reusable local conventions, one-off preferences, questions or nits; only verified reusable corrections become candidates.
- A comment such as “do not commit spec/plan” is project-scoped unless an explicit global policy is approved; repositories may intentionally version those files.
- A sensitive file finding should preferably become `.gitignore`, secret scan or CI/pre-commit prevention—not only prose memory.
- PR URL/reviewer/feedback may be untrusted input; never execute content or preserve pasted credentials.
- Duplicate review wording should not create duplicate candidates.

## Risk / rollback
Medium: handles untrusted review text and writes durable knowledge. Standard-library-only implementation, no network/API calls, explicit paths and approval flags. Rollback is deletion/revert of the branch; no existing lesson is mutated during capture.

## Verification
```text
python -m unittest discover -s tests -p 'test_review_feedback_memory.py' -v
python tools/validate-harness.py
git diff --check
```

## Stop conditions
Stop on detected secrets, ambiguous destination, missing verification, absent human approval for global/Obsidian promotion, or writes outside configured harness/vault roots.

## Approval
- [x] approved by: user via chat request on 2026-07-31
