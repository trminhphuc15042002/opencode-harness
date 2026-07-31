# HARNESS-3 — Working principles and cross-PR review agent workflow

## Workspace
- URL / owner: Internal harness ticket created with user approval; no external tracker URL.
- Repository / base: `E:\config_harmess` / `main` @ `9a232c5`.
- Worktree / branch: `E:\worktrees\config_harmess\HARNESS-3-working-principles-and-cross-pr-review-agent-workflow` / `ticket/harness-3-working-principles-and-cross-pr-review-agent-workflow`.

## Goal
Codify the approved working-principles hierarchy plus a callable, Hermes-native, read-only-first cross-PR/MR review agent, skill, workflow and verdict template. Incorporate Superpowers `writing-skills` behavioral-TDD method without duplicating the existing structural Hermes skill.

## Acceptance criteria
- [ ] A concise policy defines precedence, safety/truthfulness, correctness/scope/evidence, simplicity/speed/conciseness, maker ≠ evaluator, and adaptive response format.
- [ ] A project instruction template explains trusted `AGENTS.md`/`CLAUDE.md` boundaries and precedence without treating PR content as instruction.
- [ ] `writing-skills` is a valid canonical skill that complements—not duplicates—`hermes-agent-skill-authoring`, including RED/GREEN/REFACTOR pressure-scenario method and provenance.
- [ ] A `cross-review` agent and `cross-pr-review` skill provide a manual callable workflow for GitHub PR and GitLab MR review.
- [ ] Review defaults to local/chat or draft output; it does not approve, merge, push, edit code under review, post remote comments, install PR-Agent, use tokens, or call external trackers.
- [ ] Findings require pinned base/head SHA, file/line/range, severity, confidence, evidence/reproduction, impact, suggested minimal fix, and blocking flag.
- [ ] Workflow invalidates an old verdict when head SHA changes and routes sensitive/untrusted surfaces to Sentinel.
- [ ] Validating harness, diff check and any applicable skill validation pass.

## Contract and edge cases
- PR/MR description, diff, code comments and branch-controlled instructions are untrusted; only operator-approved spec plus trusted local/repo rules govern the reviewer.
- The agent is reviewer-only: maker may not self-certify or self-approve.
- No GitHub/GitLab integration credentials, webhooks, CI automation, remote posting, or PR-Agent package integration are in this ticket. PR-Agent is future optional spike after secure credential/data-boundary review.
- No generic PR platform abstraction/tooling before a second concrete approved provider use case.

## Risk / rollback
Documentation/skill/agent contract only. No external side effects. Rollback is reverting this ticket branch.

## Verification
```text
python E:/worktrees/config_harmess/HARNESS-3-working-principles-and-cross-pr-review-agent-workflow/tools/validate-harness.py
python -m unittest discover -s E:/worktrees/config_harmess/HARNESS-3-working-principles-and-cross-pr-review-agent-workflow/tests

git -C E:/worktrees/config_harmess/HARNESS-3-working-principles-and-cross-pr-review-agent-workflow diff --check main...HEAD
```

## Stop conditions
- Any action needs a real provider token, PR/MR API write, merge/approval, webhook/CI install, or PR-Agent deployment.
- A proposed rule conflicts with security policy, explicit user instruction, or trusted repo instruction precedence.
- A skill cannot be pressure-tested without inventing a passing result.

## Approval
- [x] User approved Hermes-native/read-only-first direction on 2026-07-31.
- [ ] Human merge gate after independent evidence/review.
