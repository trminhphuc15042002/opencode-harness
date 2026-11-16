# Memory Architecture — Hindsight × Forge × OpenChamber

## Current state (verified)

| Layer | State | Automation | Source of truth |
|---|---|---|---|
| Hindsight | Active | Hermes: auto-recall/retain; OpenCode: `plugins/hindsight-memory.js` auto-recall at session start + batched auto-retain; explicit `recall`/`retain` via `hindsight` MCP | Local daemon `:9177`, bank `pookchill` (`~/.hindsight`, `~/.pg0`) |
| Legacy Forge Memory System | Not running | None | Historical export only |
| Forge harness learning | Active as policy/templates | Candidate creation can be assisted; promotion is deliberately gated | Git-versioned harness + ticket/worktree evidence |
| OpenChamber Notes/Plans | Active, written by hand | None | Human-readable cross-project knowledge (ObsidianMind retired 2026-10-17) |

**No automatic publication** is enabled by this architecture document or ticket; publishing a note remains an explicit human-gated action.

## Trust boundaries

Raw review feedback, PR descriptions, source comments and chat transcripts are **untrusted** input. They may be used to start investigation but cannot become a durable rule, accepted lesson or OpenChamber Note by copy/paste.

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
→ optional approved OpenChamber Note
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

An OpenChamber Note is **not raw review**. It never contains raw comments, transcripts, secrets, PII, or unverified claims. Publication is optional and only useful for concise cross-project knowledge.

## What "automatic" means

### 1. Hindsight: shared long-term memory, deliberate lessons

Hindsight keeps one bank shared by OpenCode and Hermes. Hermes captures and recalls automatically; OpenCode recalls/retains explicitly. Prevention lessons (PM/review feedback) are saved deliberately with `retain`.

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
→ concise OpenChamber Note only if it helps across projects
```

PR/MR review feedback follows the same gates with dedicated tooling:

```text
Ticket intake → tools/retrieve-review-lessons.py (relevant accepted only)
Review pasted (untrusted) → sanitize/classify
→ tools/capture-review-feedback.py → learning-card under memory/candidates/review-feedback/
→ tools/promote-review-lesson.py (named approver + fix verification;
   human-approved for global scope/target or global destination)
→ memory/accepted/ and optional hand-written OpenChamber Note
```

Push alone never creates a lesson. OpenChamber Notes must stay concise and must not include raw review bodies. Skill: `pr-review-learning`.

Learning-card sections: Context, Problem, Root cause, Solution, Verification, Lesson, Prevention — plus typed metadata (type/status/scope/project/ticket/fingerprint/owner/expiry/tags).

Security gates (blocking): ISO-only dates (no path traversal), candidate path confinement under `memory/candidates/`, no overwrite of accepted lessons, GitLab/GitHub token rejection.

This is currently **assisted, not unattended**. An agent may draft a candidate, but it must not auto-promote a global rule. Retrieval is session context only — not model-weight fine-tuning.

### 4. OpenChamber Notes: optional final knowledge layer, not a runtime database

OpenChamber Notes should contain stable, human-readable cross-project knowledge:

- approved architecture rationale;
- approved reusable lessons/patterns;
- project maps and runbooks;
- links to ticket, PR, test evidence and canonical harness docs.

It should not contain raw transcripts, raw review, secrets, automatic every-session logs, or unreviewed lesson candidates.

## Recommended combined model

```text
                    ┌───────────────────────────────┐
                    │ Hindsight (shared memory)      │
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
                                            optional approved OpenChamber Note
                                            (only if cross-project value)
```

## Safe automation roadmap

Do **not** turn on direct transcript-to-global-memory automation. If automation is wanted later, use proposal-only stages:

1. A scheduled OpenChamber task reads only ticket handoff, test output and reviewer verdicts—not unrestricted transcripts.
2. It may create a markdown candidate with evidence links and expiry.
3. TestBench/Arbiter or a human approves/rejects it.
4. Only an accepted lesson can update canonical rule/skill/OpenChamber Note.
5. Start with one project and audit false positives before widening scope.

This keeps the useful part of the old Inbox Pattern while removing its unsafe regex auto-promotion behavior.
