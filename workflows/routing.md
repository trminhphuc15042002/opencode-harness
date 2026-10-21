# Routing Policy

```text
Brain effort  = ambiguity, architecture, risk, blast radius, rollback difficulty
Worker effort = implementation coupling, changed files, debugging and test burden
```

## Forge coordinator model

Forge is the only primary agent. It runs on `claude-code/claude-sonnet-5-5[1m] (medium)` and dispatches:
- **Planning + brainstorm**: `brainstorm-low` (`claude-code/claude-opus-5-5[1m]`, variant low) for easy tasks, `brainstorm` (variant medium) for medium-hard
- **Plan review**: `plan-review` (`claude-code/claude-opus-5-5[1m]`, variant high) — reviews moderate+ plans against the repo before human approval; `revise` goes back to brainstorm once, then to the human (Plan review gate in `agents/forge.md`)
- **Context**: `context-explorer` (`claude-code/claude-haiku-5-5`, variant high) — read-only, no coding
- **Docs**: `doc-writer` (`claude-code/claude-haiku-5-5`, variant high) — long-form documentation
- **Implementation**: `worker-low|medium|high` (`claude-code/claude-sonnet-5-5[1m]`, variant low/medium/high) — effort per subtask coupling, changed files, debugging/test burden
- **Review** (on-demand only, dispatch exactly one per task): `arbiter` (`claude-code/claude-opus-5-5[1m]`, variant medium) — independent verdict + evidence verification; `sentinel` (same model) — security review; `cross-review` — PR/MR range review; `ui-qa` — UI visual verification
- **UI/UX**: `ux-ui` (`claude-code/claude-opus-5-5[1m]`, variant medium) — design + implementation brief; implementation dispatched to `worker-*`; `ui-qa` — visual verification
- **Mechanical**: `agentgit` (`claude-code/claude-haiku-5-5`, variant low) — Git/docs/PR/worktree ops
- **Worker self-check**: worker runs tests/lint/typecheck/build and returns raw evidence; `arbiter` verifies it

Model and effort live in each agent's frontmatter (`E:\config_harmess\agents\*.md`); this page mirrors them. Escalate hard security/architecture decisions to `sentinel` or to human.

## Large task decomposition

Task/ticket too large → **decompose before spec**. `brainstorm` splits it into small subtasks (one brief/spec each) and plans/specs only **ONE subtask at a time**. Never write one long spec/plan for the whole task — a giant plan feeds the endless plan-edit loop and burns quota. Each subtask keeps its own spec + binary checklist.

## Brain effort vs Worker effort

Do not pair levels mechanically:

- `brainstorm` (medium) plan → `worker-low`: hard analysis, tiny patch.
- `brainstorm-low` plan → `worker-medium`: clear requirement, broad mechanical UI/test work.
- `brainstorm` plan → mixed workers: each subtask classified independently.

## Concurrency cap

Dispatch subagents **sequentially** by default. When independent work genuinely benefits from parallelism, run **at most 3 subagents at once** — never more, and never two of the same role in one turn. Rationale: concurrent subagent bursts raise the provider error rate. The main agent controls dispatch order; it never fires all review/planning agents together.

## Binary checklist + arbiter loop

Forge replaces numeric scoring with:
1. Binary acceptance checklist (concrete pass/fail criteria from brief)
2. Worker implements → runs verification (tests/lint/typecheck/build) → returns raw evidence
3. All pass → arbiter independent verdict (also verifies the evidence is real and covers acceptance)
4. Failures or arbiter `request changes` → feedback loop, max 3 iterations total; each re-review is a fresh arbiter session
5. Iteration 2 still failing → a fresh `brainstorm` session diagnoses the root cause from the brief, failing items, diff and raw logs; iteration 3 uses that diagnosis (worker only, never arbiter; a spec/scope change needs human approval first)
6. 3 iterations with failures → blocker, human decision

## Route notice

```text
Route - Difficulty: <trivial|standard|moderate|hard|critical>
Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>
Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

## AgentGit operations lane

`agentgit` (`claude-code/claude-haiku-5-5`, variant low) for low-risk mechanical operations: specifications, Markdown, task briefs, worktree/branch creation, Git/GitHub/PR preparation, reviewed ticket retrieval and evidence formatting. No architecture, no merge, no production changes, no self-approval.

## No fallback worker

Provider/worker failure is a reported blocker after one same-tier retry. No automatic or temporary fallback worker is configured or allowed; a worker/provider failure does not authorize another maker model or tier.
