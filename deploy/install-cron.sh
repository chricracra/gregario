#!/usr/bin/env bash
# Installa (o rimuove) nel crontab dell'utente, sul server: la routine delle 8 e il controllo periodico
# (ogni 5 minuti) delle routine create da Telegram.
#   deploy/install-cron.sh            aggiunge/aggiorna le due righe
#   deploy/install-cron.sh remove     toglie le due righe
# IMPORTANTE: l'ora è quella del server. Oracle parte in UTC: imposta il fuso con
#   sudo timedatectl set-timezone Europe/Rome      (lo fai tu, serve sudo)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MARK="# gregario-"
mkdir -p "$ROOT/.local/logs"

current="$(crontab -l 2>/dev/null || true)"
cleaned="$(printf '%s\n' "$current" | grep -v -- "$MARK" || true)"

if [ "${1:-}" = "remove" ]; then
  printf '%s\n' "$cleaned" | sed '/^$/d' | crontab -
  echo "Righe di Gregario rimosse."
  exit 0
fi

# shellcheck disable=SC2016  # voluto: $HOME deve restare scritto così nella riga di cron e si espande al momento dell'esecuzione
ENVPATH='PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"'
MORNING="0 8 * * * cd '$ROOT' && $ENVPATH '$ROOT/scripts/run-routine.sh' morning >> '$ROOT/.local/logs/cron-morning.log' 2>&1 ${MARK}morning"
TICK="*/5 * * * * cd '$ROOT' && $ENVPATH '$ROOT/scripts/scheduler.sh' >> '$ROOT/.local/logs/cron-tick.log' 2>&1 ${MARK}tick"
printf '%s\n%s\n%s\n' "$cleaned" "$MORNING" "$TICK" | sed '/^$/d' | crontab -

echo "Installato nel crontab:"
crontab -l | grep -- "$MARK"
tz="$(timedatectl show -p Timezone --value 2>/dev/null || date +%Z)"
echo "Fuso orario del server: $tz   (ora attuale: $(date '+%H:%M'))"
case "$tz" in
  UTC|Etc/UTC|GMT) echo "ATTENZIONE: il server è in UTC, quindi le 8:00 non sono le 8 in Italia. Imposta il fuso: sudo timedatectl set-timezone Europe/Rome" ;;
esac
echo "Provale subito: scripts/run-routine.sh morning --dry-run   e   scripts/gregario.sh status"
