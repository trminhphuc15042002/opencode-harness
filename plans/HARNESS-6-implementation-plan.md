# HARNESS-6 Cross-Review Agent Activation Plan

**Decision:** Create a real Hermes profile named `cross-review` with `--no-skills`, then set `model.provider=openai-codex` and `model.default=gpt-5.6-sol` through the supported profile-local `hermes config set` CLI. Do not clone: live Hermes rejects `--no-skills` together with `--clone-from`. Activate only the canonical `cross-pr-review` skill.

## Implementation

1. Preflight `main`, HARNESS-6 worktree, missing target profile, source agent/skill and live profile CLI.
2. Create profile with `hermes profile create cross-review --no-skills --description ...`, then set `model.provider=openai-codex` and `model.default=gpt-5.6-sol` through profile-local `hermes config set`; retain its generated alias.
3. Replace runtime `SOUL.md` from the canonical reviewer role at `agents/cross-review.md`, adding only a concise runtime identity line.
4. Install a copied snapshot of `skills\cross-pr-review` into the profile and record its pinned SHA-256. Do not use a mutable junction into the canonical checkout.
5. Set the effective CLI surface to `terminal`, `file`, `skills`, `clarify`, `todo` with no configured MCP. Configure every platform discovered from the installed Hermes runtime so its effective non-CLI surface is `todo` only; a truly empty list auto-enables X Search when shared xAI credentials exist. Add `tools/verify_cross_review_profile.py` to discover all runtime platforms and fail on extra effective capabilities. Raw config may retain dormant worker-gated/platform-native names that Hermes filters from this profile; document rather than misrepresent that distinction. CodeGraph/MCP remains disabled pending a separate security-reviewed gate.
6. Update the operator guide and role documentation with profile identity, invocation (`cross-review` or `hermes -p cross-review`), required intake and the fact that this is not a slash command.
7. Add a focused documentation/profile contract test.
8. Run the deterministic runtime verifier and a fresh synthetic local Git-range smoke in an OS temp directory. The agent may inspect only already-local Git objects/static files. Verify a valid verdict and unchanged repository state. Remove the fixture.
9. Run full tests, validator and diff checks. Obtain independent TestBench, Arbiter and Sentinel verdicts.

## Stop conditions

Stop and roll back the new profile only if model/provider is not `gpt-5.6-sol`/`openai-codex`, profile-local tool restriction is unavailable, the pinned skill cannot be discovered or matched, the smoke test mutates the fixture, or review requires agent-initiated remote/API/credential/code execution beyond approved model inference.

## Rollback

Stop profile sessions, remove the profile with the supported Hermes profile CLI (which should remove its alias), verify `arbiter` and `default` remain unchanged, and remove only the temp fixture. Canonical Git artifacts remain in HARNESS-6 for audit unless the ticket is explicitly cancelled.
