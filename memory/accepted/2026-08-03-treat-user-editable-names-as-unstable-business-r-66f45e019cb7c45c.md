---
fingerprint: 66f45e019cb7c45c
status: accepted
type: review_feedback
ticket: NMT-107
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/189"
scope: project
title: Treat user-editable names as unstable business-rule identifiers
classification: reusable_correction
proposed_target: project_rule
owner: Nexora backend maintainers
expiry: 2027-02-03
branch: feature/nmt-107-manager-field-business-rule
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/feature-nmt-107-manager-field-business-rule"
domain: business-rules
tags: ["review", "business-rules", "constants", "data-model", "hrms"]
approver: trminhphuc15042002
fix_verification: "NMT-107 commit 8b9e53e3; focused BE 90/90, focused FE 4/4, full FE 202/202, solution build 0 errors/0 warnings, origin/dev baseline classification, CI SUCCESS, independent Arbiter APPROVE."
promoted_date: 2026-08-03
accepted_date: 2026-08-03
destination: accepted
human_approved: false
source_kind: pr_review_feedback
---

# Accepted Lesson — Treat user-editable names as unstable business-rule identifiers

## Context

NMT-107 manager eligibility used Executive department and CFO position names in multiple services.

## Problem

Duplicate literals can drift, and display names are mutable data rather than stable business identity.

## Root cause

Business-rule identity was coupled to user-editable names.

## Solution

Use one shared constant as the minimal patch; plan stable code/slug/ID semantics for a future schema-safe change.

## Verification

NMT-107 commit 8b9e53e3; focused BE 90/90, focused FE 4/4, full FE 202/202, solution build 0 errors/0 warnings, origin/dev baseline classification, CI SUCCESS, independent Arbiter APPROVE.

## Lesson

Centralization prevents code drift, not data drift; user-editable display names need explicit stability treatment.

## Prevention

Review any name-based business rule and require a stable identifier or an explicit documented compatibility trade-off plus rename tests.

## Correction

Centralize duplicated names immediately, and require stable codes or IDs for rules that must survive display-name changes.

## Rationale

Shared constants prevent service drift but do not prevent a user renaming Executive or CFO and silently changing eligibility behavior.

## Provenance

- Candidate: `2026-08-03-treat-user-editable-names-as-unstable-business-r-66f45e019cb7c45c.md`
- Ticket: NMT-107
- Project: Nexora-Management-System
- Approver: trminhphuc15042002
