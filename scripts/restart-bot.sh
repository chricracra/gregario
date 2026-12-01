#!/usr/bin/env bash
# Restarts the bot's tmux session: the new session starts with an EMPTY conversation (memory, skills, routines and
# subagents are files, so they stay). Started detached by `scripts/gregario.sh new` (the /new command) and by the
# scheduler (silence for 30 minutes, nightly at 04:00): it must survive the end of the session it kills.
#   scripts/restart-bot.sh [seconds-to-wait-first]
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"
ensure_local_dirs

DELAY="${1:-0}"
[[ "$DELAY" =~ ^[0-9]+$ ]] || DELAY=0
LOG="$ROOT/.local/logs/restart.log"
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"; }

log "restart requested (waiting ${DELAY}s so the last reply can go out)"
sleep "$DELAY"
"$ROOT/scripts/stop.sh" >> "$LOG" 2>&1
sleep "${GREGARIO_RESTART_PAUSE:-2}"          # (the two variables are only for the tests)
"$ROOT/scripts/start.sh" >> "$LOG" 2>&1
sleep "${GREGARIO_RESTART_SETTLE:-8}"
if tmux has-session -t gregario 2>/dev/null; then log "bot is running again"; else log "ERROR: the bot did not start again (run scripts/start.sh)"; exit 1; fi
