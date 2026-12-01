#!/usr/bin/env bash
# Stops Gregario's tmux session.
set -euo pipefail
if tmux has-session -t gregario 2>/dev/null; then
  tmux kill-session -t gregario
  echo "Gregario stopped."
else
  echo "No 'gregario' session is running."
fi
