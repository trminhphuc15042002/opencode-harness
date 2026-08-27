# Ticket ΓåÆ Isolated Durable Worktree (Hermes session CWD)

1. Capture ticket ID, title, URL, owner and acceptance criteria in the task brief.
2. Confirm a clean repository and a safe base branch.
3. Run `python E:\config_harmess\tools\new-ticket-worktree.py --repo <repo> --ticket <ID> --title <title>`
   (optional: `--hermes-project <slug>` to register the worktree on a Hermes Project;
   optional: `--activate-project` only when you intentionally want `hermes project use`).
4. Open one or more Hermes sessions with **CWD = printed `SESSION_CWD`** (the ticket worktree).
   Multiple sessions may share the same ticket worktree/branch.
5. **Session intake ΓÇö retrieve relevant lessons** (context only, not fine-tuning):
   ```bash
   python tools/retrieve-review-lessons.py --project <repo-or-project> --query "<ticket title/goal>" --limit 10
   ```
   Prefer project rules/tests over prose. Skip expired unless intentionally reviewing history.
6. Work only in that path; add the task brief/spec before code.

```text
branch:   ticket/<TICKET-ID>-<slug>
path:     E:\worktrees\<repository>\<TICKET-ID>-<slug>
SESSION_CWD / WORKTREE: same path (durable for the ticket lifecycle)
Hermes Project (optional): hermes project add-folder <project> <worktree> --label <ticket>
```

## Durable ticket worktree vs native `hermes -w`

| | Ticket worktree (this tool) | Native `hermes -w` |
|---|---|---|
| Scope | One ticket/PR lifecycle | Disposable parallel exploration |
| Path | Named under `E:\worktrees\<repo>\...` | `<repo>/.worktrees/hermes-<random>` |
| Branch | `ticket/<id>-<slug>` | `hermes/hermes-<random>` |
| Cleanup | Kept until ticket closes / human removes | Often cleaned on exit when no unpushed commits |
| Hermes sessions | Many sessions may share one CWD | One ephemeral session worktree |

**Do not** use `hermes -w` as the canonical ticket/PR workspace.

## `.forge/` safety

- Tool writes `.forge/task.md` only **after** adding a **local** `info/exclude` entry for `.forge/`.
- Harness repo also lists `.forge/` in `.gitignore`.
- Task/session metadata must not become PR content by default.

Stop when identity/base is ambiguous, base checkout is dirty, or branch/worktree already exists.
Dry-run (`--dry-run`) prints `SESSION_CWD` / `BRANCH` / `PROJECT` metadata and mutates nothing.

