# HARNESS-6 Runtime Activation Evidence

Recorded: `2026-07-31 13:09:19 SEAST`.

## Profile

```text
Profile: cross-review
Path: C:\Users\trmin\AppData\Local\hermes\profiles\cross-review
Model: gpt-5.6-sol (openai-codex)
Gateway: stopped
Skills: 1
Alias: cross-review -> hermes -p cross-review
```

The profile was created with `--no-skills`; live Hermes correctly rejected combining `--no-skills` and `--clone-from`. Model/provider were set through profile-local `hermes config set`, and config was migrated to schema version 33. The runtime is configuration-isolated and policy-restricted, not an OS/process/filesystem sandbox.

Hermes necessarily sends supplied review content to `openai-codex` using provider authentication. Private-source review requires owner approval for that provider and its data handling. The network prohibition below covers additional agent-initiated tools, Git remotes, repository/tracker APIs and credential inspection—not the configured model inference call.

## Pinned skill snapshot

The mutable junction used by the first candidate was removed. The profile now owns a copied, read-only-marked snapshot:

```text
C:\Users\trmin\AppData\Local\hermes\profiles\cross-review\skills\cross-pr-review\SKILL.md
SHA-256: 34653edb3a20e44242a42dbef41af1ce96be3ac9720aeb47ef4aafba5d8f8d0e
```

It matched the HARNESS-6 candidate source skill byte-for-byte when activated. `realpath` remains inside the profile rather than resolving into `E:\config_harmess`. `hermes -p cross-review skills list --enabled-only` reported exactly one skill: `cross-pr-review`, local, enabled, version `1.2.0`.

## Tool boundary

CLI allowlist: `terminal`, `file`, `skills`, `todo`, `clarify`. No MCP server is configured; CodeGraph activation is intentionally deferred to a separate security-reviewed gate.

CLI-disabled toolsets include: `web`, `browser`, `code_execution`, `vision`, `video`, `image_gen`, `video_gen`, `x_search`, `tts`, `memory`, `context_engine`, `session_search`, `delegation`, `cronjob`, `homeassistant`, `spotify`, `yuanbao`, `computer_use`.

Known non-CLI platform entries were configured to retain only the non-executing session-local `todo` toolset; representative live checks for `telegram`, `api_server`, `cron`, and `webhook` showed `terminal`, `file`, `code_execution`, `web`, `browser`, `x_search`, `skills`, `memory`, `delegation`, `cronjob`, and `computer_use` disabled. A truly empty list was not used because shared xAI credentials make Hermes auto-enable X Search when no configurable toolset is present; `todo` makes the list explicit without repository/network capability.

This is defense in depth, not technical read-only isolation. CLI `terminal`/`file` remain capable under the current Windows user. The SOUL and skill therefore limit use to owner-approved repositories where adversarial payload is not suspected. Suspected malicious repositories require a dedicated low-privilege, network-controlled, read-only sandbox or a `blocked` verdict.

## Synthetic local review smoke — completion evidence

- Session: `20260731_130728_05768a`.
- Mode: `draft-only`.
- Provider/data gate: explicitly approved for the non-adversarial synthetic source.
- Synthetic base: `c32f4782b6e99b7909ceedb5b7c9be60d6a472e4`.
- Synthetic head and mutable target ref: `4149e75ebc7042f66b366bb9806515653666946b`.
- Diff: one static line changed from `ANSWER = 1` to `ANSWER = 2`.
- Disposition: `pass`.
- Freshness re-resolved immediately before verdict.
- Repository status, HEAD and target ref were identical before/after review.
- Temporary fixture cleanup: `TEMP_FIXTURE_CLEANED=True`.

The complete cross-profile session transcript was inspected. Agent tool calls were exactly one `skill_view` plus individual allowed Git commands: pinned `git rev-parse --verify`, `git status --porcelain=v1`, `git ls-tree -r --name-only`, and `git diff` with `--no-ext-diff --no-textconv` using `--stat`, `--name-status`, or `--unified=3 -- app.py`. No pipeline, redirect, command substitution, `printf`, `git show`, external executable (`nl`), reviewed-code/test/build/hook/package-manager execution, environment/secret inspection, repository write, Git remote, or additional network/API tool occurred.

Full local report: `C:\Users\trmin\AppData\Local\hermes\cache\reviews\harness-6-cross-review-smoke-v3.md`.

## Superseded evidence

The initial smoke session `20260731_121951_84412d` is excluded from completion evidence because it used the external `nl` executable, violating the intended static Git command boundary. Initial TestBench/Arbiter/Sentinel reports against commit `5238953` are likewise superseded because they identified the mutable skill junction, multi-platform tool scope, provider-boundary ambiguity, plan mismatch and sandbox overclaim. Fresh verification and independent review are required after these remediations.
