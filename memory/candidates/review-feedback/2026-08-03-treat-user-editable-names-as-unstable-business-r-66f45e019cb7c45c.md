---
fingerprint: 66f45e019cb7c45c
status: candidate
type: review_feedback
ticket: NMT-107
project: Nexora-Management-System
pr_url: "https://github.com/Nexora-Technology/Nexora-Management-System/pull/189"
reviewer: nexoratechno; independent Arbiter
date: 2026-08-03
classification: reusable_correction
scope: project
title: Treat user-editable names as unstable business-rule identifiers
proposed_target: project_rule
owner: Nexora backend maintainers
expiry: 2027-02-03
branch: feature/nmt-107-manager-field-business-rule
worktree: "E:/Nexora_system/Nexora-Management-System/.worktrees/feature-nmt-107-manager-field-business-rule"
domain: business-rules
tags: ["review", "business-rules", "constants", "data-model", "hrms"]
source_kind: pr_review_feedback
created_date: 2026-08-03
---

# Lesson Candidate — Treat user-editable names as unstable business-rule identifiers

## Context

NMT-107 manager eligibility used Executive department and CFO position names in multiple services.

## Problem

Duplicate literals can drift, and display names are mutable data rather than stable business identity.

## Root cause

Business-rule identity was coupled to user-editable names.

## Solution

Use one shared constant as the minimal patch; plan stable code/slug/ID semantics for a future schema-safe change.

## Verification

NMT-107 commit 8b9e53e3 added ManagerRelationshipNames shared by EmployeeService and ManagerRelationshipGuard; focused BE 90/90; Arbiter APPROVE; stable identifier migration explicitly deferred.

## Lesson

Centralization prevents code drift, not data drift; user-editable display names need explicit stability treatment.

## Prevention

Review any name-based business rule and require a stable identifier or an explicit documented compatibility trade-off plus rename tests.

## Correction

Centralize duplicated names immediately, and require stable codes or IDs for rules that must survive display-name changes.

## Rationale

Shared constants prevent service drift but do not prevent a user renaming Executive or CFO and silently changing eligibility behavior.

## Fix evidence

NMT-107 commit 8b9e53e3 added ManagerRelationshipNames shared by EmployeeService and ManagerRelationshipGuard; focused BE 90/90; Arbiter APPROVE; stable identifier migration explicitly deferred.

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
