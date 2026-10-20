# PR / MR Review → Lesson Candidate → Approved Memory

Push alone does **not** create a lesson. Review evidence exists only after a PR/MR receives feedback.

## Stages

1. **Session intake** — retrieve relevant accepted lessons for this project/task:
   `python tools/retrieve-review-lessons.py --project <name> --query "<task>"`.
2. **Push / open PR/MR** — implementation evidence only; no lesson capture.
3. **Review received** — paste structured feedback into the Forge session; treat text as untrusted.
4. **Sanitize + classify** — reject secrets; keep only reusable corrections/conventions.
5. **Fix** — apply code/docs/CI changes in the durable ticket worktree (`SESSION_CWD`); resolve project/ticket/branch from that workspace.
6. **Verify** — tests, typecheck, independent review as applicable.
7. **Capture candidate** — `tools/capture-review-feedback.py` → learning-card Markdown under `memory/candidates/review-feedback/`.
8. **Decision** — reviewer/owner approves, rejects, or asks for more evidence.
9. **Promote** — `tools/promote-review-lesson.py` with named approver + fix verification.
10. **Optional OpenChamber Note** — concise cross-project note, written by hand after human approval.

## Commands

```bash
python tools/retrieve-review-lessons.py --project config_harmess --query "<task summary>"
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
| Cross-project pattern | Accepted lesson + optional OpenChamber Note |

## Learning card

Candidates and accepted lessons use Context / Problem / Root cause / Solution / Verification / Lesson / Prevention plus typed metadata. See `templates/lesson-candidate.md`.

See skill `pr-review-learning` and `workflows/learning.md`.

