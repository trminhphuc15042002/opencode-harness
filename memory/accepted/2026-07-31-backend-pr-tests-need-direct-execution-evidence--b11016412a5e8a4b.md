---
fingerprint: b11016412a5e8a4b
status: accepted
type: review_feedback
ticket: NMT-111
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/191"
scope: project
title: Backend PR tests need direct execution evidence when CI filters exclude them
classification: reusable_correction
proposed_target: project_rule
owner: Nexora backend maintainers
expiry: 2027-07-31
branch: fix/nmt-111-hr-project-worklog-filter
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/fix-nmt-111-hr-project-worklog-filter"
domain: backend-testing-ci
tags: ["review", "backend", "dotnet", "testing", "ci", "false-green"]
approver: Trần Minh Phúc
fix_verification: "Remote dev backend-tests.yml contains only the LeaveQuotaServiceTests and LeaveQuotaPostgresConcurrentInitTests filters; independent local WorkLogSummaryStatsServiceTests execution on NMT-111 commit c2820581 passed 5/5 in 4 seconds; PR #191 diff covers TotalCount, HoursByEmployee, HoursByProject, and HoursByDay."
promoted_date: 2026-07-31
accepted_date: 2026-07-31
destination: accepted
human_approved: false
source_kind: pr_review_feedback
---

# Accepted Lesson — Backend PR tests need direct execution evidence when CI filters exclude them

## Context

NMT-111 / Nexora-Management-System / PR #191 / branch fix/nmt-111-hr-project-worklog-filter / worktree E:/Nexora_system/Nexora-Management-System/.worktrees/fix-nmt-111-hr-project-worklog-filter. The PR added regression coverage for the intersection of Employee and Project filters in Work Logs Overview.

## Problem

The tests were well scoped, but the backend CI workflow did not select WorkLogSummaryStatsServiceTests. Therefore CI status could not prove the new regression tests had run, creating false confidence for this PR and most of the backend suite.

## Root cause

backend-tests.yml is a LeaveQuota-specific workflow whose two dotnet test commands use hard-coded FullyQualifiedName filters. It is presented as the backend test check even though it excludes unrelated classes.

## Solution

Use explicit class-level local test execution and record the exact result in each backend PR until the CI workflow is broadened. This interim correction is independently verified for NMT-111; broadening the CI workflow remains a separately owned infrastructure action.

## Verification

Remote dev backend-tests.yml contains only the LeaveQuotaServiceTests and LeaveQuotaPostgresConcurrentInitTests filters; independent local WorkLogSummaryStatsServiceTests execution on NMT-111 commit c2820581 passed 5/5 in 4 seconds; PR #191 diff covers TotalCount, HoursByEmployee, HoursByProject, and HoursByDay.

## Lesson

CI evidence is only valid for the tests a workflow actually selects. For project-scoped backend work, inspect workflow filters and attach direct execution evidence for the changed test class when CI coverage is incomplete. Counterexample: once CI deterministically runs the relevant backend suite and publishes selected-test evidence, duplicate manual class evidence may be unnecessary.

## Prevention

Immediate project rule: require the exact targeted dotnet test command and result in backend PR descriptions. Stronger owned prevention: update backend CI to run the full non-integration suite plus explicitly gated PostgreSQL integration groups, and expose test counts/TRX artifacts so reviewers can verify what ran.

## Correction

Until backend CI executes the full relevant suite, every PR that adds or changes backend tests must run dotnet test locally with a FullyQualifiedName filter for the affected test class and include the exact command plus pass/fail counts in the PR description. A green backend CI check is not evidence for test classes excluded by the workflow filters.

## Rationale

The current backend workflow hard-codes LeaveQuotaServiceTests and LeaveQuotaPostgresConcurrentInitTests, so unrelated backend tests can be merged without CI executing them. Local class-level evidence prevents a false-green review conclusion while the workflow is repaired.

## Provenance

- Candidate: `2026-07-31-backend-pr-tests-need-direct-execution-evidence--b11016412a5e8a4b.md`
- Ticket: NMT-111
- Project: Nexora-Management-System
- Approver: Trần Minh Phúc
