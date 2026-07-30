# Routing Policy

```text
Brain effort  = ambiguity, architecture, risk, blast radius, rollback difficulty
Worker effort = implementation coupling, changed files, debugging and test burden
```

Every ticket starts with `sol-bootstrap` (requested minimal, currently effective low). Forge may keep Sol low or escalate Sol medium/high for brainstorm/spec/plan.

After approval, Forge selects Grok 4.5 low/medium/high per subtask. Do not pair levels mechanically:

- Sol high → Grok low: hard authorization decision, tiny patch.
- Sol low → Grok medium: clear requirement, broad mechanical UI/test work.
- Sol medium → mixed workers: each task classified independently.

## Luna operations lane

Use `gpt-5.6-luna` with low effort for durable low-risk operations: specifications, Markdown, task briefs, worktree/branch creation, Git/GitHub/PR preparation, reviewed ticket retrieval and evidence formatting. Luna must escalate architecture/security/production-code ambiguity to Forge/Sol. It cannot merge, deploy, mutate ticket state or self-approve.

Every dispatch states the selected effort and rationale.
