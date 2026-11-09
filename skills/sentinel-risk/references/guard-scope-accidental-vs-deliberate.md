# Scope a guard to accidental mistakes, not deliberate bypass

When the incident is an accident (for example a worker ran its first git command in the base checkout because the brief had no workdir), build the fence for that accident only.

- Denylisting git's command-execution surface (`-c` keys, exec env vars, `ext::`, `--upload-pack`, shell reading stdin, `env -S`) has no stopping point: three review rounds each found a new hole, and each fix added new over-blocking of normal worker commands.
- Checks that only protect the base checkout (exec config, env prefixes) must not run in linked worktrees; there they only block normal work and make the agent stop on a blocker.
- Env var names are case-insensitive on Windows: match GIT_DIR-style names with a case-insensitive regex everywhere, or `git_dir=../../.git git commit` bypasses the fence.
- Normalise the workdir string before resolving it: the Windows terminal accepts Git Bash paths (`/c/...`, `/e/...`, `/cygdrive/c/...`) and a generic resolver turns them into `E:\c\...`, a non-repo, so the fence saw no base checkout and allowed everything. Run workdir through the same native-path conversion as the `-C` values, and test the Git Bash form of both the base and a linked worktree (the agent's own shell prints and is told to use that form, so it is an accident route, not a deliberate one).
- Keep: workdir/-C/cd target resolution (realpath), read-only allowlist at the base, a short block-everywhere list for shared refs, distinct messages (rerun with workdir vs blocker).
- Deliberate bypass belongs in the signed accepted-limits list; the real last line of defence is a before/after snapshot of the base checkout per batch.
- Ask the user to choose the simplified design once the second review round still finds new holes; keep the full version on an archive branch for comparison.
