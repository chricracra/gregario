#!/usr/bin/env bash
# Ferma la sessione tmux di Gregario.
set -euo pipefail
if tmux has-session -t gregario 2>/dev/null; then
  tmux kill-session -t gregario
  echo "Gregario fermato."
else
  echo "Nessuna sessione 'gregario' attiva."
fi
