#!/usr/bin/env bash
# Lancia in locale gli stessi controlli della CI: sintassi, shellcheck (se disponibile) e test automatici.
#   tests/run.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== 1/3 Sintassi degli script"
for f in scripts/*.sh deploy/*.sh .githooks/pre-commit tests/run.sh; do bash -n "$f"; done
echo "ok"

echo "== 2/3 shellcheck"
SC="$(command -v shellcheck || true)"
[ -n "$SC" ] || { [ -x .local/pylibs/bin/shellcheck ] && SC=.local/pylibs/bin/shellcheck; }
if [ -n "$SC" ]; then
  "$SC" -x -P scripts scripts/*.sh deploy/*.sh .githooks/pre-commit tests/run.sh && echo "ok"
else
  echo "shellcheck non trovato: salto (installalo con: python3 -m pip install --target .local/pylibs shellcheck-py)"
fi

echo "== 3/3 Test automatici"
python3 -m unittest discover -s tests
