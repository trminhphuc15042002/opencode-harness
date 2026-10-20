---
description: Independent cross-review of a pinned local Git range (PR/MR) per harness policy
---

Run the `cross-pr-review` skill procedure (canonical: `E:\config_harmess\workflows\cross-pr-review.md` and `E:\config_harmess\skills\cross-pr-review\SKILL.md`) for: $ARGUMENTS

Return exactly one disposition: `pass | findings | blocked | stale`. Reviewer-only — never implement the diff under review. Use the `cross-review` agent when an isolated reviewer is required.
