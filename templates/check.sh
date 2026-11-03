#!/usr/bin/env bash
# Per-repo single verify command: `bash scripts/check.sh <baseline-sha>`.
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
