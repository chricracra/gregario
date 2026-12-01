#!/usr/bin/env bash
# Fa ripartire Gregario da solo dopo un riavvio del server (servizio systemd dell'utente, senza sudo).
#   deploy/install-systemd.sh            installa e avvia
#   deploy/install-systemd.sh remove     disattiva e rimuove
# Prima di usarlo: fai il primo avvio a mano con scripts/bot.sh, per approvare le finestre di fiducia
# e di consenso MCP: NON vengono inoltrate su Telegram e il servizio resterebbe fermo lì.
# Per far partire il servizio anche senza login SSH serve (una volta, con sudo, lo lanci tu):
#   sudo loginctl enable-linger "$USER"
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/gregario.service"

command -v systemctl >/dev/null || { echo "systemctl non trovato: serve Linux con systemd." >&2; exit 1; }

if [ "${1:-}" = "remove" ]; then
  systemctl --user disable --now gregario.service 2>/dev/null || true
  rm -f "$UNIT"; systemctl --user daemon-reload
  echo "Servizio rimosso."
  exit 0
fi

mkdir -p "$UNIT_DIR"
ROOT="$ROOT" UNIT="$UNIT" python3 -I -c '
import os
root = os.environ["ROOT"]
t = open(root + "/deploy/gregario.service.template", encoding="utf-8").read()
open(os.environ["UNIT"], "w", encoding="utf-8").write(t.replace("__ROOT__", root))'
systemctl --user daemon-reload
systemctl --user enable --now gregario.service
systemctl --user --no-pager status gregario.service | head -6 || true
echo
echo "Controlla che l'avvio dopo il riavvio funzioni: loginctl show-user \"\$USER\" | grep Linger  (deve dire Linger=yes)"
