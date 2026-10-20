---
description: Start a named Huly/Jira ticket: capture identity, verify base repo safety, create worktree + branch
---

Run the `ticket-worktree` skill and follow `E:\config_harmess\workflows\ticket-to-worktree.md`: capture ticket identity and acceptance criteria, verify base repository safety, then run `tools/new-ticket-worktree.py` from `E:\config_harmess`. Work only in the returned worktree. Reject duplicate branch/worktree or dirty base unless explicitly allowed. $ARGUMENTS
