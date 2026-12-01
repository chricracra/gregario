#!/usr/bin/env bash
# Controllo periodico (ogni 5 minuti, da launchd su Mac o da cron su Linux): fa partire le routine in scadenza.
# Le routine create da Telegram sono solo file in .local/routines/: questo è l'unico processo che le esegue.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # PATH e ensure_local_dirs
ensure_local_dirs
exec python3 "$ROOT/scripts/gregario.py" tick
