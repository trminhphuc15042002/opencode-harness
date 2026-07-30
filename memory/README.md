# Harness Memory

`sessions/` contains ticket handoffs; transcript exports are audit-only and Git-ignored. `candidates/` holds evidence-backed lessons awaiting review (`candidates/review-feedback/` for PR/MR review intake). `accepted/` holds human-approved lessons. Never store credentials, raw chats, raw review dumps or guesses. See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the verified Hermes × Forge × Obsidian learning boundary.

Capture CLI: `tools/capture-review-feedback.py`. Promote CLI: `tools/promote-review-lesson.py`.
