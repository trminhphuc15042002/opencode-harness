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
