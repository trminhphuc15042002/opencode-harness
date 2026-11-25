# Testing — Right Test, Right Layer, Right Time

Workers self-check focused deterministic evidence; Arbiter verifies it. TestBench retired.

The goal is not to run fewer tests. The goal is to run the right tests, at the right layer, at the right time — with control. Test behavior the application actually owns; do not spend quota verifying framework or vendor behavior.

## Verification ladder (short-circuit, not a pipeline)

Each rung is a gate with its own trigger. Reach a rung, hold, then stop — do not climb higher just to "complete the set".

| Rung | Trigger | Stop condition |
|---|---|---|
| 1. Lint / typecheck | Always — the cheapest gate | Blocks cheap errors first; a change that is not lint/type-clean does not get test runs |
| 2. Diff-scoped test | Always (when the change has testable behavior) — the smallest test related to the change | No behavior changed → record `not-applicable`, do not invent a test |
| 3. Integration | Only when the change crosses a module/boundary (DB, API, cross-service, shared contract) | No boundary crossed → stop here |
| 4. Full suite | Once per review round, by `tools/verify.py` on the commit under review (recorded in `.forge/checks.md`), and again when that commit changes | Never while still editing; a reviewer reads the record instead of repeating it |
| E2E / race / load / stress | Opt-in, intentional, with the stated reason | Never default |

Run sequentially by default.

## Evidence rules

- Logs are evidence. Read the log before re-running; a failure means find and fix the root cause, not re-run the same command.
- Never retry failures blindly.
- Record what actually ran and its result (exact command + pass/fail counts) so a reviewer can verify coverage. A green CI check is only valid for the tests the workflow actually selected.
- Never weaken tests just to make CI green.

## Quota is a resource

Quota is finite. Every run, every re-run spends it. Short-circuit by design; a re-run must be justified by a root cause, not by hope.

## Anti-patterns

| Avoid | Why |
|---|---|
| Full suite on every change | Quota drains per change; the full suite runs once per review round, on the finished commit |
| Blind retry | Re-runs the same failure and burns quota |
| Re-running without reading the log | The log is the evidence; read first, then re-run once with a root cause |
| Treating quota as unlimited | The short-circuit gates keep runs minimal |
