# HARNESS-6 Cross-Review Agent Activation Plan

**Decision:** Create a real Hermes profile named `cross-review` with `--no-skills`, then set `model.provider=openai-codex` and `model.default=gpt-5.6-sol` through the supported profile-local `hermes config set` CLI. Do not clone: live Hermes rejects `--no-skills` together with `--clone-from`. Activate only the canonical `cross-pr-review` skill.

## Implementation

1. Preflight `main`, HARNESS-6 worktree, missing target profile, source agent/skill and live profile CLI.
2. Create profile with `hermes profile create cross-review --clone-from arbiter --no-skills --description ...`; retain its generated alias.
3. Replace runtime `SOUL.md` from the canonical reviewer role at `agents/cross-review.md`, adding only a concise runtime identity line.
4. Link `E:\config_harmess\skills\cross-pr-review` into the profile's `skills\cross-pr-review` path; use a directory junction/symlink and verify the resolved target.
5. Restrict the profile locally: keep terminal/file/skills/clarify/todo plus CodeGraph; disable web, browser, code execution, computer use, delegation, cron, memory mutation/search, media/generation and unrelated service toolsets. Record that terminal/file are technically capable tools; SOUL/workflow enforce non-execution/non-mutation.
6. Update the operator guide and role documentation with profile identity, invocation (`cross-review` or `hermes -p cross-review`), required intake and the fact that this is not a slash command.
7. Add a focused documentation/profile contract test.
8. Run a synthetic local Git-range smoke test in an OS temp directory. The agent may inspect only already-local Git objects/static files. Verify a valid verdict and unchanged repository state. Remove the fixture.
9. Run full tests, validator and diff checks. Obtain independent TestBench, Arbiter and Sentinel verdicts.

## Stop conditions

Stop and roll back the new profile only if model/provider is not `gpt-5.6-sol`/`openai-codex`, the source profile changes, profile-local tool restriction is unavailable, the skill cannot be discovered, the smoke test mutates the fixture, or review requires remote/API/credential/code execution.

## Rollback

Stop profile sessions, remove the profile with the supported Hermes profile CLI (which should remove its alias), verify `arbiter` and `default` remain unchanged, and remove only the temp fixture. Canonical Git artifacts remain in HARNESS-6 for audit unless the ticket is explicitly cancelled.
