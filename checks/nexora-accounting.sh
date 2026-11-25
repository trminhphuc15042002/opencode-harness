#!/usr/bin/env bash
# Checks of nexora-accounting, run by tools/verify.py from the ticket worktree: bash <this> <baseline sha>.
# Same four commands as the repo's CI (lint, typecheck, test, build), one at a time: the test run times out
# when anything heavy runs beside it. Playwright e2e stays in CI.
set -euo pipefail
export CI=true NEXT_TELEMETRY_DISABLED=1 COREPACK_ENABLE_DOWNLOAD_PROMPT=0

# The pnpm shim on this machine can be a broken placeholder; package scripts call `pnpm` again, so fix PATH.
if ! pnpm --version >/dev/null 2>&1; then
  version="$(sed -n 's/.*"packageManager": *"pnpm@\([0-9.]*\).*/\1/p' package.json)"
  tool="$(cygpath -u "${LOCALAPPDATA:-}" 2>/dev/null || true)/pnpm/.tools/pnpm/$version/node_modules/@pnpm/exe.win32-x64"
  [ -x "$tool/pnpm.exe" ] || { echo "no working pnpm $version (looked in $tool)"; exit 1; }
  export PATH="$tool:$PATH"
fi
echo "== pnpm $(pnpm --version), node $(node --version)"

echo "== install"
pnpm install --frozen-lockfile --prefer-offline
echo "== lint"
pnpm lint
echo "== typecheck"
pnpm typecheck
echo "== test"
pnpm test
echo "== build"
pnpm build
echo "== diff-check"
git diff --check "$1" HEAD
echo "CHECK OK"
