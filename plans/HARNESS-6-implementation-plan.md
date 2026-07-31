# HARNESS-6 Cross-Review Agent Activation Plan

**Decision:** Create a real Hermes profile named `cross-review` with `--no-skills`, then set `model.provider=openai-codex` and `model.default=gpt-5.6-sol` through the supported profile-local `hermes config set` CLI. Do not clone: live Hermes rejects `--no-skills` together with `--clone-from`. Activate only the canonical `cross-pr-review` skill.

## Implementation

1. Preflight `main`, HARNESS-6 worktree, missing target profile, source agent/skill and live profile CLI.
2. Create profile with `hermes profile create cross-review --no-skills --description ...`, then set `model.provider=openai-codex` and `model.default=gpt-5.6-sol` through profile-local `hermes config set`; retain its generated alias.
3. Replace runtime `SOUL.md` from the canonical reviewer role at `agents/cross-review.md`, adding only a concise runtime identity line.
4. Install a copied snapshot of `skills\cross-pr-review` into the profile and record its pinned SHA-256. Do not use a mutable junction into the canonical checkout.
5. Set the CLI to an explicit `terminal`, `file`, `skills`, `clarify`, `todo` allowlist with no configured MCP. Set every known non-CLI platform to `todo` only; a truly empty list auto-enables X Search when shared xAI credentials exist. CodeGraph/MCP remains disabled pending a separate security-reviewed gate. Record that terminal/file are technically capable tools; SOUL/workflow enforce non-execution/non-mutation and the profile is not a sandbox.
6. Update the operator guide and role documentation with profile identity, invocation (`cross-review` or `hermes -p cross-review`), required intake and the fact that this is not a slash command.
7. Add a focused documentation/profile contract test.
8. Run a synthetic local Git-range smoke test in an OS temp directory. The agent may inspect only already-local Git objects/static files. Verify a valid verdict and unchanged repository state. Remove the fixture.
9. Run full tests, validator and diff checks. Obtain independent TestBench, Arbiter and Sentinel verdicts.

## Stop conditions

Stop and roll back the new profile only if model/provider is not `gpt-5.6-sol`/`openai-codex`, profile-local tool restriction is unavailable, the pinned skill cannot be discovered or matched, the smoke test mutates the fixture, or review requires agent-initiated remote/API/credential/code execution beyond approved model inference.

## Rollback

Stop profile sessions, remove the profile with the supported Hermes profile CLI (which should remove its alias), verify `arbiter` and `default` remain unchanged, and remove only the temp fixture. Canonical Git artifacts remain in HARNESS-6 for audit unless the ticket is explicitly cancelled.
