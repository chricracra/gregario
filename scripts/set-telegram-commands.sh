#!/usr/bin/env bash
# Registra su Telegram il menu dei comandi del bot (compaiono quando scrivi "/").
# Usa il token del .env (mai stampato). Si può rilanciare quando vuoi: sostituisce l'elenco.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
[[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || { echo "TELEGRAM_BOT_TOKEN mancante o non valido in .env" >&2; exit 1; }

commands='[{"command":"stato","description":"Cosa sta facendo, ultime routine ed errori"},{"command":"pausa","description":"Sospende tutte le routine"},{"command":"riprendi","description":"Riattiva le routine"}]'

resp="$(printf 'url = "https://api.telegram.org/bot%s/setMyCommands"\n' "$token" \
  | curl -s --max-time 20 --config - --data-urlencode "commands=$commands" || true)"
python3 -I -c '
import sys, json
try: d = json.loads(sys.stdin.read() or "{}")
except Exception: d = {}
if d.get("ok"): print("Menu dei comandi aggiornato su Telegram."); sys.exit(0)
print("Errore di Telegram: " + str(d.get("description", "nessuna risposta")), file=sys.stderr); sys.exit(1)' <<<"$resp"
