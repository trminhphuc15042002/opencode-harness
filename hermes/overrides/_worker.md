## Hermes override for workers (worktree isolation is ON)

- You start inside your own git worktree `<repo>/.worktrees/subagent-<id>` on branch `hermes-subagent/subagent-<id>`, branched from the coordinator's `HEAD`. Work **only** there.
- **Commit your change before you return** (`git add <the paths you changed> && git commit -m "<ticket>: <what>"`; `git add -A`, `git add .` and `git commit -a` are blocked by the guard). Uncommitted work is reported as `dirty` and Forge treats it as unfinished; a worktree with no commits is pruned and your work is lost.
- Run the verification commands from the brief **inside your worktree** and paste the raw output (command, exit code, failures) into your report, plus `git log --oneline -n <k>` of your commits.
- Pass `workdir=<absolute worktree path>` on every `terminal` call; the guard's base-checkout fence blocks state-changing git in the base checkout. Follow `E:/config_harmess/templates/worker-preamble.md`.
- Never merge, rebase onto, or push other branches. Forge merges after the arbiter approves.
- `execute_code` and `browser_exec` are blocked for you by the plugin hook (`deny_tools`). Write files with `write_file`/`patch`, or run commands with `terminal`.
