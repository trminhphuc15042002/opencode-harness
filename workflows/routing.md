# Routing Policy

```text
Brain effort  = ambiguity, architecture, risk, blast radius, rollback difficulty
Worker effort = implementation coupling, changed files, debugging and test burden
```

Every ticket starts with `sol-bootstrap` (requested minimal, currently effective low). Forge may keep Sol low or escalate Sol medium/high for brainstorm/spec/plan.

After human approval, Forge selects Grok 4.5 low/medium/high per subtask. Do not pair levels mechanically:

- Sol high → Grok low: hard authorization decision, tiny patch.
- Sol low → Grok medium: clear requirement, broad mechanical UI/test work.
- Sol medium → mixed workers: each task is classified independently.

## Forge vs Matt — chọn agent theo task

Hai primary agent song song: **Forge** (pipeline ticketed, planner/maker tách rời) và **Matt** (workflow matt-pocock, một trajectory sở hữu trọn việc). Chọn theo tính chất việc:

| Tình huống | Chọn |
|---|---|
| Ticket Huly/Jira, cần worktree riêng, risk classification, planner/worker tách, multi-evaluator | **Forge** |
| Việc nhỏ–vừa tự quản: làm rõ idea → spec → tickets → implement → review trong 1 luồng, local markdown tickets | **Matt** |
| FE/UI design, shape, critique, audit, polish | **Matt** hoặc Forge — cả hai gọi skill `impeccable` khi cần |
| Mechanical docs/Git/PR prep lặp lại, dài hạn | **Luna Ops** (`ds/deepseek-v4-flash`) từ cả hai |

Cả hai chia sẻ cùng hạ tầng: brain `sol-*`, worker `grok-4.5-*`, review `arbiter`/`sentinel`/`testbench`, luna ops. Chi tiết contract matt: `agents/matt.md`.

## Route notice

Whenever Forge chooses a planner route or a worker route, it immediately emits exactly this concise shape, replacing placeholders with the actual selection:

```text
Route — Difficulty: <low|medium|high|critical>
Planner: gpt-5.6-sol / <low|medium|high>
Worker: grok-4.5 / <low|medium|high|not-dispatched>
```

The planner line is emitted during intake/planning. The worker line is emitted again immediately before every worker dispatch, with the selected subtask effort. Include a short rationale only when the choice is not obvious.

No automatic or temporary fallback worker is configured or allowed. A Grok/provider failure is reported as a blocker; it does not authorize another maker model.

## Luna operations lane

Use `gpt-5.6-luna` with low effort for durable low-risk operations: specifications, Markdown, task briefs, worktree/branch creation, Git/GitHub/PR preparation, reviewed ticket retrieval and evidence formatting. Luna must escalate architecture/security/production-code ambiguity to Forge/Sol. It cannot merge, deploy, mutate ticket state or self-approve.

Every dispatch states the selected effort and rationale.
