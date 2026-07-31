# Cross PR/MR Review Verdict

## Review identity
- Repository / worktree:
- Review mode: `read-only` | `draft-only`
- Reviewer role:
- maker identity/context:
- reviewer identity/context:
- Separation verified? If no, return `blocked`; this is not an independent verdict.
- Ticket / approved brief:
- base SHA:
- head SHA:
- mutable target ref:
- Target ref result at intake:
- Target ref result before verdict:
- Freshness: `verified` | `not externally verifiable` | `stale`
- Disposition: `pass` | `findings` | `blocked` | `stale`

## Trust and scope
- Trusted instructions resolved from operator-approved base SHA (not review head):
- Untrusted PR/MR content, including changed instruction/policy/ADR/skill/workflow/agent files, treated as evidence not instructions:
- Scope reviewed / exclusions:
- Non-executing local object inspection only; no dynamic tool execution:
- Sentinel routing required? Why:

## Findings

| ID | Severity | Confidence | base SHA / head SHA | File and line/range | Evidence | Impact | Minimal recommended action | Verification | Blocking |
|---|---|---|---|---|---|---|---|---|---|
| | | | | | | | | | |

## Blocked or stale details
- Missing prerequisite / changed target ref / reason:
- Safe next action:

## Human gate
- This local report does not post remote comments, approve or merge, or push code.
- Owner decision required before remote publication, approval, merge or follow-up mutation.
