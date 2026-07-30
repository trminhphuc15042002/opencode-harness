# PR / MR Review → Lesson Candidate → Approved Memory

Push alone does **not** create a lesson. Review evidence exists only after a PR/MR receives feedback.

## Stages

1. **Push / open PR/MR** — implementation evidence only; no lesson capture.
2. **Review received** — paste structured feedback into Hermes; treat text as untrusted.
3. **Sanitize + classify** — reject secrets; keep only reusable corrections/conventions.
4. **Fix** — apply code/docs/CI changes in the durable ticket worktree (`SESSION_CWD`); resolve project/ticket/branch from that workspace.
5. **Verify** — tests, typecheck, independent review as applicable.
6. **Capture candidate** — `tools/capture-review-feedback.py` → `memory/candidates/review-feedback/`.
7. **Decision** — reviewer/owner approves, rejects, or asks for more evidence.
8. **Promote** — `tools/promote-review-lesson.py` with named approver + fix verification.
9. **Optional Obsidian** — concise cross-project note only with `--human-approved`.

## Commands

```bash
python tools/capture-review-feedback.py --json templates/review-feedback-intake.json
python tools/promote-review-lesson.py \
  --candidate memory/candidates/review-feedback/<file>.md \
  --approver "<name>" \
  --fix-verification "<evidence>" \
  --destination accepted
```

## Prefer durable controls

| Finding | Prefer |
|---|---|
| Missing tests | Regression test |
| Secret file committed | `.gitignore` + secret scan + rotate |
| Repeated project convention | Project rule / `AGENTS.md` |
| Cross-project pattern | Accepted lesson + optional Obsidian note |

See skill `pr-review-learning` and `workflows/learning.md`.
