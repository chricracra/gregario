#!/usr/bin/env bash
# Single entry point for status, pause, routines, memory and skills (see scripts/gregario.py).
#   scripts/gregario.sh status | pause | resume | routines ... | memory ... | skill ...
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # PATH and ensure_local_dirs
ensure_local_dirs
exec python3 "$ROOT/scripts/gregario.py" "$@"
