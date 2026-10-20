# Routing Policy

```text
Brain effort  = ambiguity, architecture, risk, blast radius, rollback difficulty
Worker effort = implementation coupling, changed files, debugging and test burden
```

## Forge coordinator model

Forge runs on `9router/cc/claude-sonnet-5-5 (medium)` as coordinator. It dispatches:
- **Planning + brainstorm**: `brainstorm-low` (`9router/cc/claude-opus-5-5 (low)`) for easy tasks, `brainstorm` (`9router/cc/claude-opus-5-5 (medium)`) for medium-hard
- **Context**: `context-explorer` (`9router/cc/claude-haiku-5-5 (high)`) — read-only, no coding
- **Docs**: `doc-writer` (`9router/cc/claude-haiku-5-5 (high)`) — long-form documentation
- **Implementation**: `worker-low|medium|high` (`claude-code/claude-sonnet-5-5`, variant low/medium/high) — effort per subtask coupling, changed files, debugging/test burden
- **Review** (on-demand only, dispatch exactly one per task): `arbiter` (`9router/cc/claude-opus-5-5 (medium)`) — independent verdict + evidence verification; `sentinel` (`9router/cc/claude-opus-5-5 (medium)`) — security review; `cross-review` — PR/MR range review; `ui-qa` — UI visual verification
- **UI/UX**: `ux-ui` (`9router/cc/claude-opus-5-5 (medium)`) — design + implementation brief; implementation dispatched to `worker-*`; `ui-qa` — visual verification
- **Mechanical**: `agentgit` (`9router/ds/deepseek-flash`, DeepSeek V4.1 Flash) — Git/docs/PR/worktree ops
- **Worker self-check**: worker runs tests/lint/typecheck/build and returns raw evidence; `arbiter` verifies it

`brain-sol*` is removed. Planning is `brainstorm-low` / `brainstorm`. Escalate hard security/architecture decisions to `sentinel` or to human.

## Large task decomposition

Task/ticket too large → **decompose before spec**. `brainstorm` splits it into small subtasks (one brief/spec each) and plans/specs only **ONE subtask at a time**. Never write one long spec/plan for the whole task — a giant plan feeds the endless plan-edit loop and burns quota. Each subtask keeps its own spec + binary checklist.

## Brain effort vs Worker effort

Do not pair levels mechanically:

- Opus medium plan → Grok low: hard analysis, tiny patch.
- Opus low plan → Grok medium: clear requirement, broad mechanical UI/test work.
- Opus medium plan → mixed workers: each task classified independently.

## Concurrency cap

Dispatch subagents **sequentially** by default. When independent work genuinely benefits from parallelism, run **at most 3 subagents at once** — never more. Rationale: concurrent subagent bursts raise the 9router error rate. The main agent controls dispatch order; it never fires all review/planning agents together.

## Binary checklist + arbiter loop

Forge replaces numeric scoring with:
1. Binary acceptance checklist (concrete pass/fail criteria from brief)
2. Worker implements → runs verification (tests/lint/typecheck/build) → returns raw evidence
3. All pass → arbiter independent verdict (also verifies the evidence is real and covers acceptance)
4. Failures → feedback loop, max 3 iterations
5. 3 iterations with failures → blocker, human decision

## Route notice

```text
Route - Difficulty: <trivial|standard|moderate|hard|critical>
Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)>
Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

## Forge vs Matt

| Situation | Choose |
|---|---|
| Ticket Huly/Jira, worktree, risk classification, planner/worker separated, multi-evaluator | **Forge** |
| Small-medium self-managed: idea → spec → tickets → implement → review in one flow, local markdown tickets | **Matt** |
| FE/UI design, styling, components | **Forge** dispatches `ux-ui`; **Matt** does inline |
| Mechanical docs/Git/PR prep | **AgentGit** (`9router/ds/deepseek-flash`) from both |

Both share infrastructure: worker `claude-sonnet-5-5` (worker-low/medium/high = low/medium/high), review `arbiter`/`sentinel`, `cross-review`, `ui-qa`, `agentgit`. Arbiter covers deep review and evidence verification.

## AgentGit operations lane

`agentgit` (`9router/ds/deepseek-flash`) for low-risk mechanical operations: specifications, Markdown, task briefs, worktree/branch creation, Git/GitHub/PR preparation, reviewed ticket retrieval and evidence formatting. No architecture, no merge, no production changes, no self-approval.

## No fallback worker

Provider/worker failure is a reported blocker. No automatic or temporary fallback worker is configured or allowed. A Grok/provider failure is reported as a blocker; it does not authorize another maker model.
