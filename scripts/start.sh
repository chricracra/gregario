#!/usr/bin/env bash
# Keeps Gregario running in the background inside a tmux session called "gregario".
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SESSION="gregario"

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux is not installed (brew install tmux)." >&2
  exit 1
fi

if tmux has-session -t "$SESSION" 2>/dev/null; then
  echo "The session '$SESSION' is already running."
else
  tmux new-session -d -s "$SESSION" -c "$ROOT" \
    "'$ROOT/scripts/bot.sh'; echo; echo 'Gregario has stopped. Press enter to close.'; read -r"
  echo "Session '$SESSION' started."
fi

echo "To look at it:  tmux attach -t $SESSION   (to detach: Ctrl-b then d)"
echo "To stop it:     scripts/stop.sh"
