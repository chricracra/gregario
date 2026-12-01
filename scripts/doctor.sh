#!/usr/bin/env bash
# Diagnosi dell'installazione: dice cosa funziona e cosa sistemare (vedi scripts/doctor.py).
#   scripts/doctor.sh [--offline] [--quiet]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # PATH
exec python3 "$ROOT/scripts/doctor.py" "$@"
