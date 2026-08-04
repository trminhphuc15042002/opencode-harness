---
fingerprint: b11016412a5e8a4b
status: candidate
type: review_feedback
ticket: NMT-111
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/191"
reviewer: Nexora repository reviewer (name not provided)
date: 2026-07-31
classification: reusable_correction
scope: project
title: Backend PR tests need direct execution evidence when CI filters exclude them
proposed_target: project_rule
owner: Nexora backend maintainers
expiry: 2027-07-31
branch: fix/nmt-111-hr-project-worklog-filter
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/fix-nmt-111-hr-project-worklog-filter"
domain: backend-testing-ci
tags: ["review", "backend", "dotnet", "testing", "ci", "false-green"]
source_kind: pr_review_feedback
created_date: 2026-07-31
---

# Lesson Candidate — Backend PR tests need direct execution evidence when CI filters exclude them

## Context

NMT-111 / Nexora-Management-System / PR #191 / branch fix/nmt-111-hr-project-worklog-filter / worktree E:/Nexora_system/Nexora-Management-System/.worktrees/fix-nmt-111-hr-project-worklog-filter. The PR added regression coverage for the intersection of Employee and Project filters in Work Logs Overview.

## Problem

The tests were well scoped, but the backend CI workflow did not select WorkLogSummaryStatsServiceTests. Therefore CI status could not prove the new regression tests had run, creating false confidence for this PR and most of the backend suite.

## Root cause

backend-tests.yml is a LeaveQuota-specific workflow whose two dotnet test commands use hard-coded FullyQualifiedName filters. It is presented as the backend test check even though it excludes unrelated classes.

## Solution

Use explicit class-level local test execution and record the exact result in each backend PR until the CI workflow is broadened. This interim correction is independently verified for NMT-111; broadening the CI workflow remains a separately owned infrastructure action.

## Verification

Remote dev workflow inspection confirmed both hard-coded LeaveQuota filters. Independent local execution of WorkLogSummaryStatsServiceTests on commit c2820581 passed 5/5 in 4 seconds. PR #191 source diff confirmed assertions across TotalCount and all three breakdown collections.

## Lesson

CI evidence is only valid for the tests a workflow actually selects. For project-scoped backend work, inspect workflow filters and attach direct execution evidence for the changed test class when CI coverage is incomplete. Counterexample: once CI deterministically runs the relevant backend suite and publishes selected-test evidence, duplicate manual class evidence may be unnecessary.

## Prevention

Immediate project rule: require the exact targeted dotnet test command and result in backend PR descriptions. Stronger owned prevention: update backend CI to run the full non-integration suite plus explicitly gated PostgreSQL integration groups, and expose test counts/TRX artifacts so reviewers can verify what ran.

## Correction

Until backend CI executes the full relevant suite, every PR that adds or changes backend tests must run dotnet test locally with a FullyQualifiedName filter for the affected test class and include the exact command plus pass/fail counts in the PR description. A green backend CI check is not evidence for test classes excluded by the workflow filters.

## Rationale

The current backend workflow hard-codes LeaveQuotaServiceTests and LeaveQuotaPostgresConcurrentInitTests, so unrelated backend tests can be merged without CI executing them. Local class-level evidence prevents a false-green review conclusion while the workflow is repaired.

## Fix evidence

Fetched .github/workflows/backend-tests.yml from remote dev on 2026-07-31 and confirmed its only dotnet test filters are LeaveQuotaServiceTests and LeaveQuotaPostgresConcurrentInitTests. Independently ran dotnet test Nexora_Management_System_BE/Nexora.Tests/Nexora.Tests.csproj --filter FullyQualifiedName~WorkLogSummaryStatsServiceTests in the NMT-111 worktree: Failed 0, Passed 5, Skipped 0, Total 5. PR #191 diff asserts TotalCount plus HoursByEmployee, HoursByProject, and HoursByDay for the employee/project intersection.

## Scope and counterexample

- Scope: `project`
- Classification: `reusable_correction`
- Proposed target: `project_rule`
- Counterexample: one-off preference, unanswered question, or nit without reusable rule.

## Source (internal — never promote raw review to Obsidian)

- Ticket: NMT-111
- PR: https://github.com/Nexora-Technology/Nexora-Management-System/pull/191
- Reviewer: Nexora repository reviewer (name not provided)
- Date: 2026-07-31

### source_comments

- Reviewer confirmed the two NMT-111 regression cases correctly cover the employee/project intersection and all summary breakdowns, not only TotalCount.
- Reviewer identified that backend CI does not execute WorkLogSummaryStatsServiceTests because the workflow is restricted to two LeaveQuota test-class filters.
- Interim requirement: run the affected backend test class locally and paste the exact command and result into the PR description.
