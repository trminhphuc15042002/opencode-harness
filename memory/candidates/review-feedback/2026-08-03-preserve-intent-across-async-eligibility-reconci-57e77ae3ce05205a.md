---
fingerprint: 57e77ae3ce05205a
status: candidate
type: review_feedback
ticket: NMT-107
project: Nexora Management System
pr_url: "branch-review:feature/nmt-107-manager-field-business-rule"
reviewer: PM reviewer (name not provided) + independent Arbiter
date: 2026-08-03
classification: blocking_correction
scope: project
title: Preserve intent across async eligibility reconciliation
proposed_target: test
owner: Nexora HRMS team
expiry: 2027-01-30
branch: feature/nmt-107-manager-field-business-rule
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/feature-nmt-107-manager-field-business-rule"
domain: HRMS frontend state reconciliation and API compatibility
tags: ["hrms", "async-state", "eligibility", "api-contract", "review-feedback", "regression-test"]
source_kind: pr_review_feedback
created_date: 2026-08-03
---

# Lesson Candidate — Preserve intent across async eligibility reconciliation

## Context

NMT-107 PM follow-up on the employee direct-manager business rule and employee update contract in the isolated ticket worktree.

## Problem

The form cleared manager selection before refreshing eligible managers, then treated the resulting empty value as proof that the old manager was invalid. Save became blocked with a misleading warning even when the old manager remained eligible. The status guard also changed the general employee PUT contract and required a caller audit.

## Root cause

Transient UI state, user intent, and authoritative eligibility outcome were collapsed into the same empty-selection representation. Internal call-site evidence was also at risk of being overstated as evidence about external clients.

## Solution

On successful refresh, reconcile against the current selection or stored manager ID and restore it when present in authoritative options; only a confirmed absence triggers warning and Save blocking. On fetch failure, restore the stored manager without claiming ineligibility. Keep status transitions on the dedicated endpoint and report external compatibility as unknown.

## Verification

Regression tests cover still-eligible restore, confirmed invalidation without silent clearManagerId, fetch failure, no-manager employees, replacement selection, loading and stale-response cancellation. Full frontend tests/build, backend contract tests, diff checks and independent Arbiter approval confirm the correction.

## Lesson

Never infer a domain invalidation solely from transient UI state created by the client itself. Carry or reconstruct the prior value until authoritative reconciliation completes. Repository-wide caller audits prove only in-repo compatibility; external-client compatibility remains unknown unless separately inventoried.

## Prevention

For every async option refresh that can clear a persisted selection, require tests for: old value still eligible, old value truly ineligible, request failure, stale response, explicit replacement, and payload clear intent. For every service update guard that changes an endpoint contract, enumerate production callers and inspect serialized payloads, while labeling external clients unknown.

## Correction

When an async eligibility refresh optimistically clears a controlled selection, retain enough prior state to restore the existing value if it remains eligible; warn or block only after the authoritative response confirms invalidation. Treat fetch failure separately from confirmed ineligibility. For update-contract guards, audit every in-repo serialized payload and explicitly classify external clients as unknown.

## Rationale

NMT-107 initially inferred manager invalidation from an empty UI selection, but the UI itself had emptied that selection before the request. This produced a false warning and forced a manager re-pick even when the backend still returned the old manager. Separately, moving employee status transitions to UpdateStatusAsync is an API-contract change that cannot be declared safe for unknown external clients solely from an internal caller audit.

## Fix evidence

TDD reproduced the optimistic-reset defect with two expected failing tests. After correction, focused manager tests passed 12/12, full HRMS Vitest passed 210/210, Next production build and TypeScript passed, backend status-contract tests passed 2/2, diff checks passed, and an independent Arbiter approved the corrected diff. Targeted lint retained one documented pre-existing error outside the ticket diff.

## Scope and counterexample

- Scope: `project`
- Classification: `blocking_correction`
- Proposed target: `test`
- Counterexample: one-off preference, unanswered question, or nit without reusable rule.

## Source (internal — never promote raw review to Obsidian)

- Ticket: NMT-107
- PR: branch-review:feature/nmt-107-manager-field-business-rule
- Reviewer: PM reviewer (name not provided) + independent Arbiter
- Date: 2026-08-03

### source_comments

- PM identified that eligibility reconciliation visually cleared manager state but sent neither a replacement nor explicit clear intent.
- Independent Arbiter found the first correction over-blocked because optimistic reset was mistaken for confirmed invalidation.
