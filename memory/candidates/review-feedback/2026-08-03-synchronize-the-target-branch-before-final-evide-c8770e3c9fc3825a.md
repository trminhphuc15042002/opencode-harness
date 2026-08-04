---
fingerprint: c8770e3c9fc3825a
status: candidate
type: review_feedback
ticket: NMT-107
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/189"
reviewer: nexoratechno; independent Arbiter
date: 2026-08-03
classification: reusable_correction
scope: project
title: Synchronize the target branch before final evidence
proposed_target: project_rule
owner: Nexora maintainers
expiry: 2027-02-03
branch: feature/nmt-107-manager-field-business-rule
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/feature-nmt-107-manager-field-business-rule"
domain: git-merge
tags: ["review", "git", "merge", "testing", "ci", "baseline"]
source_kind: pr_review_feedback
created_date: 2026-08-03
---

# Lesson Candidate — Synchronize the target branch before final evidence

## Context

NMT-107 PR #189 was behind dev while CI and reviewer classification were in progress.

## Problem

Evidence from a stale feature branch was not final integration evidence.

## Root cause

The branch was verified before synchronization with its merge target.

## Solution

Merge target first, then rerun deterministic tests and independent review on the integrated head.

## Verification

NMT-107 merged origin/dev at c13458a0, origin/dev ancestor check passed, exact six full-suite failures reproduced on detached origin/dev, commit 8b9e53e3 pushed and CI SUCCESS.

## Lesson

Final evidence must be tied to a head that contains the current target branch.

## Prevention

Pre-review gate: target ancestor check, merge/rebase, deterministic verification, independent review, then push.

## Correction

Verify the target branch is integrated before running final tests and review.

## Rationale

A stale branch can make baseline failures look like feature regressions and force reviewers to repeat classification.

## Fix evidence

NMT-107 merged origin/dev at c13458a0, origin/dev ancestor check passed, exact six full-suite failures reproduced on detached origin/dev, commit 8b9e53e3 pushed and CI SUCCESS.

## Scope and counterexample

- Scope: `project`
- Classification: `reusable_correction`
- Proposed target: `project_rule`
- Counterexample: one-off preference, unanswered question, or nit without reusable rule.

## Source (internal — never promote raw review to Obsidian)

- Ticket: NMT-107
- PR: https://github.com/Nexora-Technology/Nexora-Management-System/pull/189
- Reviewer: nexoratechno; independent Arbiter
- Date: 2026-08-03

### source_comments

- Paraphrased PM feedback and independent review; no secrets or raw transcript.
