# Ticket → Isolated Worktree

1. Capture ticket ID, title, URL, owner and acceptance criteria in the task brief.
2. Confirm a clean repository and a safe base branch.
3. Run `python E:\config_harmess\tools\new-ticket-worktree.py --repo <repo> --ticket <ID> --title <title>`.
4. Work only in the printed path; add the task brief/spec before code.

```text
branch: ticket/<TICKET-ID>-<slug>
path:   E:\worktrees\<repository>\<TICKET-ID>-<slug>
```

Stop when identity/base is ambiguous, base checkout is dirty, or branch/worktree already exists.
