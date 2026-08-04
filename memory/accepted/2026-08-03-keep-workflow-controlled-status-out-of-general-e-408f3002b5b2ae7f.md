---
fingerprint: 408f3002b5b2ae7f
status: accepted
type: review_feedback
ticket: NMT-107
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/189"
scope: project
title: Keep workflow-controlled status out of general employee updates
classification: reusable_correction
proposed_target: project_rule
owner: Nexora backend maintainers
expiry: 2027-02-03
branch: feature/nmt-107-manager-field-business-rule
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/feature-nmt-107-manager-field-business-rule"
domain: api-contract
tags: ["review", "api-contract", "hrms", "testing", "workflow"]
approver: trminhphuc15042002
fix_verification: "NMT-107 commit 8b9e53e3; focused BE 90/90, focused FE 4/4, full FE 202/202, solution build 0 errors/0 warnings, origin/dev baseline classification, CI SUCCESS, independent Arbiter APPROVE."
promoted_date: 2026-08-03
accepted_date: 2026-08-03
destination: accepted
human_approved: false
source_kind: pr_review_feedback
---

# Accepted Lesson — Keep workflow-controlled status out of general employee updates

## Context

NMT-107 employee manager business rules, PR #189, employee profile update API.

## Problem

Status is workflow-owned but appears in the general update shape; changed status must be rejected and callers must use the dedicated status operation.

## Root cause

The general update contract mixed ordinary profile fields with a workflow-controlled field.

## Solution

Audit current callers, document the breaking contract, and require contract tests or types that omit status from profile updates.

## Verification

NMT-107 commit 8b9e53e3; focused BE 90/90, focused FE 4/4, full FE 202/202, solution build 0 errors/0 warnings, origin/dev baseline classification, CI SUCCESS, independent Arbiter APPROVE.

## Lesson

Domain invariants and API compatibility are separate obligations; enforcing the invariant does not prove callers migrated.

## Prevention

Add a repository-wide caller/payload audit and contract test whenever workflow-owned fields are changed or removed from a general update.

## Correction

Audit every employee update caller and keep status transitions on the dedicated status endpoint instead of the general profile update contract.

## Rationale

UpdateAsync rejects changed Status to preserve workflow invariants, but a general update DTO that still exposes Status can break clients that echo it.

## Provenance

- Candidate: `2026-08-03-keep-workflow-controlled-status-out-of-general-e-408f3002b5b2ae7f.md`
- Ticket: NMT-107
- Project: Nexora-Management-System
- Approver: trminhphuc15042002
