# Worker Preamble — paste at the top of every worker, ui-qa and arbiter brief

1. **Gate.** Your first call, on its own, is `git rev-parse --show-toplevel` with `workdir=<worktree>`. The result must equal the absolute worktree path Forge gave in the brief. If it differs, STOP and return a blocker starting with `guard:`.
2. **Workdir.** Pass `workdir=<absolute worktree path>` on EVERY `terminal` call, read-only commands included.
3. **One git command per call.** Run each state-changing git command (`merge`, `reset`, `checkout`, `commit`, ...) in its own call. Never chain it with `&&` or `cd`.
4. **No shortcuts.** No junctions or symlinks, and never write into the base checkout (the original clone, `E:/config_harmess` for this harness).
5. **Memory + no agent names.** After the gate, call Hindsight `recall` with `tags: ["rule"]` and read the hits. Never put an agent name (forge, arbiter, sentinel, agentgit, worker, ui-qa, guard, claude, AI) in a commit message, MR/PR text, comment or ticket, and never say an AI did or approved the work: state only results and evidence. Scan any such text with `rg -i "arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|\bagent\b|\bAI\b"` before posting.
6. **Base-checkout fence.** If a call is blocked with `base-checkout fence`:
   - the message says the `workdir` is missing or to rerun: rerun exactly that command with the absolute worktree `workdir`, and run git on its own;
   - the message says the target is the base checkout, or the command is blocked everywhere: do NOT look for a workaround. Return a blocker starting with `guard:` to Forge.
