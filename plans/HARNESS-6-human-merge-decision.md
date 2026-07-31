# HARNESS-6 Human Merge Decision

Recorded: `2026-07-31 14:20:36 SEAST`.

## Decision

The human operator explicitly authorized merging HARNESS-6 into canonical local `main` and stated the intent to use the `cross-review` profile.

Quoted authorization from the current Hermes chat:

> "tiện thì merge vào main luôn đi tại tôi cũng tính xài luôn"

Approved candidate at the decision point:

```text
branch: ticket/harness-6-activate-cross-review-agent-profile
head: bdc8e5cd17d2647984ddb2298a1ca62daea8d3bf
base main: f9cdf22d0c1c835ac5ac024405c920db8f50921f
```

The decision remains valid for the final candidate only if the sole subsequent change is this decision record and fresh exact-head TestBench, Arbiter and Sentinel gates approve it.

## Authorized scope

- merge the reviewed HARNESS-6 branch into local canonical `main`;
- retain and use the already activated local Hermes profile `cross-review` under its documented policy and provider/data-handling gates.

## Not authorized

- push to a remote;
- create, comment on, approve or merge a GitHub PR/GitLab MR;
- fetch remote PR/MR data or add a remote selector;
- add a `/cross-review` slash command;
- deploy, mutate Huly/Jira, broaden tools/MCP, index repositories, write Obsidian, or handle credentials.

## Required final gate

The candidate containing this record must remain otherwise unchanged, pass fresh tests/validator/runtime verification and receive independent exact-head TestBench, Arbiter and Sentinel approval before local `main` moves.
