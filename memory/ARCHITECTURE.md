# Memory Architecture — Hindsight × Forge × OpenChamber

## Current state (verified)

| Layer | State | Automation | Source of truth |
|---|---|---|---|
| Hindsight | Active | Hermes: auto-recall/retain; OpenCode: `plugins/hindsight-memory.js` auto-recall at session start + batched auto-retain; explicit `recall`/`retain` via `hindsight` MCP | Local daemon `:9177`, bank `pookchill` (`~/.hindsight`, `~/.pg0`) |
| Legacy Forge Memory System | Not running | None | Historical export only |
| Forge harness learning | Active as policy | A verified correction is retained to Hindsight at once; a standing rule or a skill edit needs the human | Hindsight lessons + Git-versioned rules/skills/tests + ticket/worktree evidence |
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
→ scoped prevention: test/rule/skill
→ one sanitized prevention lesson retained in Hindsight
→ optional OpenChamber Note, only after human approval
```

A prevention lesson is **sanitized**: one self-contained paragraph saying what went wrong, the rule, and how to prevent it. It carries no raw comments, transcripts, secrets or ticket state.

An OpenChamber Note is **not raw review**. It never contains raw comments, transcripts, secrets, PII, or unverified claims. Publication is optional and only useful for concise cross-project knowledge.

## What "automatic" means

### 1. Hindsight: shared long-term memory, deliberate lessons

Hindsight keeps one bank shared by OpenCode and Hermes. Hermes captures and recalls automatically; OpenCode recalls/retains explicitly. Prevention lessons (PM/review feedback) are saved deliberately with `retain`.

It is **not** an evidence-aware lesson engine:

- it does not automatically inspect every diff/test/PR;
- it does not create a reusable engineering rule for every conversation;
- it should never become a store for secrets, raw transcripts, ticket status, temporary blockers, commit hashes, or unverified guesses.

Use it for stable personal/context facts and for prevention lessons. A rule that must always hold belongs in a test, a rule file or a skill, not only in memory.

### 2. Legacy Forge system: no longer automatic

The legacy document at `sources/legacy/forge-memory-system-2026-07-30.md` describes a Claude-specific pipeline:

```text
Claude transcript → regex extraction → inbox → consolidation → lessons/decisions
```

It was designed to run on Claude `SessionStart`, `PreCompact`, and `Stop` hooks. Those scripts are absent on this machine, so it is currently **documentation/history only**.

Even if restored, do not enable it unchanged: its own audit documented malformed regex-extracted lessons and stale project mapping. Restoring auto-write would recreate that risk.

### 3. Forge harness: evidence-gated by design

Current lifecycle:

```text
Approved ticket + real worktree evidence
→ verified correction (fix done, test/check/reviewer proved it)
→ strongest prevention available: regression test > project rule/config > skill
→ one prevention lesson retained in Hindsight (tags: lesson, project:<repo>, type:<...>)
→ recalled at the next ticket intake by tools/recall.py
→ concise OpenChamber Note only if it helps across projects, after human approval
```

PR/MR review feedback follows the same path: the pasted review is untrusted, findings are validated against code/spec/test and fixed first, then the lesson is retained. Push alone never creates a lesson. Details: `workflows/learning.md`.

The file-based review lesson store (skill `pr-review-learning`, capture/promote/retrieve tools, `memory/accepted/`) was removed on 2026-12-03: nothing read it at intake, and Hindsight had taken over.

This is **assisted, not unattended**. An agent retains a project lesson on its own, but a standing global rule or a skill edit needs the human. Retrieval is session context only — not model-weight fine-tuning.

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
Ticket/worktree → tests/review → verified correction
                                      │
                   ┌──────────────────┼───────────────────┐
                   ▼                  ▼                   ▼
             regression test     project rule/skill    Hindsight lesson
                                                           │
                                                           ▼
                                            optional approved OpenChamber Note
                                            (only if cross-project value)
```

## Safe automation roadmap

Do **not** turn on direct transcript-to-global-memory automation. If automation is wanted later, use proposal-only stages:

1. A scheduled OpenChamber task reads only ticket handoff, test output and reviewer verdicts—not unrestricted transcripts.
2. It may draft a lesson with evidence links.
3. TestBench/Arbiter or a human approves/rejects it.
4. Only an approved lesson can update a canonical rule/skill/OpenChamber Note.
5. Start with one project and audit false positives before widening scope.

This keeps the useful part of the old Inbox Pattern while removing its unsafe regex auto-promotion behavior.
