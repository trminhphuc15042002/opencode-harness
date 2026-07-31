# HARNESS-6 — Activate Cross-Review Agent Profile

## Workspace
- Base: `E:\config_harmess` `main` @ `f9cdf22`.
- Branch: `ticket/harness-6-activate-cross-review-agent-profile`.
- Worktree: `E:\worktrees\config_harmess\HARNESS-6-activate-cross-review-agent-profile`.

## Goal
Create a real Hermes profile/agent named `cross-review` for independent read-only/draft-only review of another person's locally available PR/MR Git range across repositories/projects. Activate the canonical `cross-pr-review` skill for that profile and document exact usage.

## Acceptance criteria
1. `hermes profile show cross-review` succeeds and reports `gpt-5.6-sol` via `openai-codex` with an alias.
2. Runtime `SOUL.md` identifies the agent as reviewer-only and preserves the trust/freshness/maker-separation boundaries from `agents/cross-review.md`.
3. `cross-pr-review` is discoverable/enabled inside the `cross-review` profile.
4. The profile does not become a slash command; operator docs explain `cross-review` alias / `hermes -p cross-review` invocation.
5. The effective CLI surface is exactly the minimal static-review allowlist; every non-CLI platform recognized by the installed Hermes runtime effectively exposes only session-local `todo`, so X Search cannot auto-enable on an empty list. A deterministic verifier discovers the runtime platform registry and fails on extra effective capabilities. CodeGraph/MCP is not configured by default because indexing and MCP activation require a separate review/gate.
6. A local synthetic Git-range smoke test produces a valid `pass`, `findings`, `blocked`, or `stale` verdict without editing the reviewed repository or using additional agent-initiated remote APIs beyond required model inference.
7. Canonical harness docs are updated and validated; independent TestBench/Arbiter/Sentinel review completion evidence.

## Required input for each review
- Local repository/worktree.
- Approved ticket/acceptance brief.
- Base SHA, head SHA and independently supplied mutable target ref.
- Maker and reviewer identities/contexts, distinct.
- Mode: `read-only` or `draft-only`.

## Non-goals
- No GitHub/GitLab/Huly/Jira API integration, remote comment, approval, merge, push, fetch, agent-tool credential access, execution of reviewed code/tests/builds, or automatic Sentinel verdict.
- No new `/cross-review` slash command.
- Do not mutate other existing profiles.

The profile is configuration-isolated and policy-restricted, not an OS/process/filesystem sandbox. Hermes necessarily sends supplied review content to `openai-codex` using provider authentication. Private-source review therefore requires owner approval for that provider and its data-handling policy; “no network/API use” means no additional agent-initiated network tools, Git remotes or repository/tracker APIs.

## Human gate
Profile creation/activation is explicitly requested by the repository owner. Any later remote publication, PR approval, merge or broader runtime capability remains separately gated.
