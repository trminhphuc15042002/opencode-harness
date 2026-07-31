# HARNESS-6 Runtime Activation Evidence

Recorded: `2026-07-31 12:22:06 SEAST`.

## Profile

```text
Profile: cross-review
Path: C:\Users\trmin\AppData\Local\hermes\profiles\cross-review
Model: gpt-5.6-sol (openai-codex)
Gateway: stopped
Skills: 1
Alias: cross-review -> hermes -p cross-review
```

The profile was created empty with `--no-skills`; live Hermes rejected combining `--no-skills` and `--clone-from`. Model/provider were then set through profile-local `hermes config set`, and the config was migrated to schema version 33.

## Canonical skill

The profile-local directory junction resolves as follows:

```text
C:\Users\trmin\AppData\Local\hermes\profiles\cross-review\skills\cross-pr-review
-> E:\config_harmess\skills\cross-pr-review
```

`hermes -p cross-review skills list --enabled-only` reported exactly one skill: `cross-pr-review`, local and enabled.

## Tool boundary

Enabled for CLI: `terminal`, `file`, `skills`, `todo`, `clarify`.

Disabled for CLI: `web`, `browser`, `code_execution`, `vision`, `video`, `image_gen`, `video_gen`, `x_search`, `tts`, `memory`, `context_engine`, `session_search`, `delegation`, `cronjob`, `homeassistant`, `spotify`, `yuanbao`, `computer_use`.

This is defense in depth, not an OS sandbox: terminal/file remain technically capable. The runtime SOUL and review workflow prohibit dynamic execution, repository mutation, remote/network APIs, credential use and environment/secret inspection.

## Synthetic local review smoke

- Session: `20260731_121951_84412d`.
- Mode: `draft-only`.
- Synthetic base: `2a4da43cbdb1605cb06829e6b7ac30b5b4627310`.
- Synthetic head and mutable target ref: `150db9b82d628c471f925272c9bef7b38205d6bf`.
- Diff: one static line changed from `ANSWER = 1` to `ANSWER = 2`.
- Disposition: `pass`.
- Freshness re-resolved before verdict.
- Repository status, HEAD and target ref were identical before/after review.
- No code/test/build/hook/package manager/network/API execution occurred.
- Temporary fixture was cleaned after an initial Windows read-only/working-directory cleanup retry.

Full local report: `C:\Users\trmin\AppData\Local\hermes\cache\reviews\harness-6-cross-review-smoke.md`.
