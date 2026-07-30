# HARNESS-1 — Implementation Plan

## Decision
Use proposal-only automation. Pasted PR/MR review feedback is untrusted evidence, not an automatic global lesson. Capture is deterministic and local; promotion is an explicit, reviewable action. Obsidian receives only approved, concise cross-project lessons.

## Flow

```text
push → PR/MR opened → cross-review feedback pasted into Hermes
→ sanitize + classify → fix code → tests/review evidence
→ Markdown candidate (deduped)
→ reviewer/human decision
→ test/rule/skill/accepted lesson
→ optional Obsidian evergreen note after explicit human approval
```

## Implementation slices

1. RED/GREEN capture tests and CLI:
   - structured JSON input;
   - required provenance/evidence fields;
   - secret-like content rejection;
   - deterministic dedupe fingerprint;
   - Markdown candidate under `memory/candidates/review-feedback/`.
2. RED/GREEN promotion tests and CLI:
   - parse candidate frontmatter/body;
   - require fix verification and named approver;
   - require `--human-approved` for global/Obsidian;
   - copy accepted canonical lesson and write concise Obsidian note;
   - never copy raw review body into Obsidian.
3. Add `pr-review-learning` skill, workflow and templates; patch memory governance and operating guide.
4. Add a durable session-worktree adapter:
   - one repository is a Hermes Project;
   - one ticket/PR is one persistent named worktree + branch;
   - one or more Hermes chat sessions run with CWD bound to that worktree;
   - locally ignore `.forge/` metadata so it cannot enter the PR;
   - do not use native `hermes -w` for ticket work because its random worktree is session-temporary and cleanup-oriented.
6. Run focused tests, full harness validation, secret-pattern scan and diff check.
7. Independent Arbiter review and Sentinel review because review text is untrusted and sensitive-file lessons are in scope.
8. Human merge gate; after merge, expose the new skill to Hermes profiles and create the Obsidian Lessons index.

## Non-goals
- No GitHub/GitLab/Huly API or credential integration yet.
- No automatic action on `git push`—review evidence does not exist at push time.
- No transcript scraping or regex auto-promotion.
- No automatic global ban on committing `spec/` or `plans/`; scope must be proven.
