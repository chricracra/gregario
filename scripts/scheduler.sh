#!/usr/bin/env bash
# Periodic check (every 5 minutes, from launchd on Mac or cron on Linux): starts the routines that are due.
# Routines created from Telegram are just files in .local/routines/: this is the only process that runs them.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # PATH and ensure_local_dirs
ensure_local_dirs
exec python3 "$ROOT/scripts/gregario.py" tick
