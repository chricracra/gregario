#!/usr/bin/env bash
# Controlla il bot Telegram senza mai stampare il token.
# Mostra solo: se il formato del token è corretto, se Telegram lo accetta, lo username
# pubblico del bot, se c'è un webhook e quanti messaggi sono in attesa di essere ritirati.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

[ -f .env ] || { echo "Manca .env"; exit 1; }
token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
[ -n "$token" ] || { echo "TELEGRAM_BOT_TOKEN è vuoto o manca in .env"; exit 1; }

echo "Lunghezza del token (dopo aver tolto spazi e virgolette): ${#token} caratteri"
if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  echo "FORMATO NON VALIDO: un token è fatto di numeri, due punti e lettere/numeri, senza spazi."
  [[ "$token" =~ [[:space:]] ]] && echo " - ci sono spazi dentro il valore"
  [[ "$token" == *:* ]] || echo " - mancano i due punti ':'"
  LC_ALL=C grep -q '[^ -~]' <<<"$token" && echo " - ci sono caratteri strani (non ASCII): ricopia il token da BotFather"
  exit 1
fi

call() {  # il token passa da stdin a curl, non compare nei comandi visibili
  printf 'url = "https://api.telegram.org/bot%s/%s"\n' "$token" "$1" \
    | curl -s --max-time 15 --config - || echo '{"ok":false,"description":"rete non raggiungibile"}'
}

echo "--- getMe ---"
call getMe | python3 -I -c "
import sys, json
d = json.load(sys.stdin)
print('token accettato da Telegram:', d.get('ok'))
if d.get('ok'): print('username del bot: @' + d['result']['username'])
else: print('errore:', d.get('description'))"
echo "--- getWebhookInfo ---"
call getWebhookInfo | python3 -I -c "
import sys, json
d = json.load(sys.stdin)
r = d.get('result', {})
print('webhook impostato:', bool(r.get('url')))
print('messaggi in attesa di essere ritirati:', r.get('pending_update_count'))
if r.get('last_error_message'): print('ultimo errore Telegram:', r['last_error_message'])"
