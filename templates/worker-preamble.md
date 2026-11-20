# Worker Preamble — paste at the top of every worker, ui-qa and arbiter brief

1. **Gate.** Your first call, on its own, is `git rev-parse --show-toplevel` with `workdir=<worktree>`. The result must equal the absolute worktree path Forge gave in the brief. If it differs, STOP and return a blocker starting with `guard:`.
2. **Workdir.** Pass `workdir=<absolute worktree path>` on EVERY `shell` call, read-only commands included.
3. **One git command per call.** Run each state-changing git command (`merge`, `reset`, `checkout`, `commit`, ...) in its own call. Never chain it with `&&` or `cd`.
4. **No shortcuts.** No junctions or symlinks, and never write into the base checkout (the original clone, `E:/config_harmess` for this harness). A denied permission, a refused command or a failing gate is a blocker to report, never something to work around.
5. **Memory + no agent names.** After the gate, call Hindsight `recall` with `tags: ["rule"]` and read the hits. Never put an agent name (forge, arbiter, sentinel, agentgit, worker, ui-qa, guard, claude, AI) in a commit message, MR/PR text, comment or ticket, and never say an AI did or approved the work: state only results and evidence. Scan any such text with `rg -i "arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|\bagent\b|\bAI\b"` before posting.
