---
description: Capture review feedback as a learning card only after review feedback exists (not on push)
---

Run `E:\config_harmess\workflows\pr-review-learning.md` and the `pr-review-learning` skill for: $ARGUMENTS

Reusable corrections are captured only after review feedback exists. Use `tools/capture-review-feedback.py` and gated `tools/promote-review-lesson.py` from `E:\config_harmess`. Global promotion requires explicit `--human-approved`.
