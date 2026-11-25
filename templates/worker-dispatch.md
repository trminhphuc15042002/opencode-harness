# Worker Dispatch — <subtask>

- Worktree: <absolute path> (paste `E:/config_harmess/templates/worker-preamble.md` at the top of the brief)
- Allowed paths / exclusions:
- Approved goal:
- Worker: worker-low | worker-medium | worker-high (`claude-agent/sonnet`)
- Effort + rationale:
- Acceptance criteria:
- Verification (worker runs this itself; arbiter reads the recorded `.forge/checks.md`): `python E:/config_harmess/tools/verify.py --repo <worktree> <baseline>` (default; else explicit commands)
- Stop conditions:
- Design references (UI work from a ux-ui brief; copy its `## Worker references` verbatim, else omit):

Return changed paths, verification commands/results, raw failure reference, risks/blockers and request evaluator/reviewer. Never declare final done — self-check is not certification.
