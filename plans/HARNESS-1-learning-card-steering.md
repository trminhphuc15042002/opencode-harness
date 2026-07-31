# HARNESS-1 Steering — Learning Card Schema and Retrieval Loop

User clarified the desired technical-memory unit:

> Every Forge learning memory represents a verified lesson, a fixed bug, or a learned pattern—not an arbitrary chat fact.

## Required learning card

Each technical lesson must preserve at least:

```markdown
## Context
What ticket/project/PR/worktree and behavior were being changed?

## Problem
What was wrong, including impact and the reviewer/test evidence?

## Root cause
Why did it happen? Do not confuse the symptom with the cause.

## Solution
What changed?

## Verification
Which deterministic checks/reviewer evidence proved the fix?

## Lesson
What reusable insight follows, with scope and counterexample?

## Prevention
Which regression test, project rule, skill, `.gitignore`, secret scan or CI gate prevents recurrence?
```

Metadata must include: type (`bug_fix`, `review_feedback`, `pattern`, `decision`, `guardrail`), status, scope, project, ticket, PR/MR, branch/worktree, fingerprint, owner, created/accepted dates, expiry/review date and evidence links.

## Automation boundary

```text
Verified fix/review outcome
→ agent may AUTO-DRAFT candidate + fingerprint/dedupe
→ TestBench/Arbiter validates evidence and scope
→ project owner/human accepts/rejects
→ promote to strongest durable control (test/rule/skill)
→ optional concise Obsidian note for approved cross-project knowledge
→ retrieve only relevant lessons at future ticket/session intake
→ revalidate/expire/supersede stale lessons
```

No raw transcript ingestion and no automatic global/Obsidian promotion.

## Retrieval behavior

At the start of a ticket session, Forge should load only relevant knowledge by project/domain/tags and similarity to the task—not all notes. Project-local rules/tests take precedence over Obsidian summaries. Accepted Obsidian lessons are context references, not model-weight training.

## Obsidian boundary

The vault exists at `C:\Users\trmin\ObsidianMind`, but it is not yet runtime-wired. After implementation passes independent review and merges, configure the resolved vault path and create a `Forge/Lessons` index. Only accepted cross-project summaries go there; raw review comments stay out.
