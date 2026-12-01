#!/usr/bin/env bash
# Installs (or removes) in the user's crontab, on the server: the 8 o'clock routine and the periodic check
# (every 5 minutes) of the routines created from Telegram.
#   deploy/install-cron.sh            adds/updates the two lines
#   deploy/install-cron.sh remove     removes the two lines
# IMPORTANT: the time is the server's. Oracle starts in UTC: set the time zone with
#   sudo timedatectl set-timezone <Your/Timezone>      (you do it, it needs sudo)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MARK="# gregario-"
mkdir -p "$ROOT/.local/logs"

current="$(crontab -l 2>/dev/null || true)"
cleaned="$(printf '%s\n' "$current" | grep -v -- "$MARK" || true)"

if [ "${1:-}" = "remove" ]; then
  printf '%s\n' "$cleaned" | sed '/^$/d' | crontab -
  echo "Gregario lines removed."
  exit 0
fi

# shellcheck disable=SC2016  # intended: $HOME must stay written like this in the cron line and is expanded at run time
ENVPATH='PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"'
MORNING="0 8 * * * cd '$ROOT' && $ENVPATH '$ROOT/scripts/run-routine.sh' morning >> '$ROOT/.local/logs/cron-morning.log' 2>&1 ${MARK}morning"
TICK="*/5 * * * * cd '$ROOT' && $ENVPATH '$ROOT/scripts/scheduler.sh' >> '$ROOT/.local/logs/cron-tick.log' 2>&1 ${MARK}tick"
printf '%s\n%s\n%s\n' "$cleaned" "$MORNING" "$TICK" | sed '/^$/d' | crontab -

echo "Installed in the crontab:"
crontab -l | grep -- "$MARK"
tz="$(timedatectl show -p Timezone --value 2>/dev/null || date +%Z)"
echo "Server time zone: $tz   (current time: $(date '+%H:%M'))"
case "$tz" in
  UTC|Etc/UTC|GMT) echo "WARNING: the server is in UTC, so 8:00 is not 8:00 where you live. Set the time zone: sudo timedatectl set-timezone <Your/Timezone>" ;;
esac
echo "Try them right away: scripts/run-routine.sh morning --dry-run   and   scripts/gregario.sh status"
