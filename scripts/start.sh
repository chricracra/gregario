#!/usr/bin/env bash
# Tiene Gregario attivo in background dentro una sessione tmux chiamata "gregario".
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION="gregario"

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux non è installato (brew install tmux)." >&2
  exit 1
fi

if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "La sessione '$SESSION' è già attiva."
else
  tmux new-session -d -s "$SESSION" -c "$ROOT" \
    "'$ROOT/scripts/bot.sh'; echo; echo 'Gregario si è fermato. Premi invio per chiudere.'; read -r"
  echo "Sessione '$SESSION' avviata."
fi

echo "Per vederla:   tmux attach -t $SESSION   (per staccarti: Ctrl-b poi d)"
echo "Per fermarla:  scripts/stop.sh"
