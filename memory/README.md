# Harness Memory

`sessions/` contains ticket handoffs; transcript exports are audit-only and Git-ignored. `candidates/` holds evidence-backed lessons awaiting review (`candidates/review-feedback/` for PR/MR review intake, `candidates/session-retro/` for skill-fix proposals the human asked to keep). `accepted/` holds human-approved lessons. Never store credentials, raw chats, raw review dumps or guesses. See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the verified Hindsight, Forge and OpenChamber learning boundary.

- Capture: `tools/capture-review-feedback.py`
- Promote: `tools/promote-review-lesson.py`
- Retrieve (session intake): `tools/retrieve-review-lessons.py`

Accepted lessons use the learning-card schema (Context, Problem, Root cause, Solution, Verification, Lesson, Prevention).
