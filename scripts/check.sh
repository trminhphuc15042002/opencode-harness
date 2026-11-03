#!/usr/bin/env bash
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
echo "== validate-harness"
${PYTHON:-python} tools/validate-harness.py
echo "== unittest"
${PYTHON:-python} -m unittest discover -s tests
echo "== diff-check"
git diff --check "${1:-HEAD}"
echo "CHECK OK"
