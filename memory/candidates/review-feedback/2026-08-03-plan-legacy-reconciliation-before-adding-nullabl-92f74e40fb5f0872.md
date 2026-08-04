---
fingerprint: 92f74e40fb5f0872
status: candidate
type: review_feedback
ticket: NMT-108
project: Nexora Management System
pr_url: not-recorded
reviewer: PM review
date: 2026-08-03
classification: reusable_correction
scope: project
title: Plan legacy reconciliation before adding nullable consumption markers
proposed_target: test
owner: Nexora HRMS team
expiry: 2027-08-03
branch: fix/nmt-108-leave-quota
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/fix-nmt-108-leave-quota"
domain: HRMS leave quota
tags: ["migration", "legacy-data", "quota", "review", "data-integrity"]
source_kind: pr_review_feedback
created_date: 2026-08-03
---

# Lesson Candidate — Plan legacy reconciliation before adding nullable consumption markers

## Context

Nexora Management System ticket NMT-108 on branch fix/nmt-108-leave-quota in its persistent ticket worktree; leave-quota consumption and cancellation behavior across a nullable marker migration.

## Problem

A fail-closed cancellation guard on null QuotaConsumedDays protected quota integrity but would have prevented cancellation of every legacy Approved ticket immediately after deployment.

## Root cause

The feature designed the new-record invariant and schema migration independently from the operational lifecycle of existing rows; nullable marker compatibility was treated only as a rejection case rather than a deployment reconciliation requirement.

## Solution

Keep the migration schema-only and add a role-gated manual RestoreQuotaDays escape hatch that atomically stamps markers, restores exactly once, and rolls back cancellation when restoration fails. Preserve marker-driven restoration for new records and document the deploy procedure.

## Verification

NMT-108 implemented HR/Admin/CEO RestoreQuotaDays for legacy Approved tickets, exact marker-driven restoration for new tickets, transactional and InMemory rollback, and schema-only migration. Focused backend tests passed 68/68, frontend tests 19/19, build and changed-file lint passed; independent Arbiter APPROVE, TestBench PASS, Sentinel APPROVE.

## Lesson

For project-scoped accounting/quota marker migrations, fail-closed runtime guards must be paired with a tested legacy reconciliation path before deployment. Counterexample: a nullable informational field that neither gates operations nor drives financial/quota restoration does not require this workflow.

## Prevention

Require regression tests for legacy null rows, explicit restore/backfill decision in the ticket plan and PR deploy checklist, migration purity checks, and independent data-integrity review before merge.

## Correction

When a schema-only migration adds nullable accounting or quota-consumption markers to existing approved records, define and test an operational reconciliation path before deploy. Either backfill inferred markers under an approved backup-gated procedure or provide an authorized manual override that records the reconciled amount; never silently treat a missing marker as zero or permanently strand the legacy workflow.

## Rationale

Fail-closed marker handling prevents incorrect quota restoration but can block every pre-migration approved ticket. A deployable change needs both data-integrity safety and an explicit legacy operating path.

## Fix evidence

NMT-108 implemented HR/Admin/CEO RestoreQuotaDays for legacy Approved tickets, exact marker-driven restoration for new tickets, transactional and InMemory rollback, and schema-only migration. Focused backend tests passed 68/68, frontend tests 19/19, build and changed-file lint passed; independent Arbiter APPROVE, TestBench PASS, Sentinel APPROVE.

## Scope and counterexample

- Scope: `project`
- Classification: `reusable_correction`
- Proposed target: `test`
- Counterexample: one-off preference, unanswered question, or nit without reusable rule.

## Source (internal — never promote raw review to Obsidian)

- Ticket: NMT-108
- PR: not-recorded
- Reviewer: PM review
- Date: 2026-08-03

### source_comments

- PM identified that all pre-migration Approved leave tickets would have null consumption markers and asked for either backfill or manual reconciliation before deploy.
- Independent Arbiter verified the manual reconciliation path and rollback behavior after corrections.
