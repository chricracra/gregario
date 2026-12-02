#!/usr/bin/env bash
# Runs locally the same checks as the CI: syntax, shellcheck (if available) and automatic tests.
#   tests/run.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== 1/3 Script syntax"
for f in scripts/*.sh deploy/*.sh .githooks/pre-commit tests/run.sh; do bash -n "$f"; done
echo "ok"

echo "== 2/3 shellcheck"
SC="$(command -v shellcheck || true)"
[ -n "$SC" ] || { [ -x .local/pylibs/bin/shellcheck ] && SC=.local/pylibs/bin/shellcheck; }
if [ -n "$SC" ]; then
  # an `&&` chain would hide a failure from `set -e`: test it explicitly, like the CI does
  if "$SC" -x -P scripts scripts/*.sh deploy/*.sh .githooks/pre-commit tests/run.sh; then echo "ok"; else echo "shellcheck found problems (the CI fails on them too)"; exit 1; fi
else
  echo "shellcheck not found: skipping (install it with: python3 -m pip install --target .local/pylibs shellcheck-py)"
fi

echo "== 3/3 Automatic tests"
python3 -m unittest discover -s tests
