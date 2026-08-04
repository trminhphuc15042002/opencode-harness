# OpenCode Migration Boundary

Run `E:\migrate-opencode-to-e.ps1 -Mode Audit` while OpenCode is running only to inspect the planned move. Run `-Mode Migrate` only after every OpenCode TUI/server process is closed. The script preserves untracked harness files and runs `git worktree repair` after renaming the repository.

## Moved into the new OpenCode setup

- `E:\config_harmess` becomes `E:\config_opencode`, preserving Git history, rules, workflows, templates, agents, skills, tools, and evidence-gated Forge memory.
- `C:\Users\trmin\.config\opencode` becomes `E:\config_opencode\opencode`.
- OpenCode share/state/cache and Claude-Mem become `E:\opencode-data` subdirectories.
- C paths become junctions so OpenCode, plugins, and Claude-Mem retain their normal paths.
- Hermes root config, SOUL, user memory Markdown, all raw skills, plugins, and profile config/SOUL/memory Markdown are archived under `E:\opencode-data\imports\hermes-config` for reference. Raw Hermes skills are not enabled automatically: many depend on Hermes-only tools/platforms and require a compatibility review before being added to active OpenCode skill paths.

## Intentionally not imported from Hermes

- OAuth/auth stores, `.env` files, session databases, caches, logs, virtual environments, node modules, browser profiles, binaries, and generated application artifacts.

Those files can contain secrets or are Hermes-specific runtime state. Hermes itself is untouched by this migration. Delete it only after an explicit separate approval.

## Two-stage cleanup

`-Mode Migrate` keeps timestamped C-drive rollback backups. After a cold restart and Forge/Claude-Mem/CodeGraph smoke test, run `E:\migrate-opencode-to-e.ps1 -Mode Finalize` and type `FINALIZE` to reclaim the C-drive OpenCode backup space. Finalize never deletes Hermes.
