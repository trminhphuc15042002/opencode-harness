---
name: codebase-harden-audit
description: Use when asked to audit a repository (or one subsystem of it) for what lets coding agents introduce mistakes, "bọc giáp codebase", or which checks to add instead of more prose rules. Read-only, evidence-based, capped at 8-12 ranked items.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  tags: [audit, guardrails, static-analysis, testing, agent-instructions, read-only]
---

# Codebase harden audit

Find what makes it easy for a coding agent to break this codebase, and which check (type, lint rule, test, hook, CI gate) would stop it. Measure first, then recommend. Nothing is changed until anh Phúc approves items.

Adapted from a community audit prompt: a layered frame (codebase and types, static analysis, testing, runtime, feedback loop and CI, rules and prompts) plus a git-history pass.

## Inputs

- **Repo**: absolute path. **Scope**: whole repo by default; narrow it when asked ("only billing", `src/payments/`). Name the scope in the report.
- Optional: the ticket or incident that triggered the audit.

## Boundaries (hard)

- **Read-only.** Do not edit, format, install, migrate, commit or push. The only file you write is the report: `<repo>/.forge/harden-audit.md`. One exception, so the report never shows up as a change: when `git check-ignore -q .forge/x` fails, append `.forge/` to the local, untracked file printed by `git rev-parse --git-path info/exclude`. Nothing else is written.
- Stay inside the repo. Never read files under the home directory: `~/.agentkit/config.yaml` (may hold credentials), `~/.claude*`, `~/.config/*`, `~/.ssh`. Never read `.env` or secret files: inspect `.env.example`, or `ak secrets list` metadata only.
- Vendor-managed, out of scope: `.agentkit/adapters/`, kit-managed `ak-*` skills and AgentKit agents (local or global), `node_modules/`, generated code. Do not audit them or propose edits to them.
- Commands you may run: the project's own typecheck, lint and fast unit tests, read-only git. Run each heavy one through `ak host gate -- <cmd>` so it waits out a saturated disk. Never: e2e against shared or production environments, migrations, `install`, deploy, anything that writes outside the repo's build/cache dirs.

## Step 1: Gather evidence

1. **Recall.** `python E:/config_harmess/tools/recall.py --repo <repo> --rules "recurring bugs, review findings, fragile areas"`. Past lessons are evidence for area 8.
2. **Shape.** Layout, languages, package manager, tool configs (tsconfig, eslint/biome, ruff/mypy, go vet...), CI workflows (`.github/workflows`, `.gitlab-ci.yml`), git hooks (husky, lefthook, pre-commit), and the project-owned agent config committed in the repo: `.agentkit/config.yaml` (assertions, hooks), root and subfolder `AGENTS.md` / `CLAUDE.md`, custom non-`ak-*` skills. For code shape and blast radius use codegraph (`codegraph_explore` with `projectPath`); when the repo has no `.codegraph/`, use rg/glob.
3. **Measure.** Run the existing typecheck, lint and fast test commands as the repo defines them (package.json scripts, Makefile, CI steps). Record for each: exact command, wall time, exit code, number of error lines, and whether the output is concise enough for an agent to fix the problem from it. A command that needs a service you cannot start: record "not run" and why.
4. **History.** Over the last 6 months (or the whole history if shorter). Run these in Bash; the pipes need `sort`/`uniq`:
   - fix/revert/hotfix commits: `git log --since="6 months ago" --oneline -i -E --grep "fix|revert|hotfix|bug"`
   - high-churn files: `git log --since="6 months ago" --name-only --format= | sort | uniq -c | sort -rn | head -20`
   - files that appear in several fix commits.
   Tie each to a real failure, not a guess.
5. **What already works.** List the existing checks and gates, so no item recommends a tool or check that is already there.

Split steps 2-4 across read-only `explore` subagents (git history, CI and tests, agent instructions) only after `ak host status` reads `go` or `throttle`. On `hold`, `clean` or `unknown`, run them one after another.

## Step 2: Evaluate 8 areas

For an area whose cost is not justified by this codebase's size or risk, write **"Not warranted"** with a one-line reason. Do not invent work to fill an area.

1. **Codebase shape.** Unclear module boundaries, weak or leaky types (illegal states still representable), duplicate patterns, dead code, legacy APIs an agent may copy.
2. **Static analysis.** Architecture rules, import boundaries, unused exports, conventions enforced only by review or prose that could become a check with an actionable error message.
3. **Testing.** Critical behavior without integration or e2e coverage; unit tests that give false confidence through heavy mocking; places where snapshot, contract, property-based, differential or mutation testing would pay off.
4. **Formal verification.** Only for high-risk state machines, concurrency, permissions, or financial/ledger invariants: where TLA+, Z3 or explicit contracts are justified. Otherwise "Not warranted".
5. **Runtime correctness.** Missing boundary validation, assertions and invariants, deterministic simulation for time/network/retry logic, gaps in observability, feature flags, canary rollout.
6. **Feedback loops.** Measured local check speed, CI gates, build reproducibility, worktree isolation, guardrails missing from repo or CI ("works on my machine"), and whether tool output is short enough to self-correct without burning context.
7. **Agent instructions.** Project-owned rules, skills and prompts in this repo only. List:
   - instructions to move out of prose, as (a) a type, lint rule or test (preferred), or (b) a committed `.agentkit/config.yaml` assertion/hook or a subfolder context file;
   - stale or conflicting instructions that contradict the current code;
   - the small core that really needs model judgment, with a minimal eval idea to check it works.
8. **Historical failures.** Tie the bugs, regressions and high-churn files from step 1.4 (and Hindsight lessons) to the check above that would have prevented each.

## Output

Write the report in Vietnamese to `.forge/harden-audit.md` and summarize it in chat. Keep code, commands and paths verbatim.

- **Baseline & what already works**: 5-8 bullets (stack, measured check timings, existing strengths).
- **Top recommendations**: 8-12 items in total, ranked by reliability gain, token efficiency and engineering effort. Each item:
  - Evidence: exact `file:line`, commit hash, or command output
  - Problem it prevents (especially for coding agents)
  - Tool or technique
  - Effort: `< 1h`, `half-day`, `1-2d`, `> 2d`
  - Verification: the exact command or check that proves the improvement
- **Roadmap**: (1) Quick wins `< 1h`, (2) High-leverage foundations `1-2d`, (3) Defer / only if scaling. Tag each item with the AgentKit skill that would carry it out after approval (`ak-test`, `ak-docs`, `ak-folder-context`, `ak-security`, `ak-plan` → `ak-cook`).
- **Not warranted**: the areas you skipped, one line each.

Stop there. Anh Phúc picks the items; each picked item becomes a ticket or goes through `ak-plan` → `ak-cook` as a normal change.
