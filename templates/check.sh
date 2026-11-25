#!/usr/bin/env bash
# Single verify command of one project, run by `tools/verify.py` as `bash <check> <baseline-sha>`: put it in the
# harness as `checks/<project>.sh` (a branch cannot edit it), or in the repo as `scripts/check.sh`.
# Project quirks live here, not in briefs: call tools directly (e.g. `npx tsc`,
# not wrapper scripts), work around no-pty limits, retry flaky builds once.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

echo "== lint"
# TODO: e.g. npx eslint .

echo "== typecheck"
# TODO: e.g. npx tsc --noEmit

echo "== test"
# TODO: e.g. npx vitest run

echo "== diff-check"
git diff --check "${1:-HEAD}"

echo "CHECK OK"
