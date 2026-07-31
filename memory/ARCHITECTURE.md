# Memory Architecture — Hermes × Forge × Obsidian

## Current state (verified)

| Layer | State | Automation | Source of truth |
|---|---|---|---|
| Hermes built-in memory | Active | Agent-assisted persistence of durable user/memory facts; not every turn is a lesson | Hermes `MEMORY.md` / `USER.md` state |
| Hermes external-memory provider | Not active | None | No provider selected |
| Legacy Forge Memory System | Not running | None | Historical export only |
| Forge harness learning | Active as policy/templates | Candidate creation can be assisted; promotion is deliberately gated | Git-versioned harness + ticket/worktree evidence |
| ObsidianMind | Exists, but not connected as a runtime provider | None | Human-readable cross-project vault |

**No automatic vault write** is enabled by this architecture document or ticket; publication remains an explicit human-gated action.

## Trust boundaries

Raw review feedback, PR descriptions, source comments and chat transcripts are **untrusted** input. They may be used to start investigation but cannot become a durable rule, accepted lesson or Obsidian note by copy/paste.

```text
raw feedback
→ map to code/spec/test
→ reproduce or validate
→ fix
→ deterministic verification
→ independent verdict when required
→ sanitized Learning Card candidate
→ human approval
→ scoped prevention/test/rule/skill
→ optional approved Obsidian publication
```

The approval target is a **sanitized** Learning Card with:

```text
Context
Problem
Root cause
Solution
Verification
Lesson
Prevention
```

An Obsidian note is **not raw review**. It never contains raw comments, transcripts, secrets, PII, or unverified claims. Publication is optional and only useful for concise cross-project knowledge.

## What "automatic" means

### 1. Hermes built-in memory: partly automatic

Hermes can retain concise durable facts such as user preferences, recurring conventions, and stable environment facts. With `write_approval: false`, a qualifying memory write does not need a separate approval prompt.

It is **not** an evidence-aware lesson engine:

- it does not automatically inspect every diff/test/PR;
- it does not create a reusable engineering rule for every conversation;
- it should never become a store for secrets, raw transcripts, ticket status, temporary blockers, commit hashes, or unverified guesses.

Use it for stable personal/context facts. Do not use it as the canonical engineering knowledge base.

### 2. Legacy Forge system: no longer automatic

The legacy document at `sources/legacy/forge-memory-system-2026-07-30.md` describes a Claude-specific pipeline:

```text
Claude transcript → regex extraction → inbox → consolidation → lessons/decisions
```

It was designed to run on Claude `SessionStart`, `PreCompact`, and `Stop` hooks. Those scripts are absent on this machine, so it is currently **documentation/history only**.

Even if restored, do not enable it unchanged: its own audit documented malformed regex-extracted lessons and stale project mapping. Restoring auto-write would recreate that risk.

### 3. Forge harness: evidence-gated by design

Current intended lifecycle:

```text
Approved ticket + real worktree evidence
→ candidate lesson in `memory/candidates/`
→ reviewer/owner verifies scope, evidence, owner and expiry
→ promotion to a test, project rule, skill, or `memory/accepted/`
→ concise Obsidian note only if it helps across projects
```

PR/MR review feedback follows the same gates with dedicated tooling:

```text
Ticket intake → tools/retrieve-review-lessons.py (relevant accepted only)
Review pasted (untrusted) → sanitize/classify
→ tools/capture-review-feedback.py → learning-card under memory/candidates/review-feedback/
→ tools/promote-review-lesson.py (named approver + fix verification;
   human-approved for global scope/target or global/Obsidian destination)
→ memory/accepted/ and optional Obsidian Forge/Lessons
```

Push alone never creates a lesson. Obsidian notes must stay concise and must not include raw review bodies. Skill: `pr-review-learning`.

Learning-card sections: Context, Problem, Root cause, Solution, Verification, Lesson, Prevention — plus typed metadata (type/status/scope/project/ticket/fingerprint/owner/expiry/tags).

Security gates (blocking): ISO-only dates (no path traversal), candidate path confinement under `memory/candidates/`, Obsidian writes always under vault root, atomic promotion (no accepted leftover on Obsidian failure), GitLab/GitHub token rejection.

This is currently **assisted, not unattended**. An agent may draft a candidate, but it must not auto-promote a global rule. Retrieval is session context only — not model-weight fine-tuning.

### 4. Obsidian: optional final knowledge layer, not a runtime database

ObsidianMind should contain stable, human-readable cross-project knowledge:

- approved architecture rationale;
- approved reusable lessons/patterns;
- project maps and runbooks;
- links to ticket, PR, test evidence and canonical harness docs.

It should not contain raw transcripts, raw review, secrets, automatic every-session logs, or unreviewed lesson candidates.

## Recommended combined model

```text
                    ┌───────────────────────────────┐
                    │ Hermes built-in memory          │
                    │ stable user/environment facts   │
                    └──────────────┬────────────────┘
                                   │ context only
                                   ▼
Ticket/worktree → tests/review → candidate lesson → reviewer/human gate
                                      │
                   ┌──────────────────┼───────────────────┐
                   ▼                  ▼                   ▼
             regression test     project rule/skill    accepted lesson
                                                           │
                                                           ▼
                                            optional approved Obsidian note/link
                                            (only if cross-project value)
```

## Safe automation roadmap

Do **not** turn on direct transcript-to-global-memory automation. If automation is wanted later, use proposal-only stages:

1. A durable Hermes cron/job reads only ticket handoff, test output and reviewer verdicts—not unrestricted transcripts.
2. It may create a markdown candidate with evidence links and expiry.
3. TestBench/Arbiter or a human approves/rejects it.
4. Only an accepted lesson can update canonical rule/skill/Obsidian note.
5. Start with one project and audit false positives before widening scope.

This keeps the useful part of the old Inbox Pattern while removing its unsafe regex auto-promotion behavior.
