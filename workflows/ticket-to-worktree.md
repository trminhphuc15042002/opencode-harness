# Ticket → Isolated Durable Worktree (session CWD)

1. Capture ticket ID, title, URL, owner and acceptance criteria in the task brief.
2. Confirm a clean repository and a safe base branch.
3. Run `python E:\config_harmess\tools\new-ticket-worktree.py --repo <repo> --ticket <ID> --title <title>`
   (Hermes only, optional: `--hermes-project <slug>` to register the worktree on a Hermes Project;
   `--activate-project` only when you intentionally want `hermes project use`).
4. Open the Forge session in OpenChamber/OpenCode with **directory = printed `SESSION_CWD`** (the ticket worktree).
   Multiple sessions may share the same ticket worktree/branch.
5. **Session intake — retrieve relevant lessons** (context only, not fine-tuning): Forge runs one project-scoped
   agentmemory `memory_smart_search`. The file-based review lesson store is still available:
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

## Durable ticket worktree vs disposable worktrees

OpenChamber's `session.moveToWorktree` and Hermes' native `hermes -w` create disposable worktrees from the default branch. Use them for side exploration, not as the canonical ticket/PR workspace.

| | Ticket worktree (this tool) | Disposable (`moveToWorktree`, `hermes -w`) |
|---|---|---|
| Scope | One ticket/PR lifecycle | Parallel exploration |
| Path | Named under `E:\worktrees\<repo>\...` | Tool-chosen path |
| Branch | `ticket/<id>-<slug>` | Tool-chosen branch |
| Cleanup | Kept until ticket closes / human removes | Often cleaned when done |
| Sessions | Many sessions may share one CWD | One session per worktree |

## `.forge/` safety

- Tool writes `.forge/task.md` only **after** adding a **local** `info/exclude` entry for `.forge/`.
- Harness repo also lists `.forge/` in `.gitignore`.
- Task/session metadata must not become PR content by default.

Stop when identity/base is ambiguous, base checkout is dirty, or branch/worktree already exists.
Dry-run (`--dry-run`) prints `SESSION_CWD` / `BRANCH` / `PROJECT` metadata and mutates nothing.
