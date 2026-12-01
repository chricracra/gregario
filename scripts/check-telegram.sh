#!/usr/bin/env bash
# Checks the Telegram bot without ever printing the token.
# It only shows: whether the token format is correct, whether Telegram accepts it, the bot's
# public username, whether there is a webhook and how many messages are waiting to be picked up.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

[ -f .env ] || { echo ".env is missing"; exit 1; }
token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
[ -n "$token" ] || { echo "TELEGRAM_BOT_TOKEN is empty or missing in .env"; exit 1; }

echo "Token length (after removing spaces and quotes): ${#token} characters"
if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  echo "INVALID FORMAT: a token is made of numbers, a colon and letters/numbers, with no spaces."
  [[ "$token" =~ [[:space:]] ]] && echo " - there are spaces inside the value"
  [[ "$token" == *:* ]] || echo " - the colon ':' is missing"
  LC_ALL=C grep -q '[^ -~]' <<<"$token" && echo " - there are strange (non-ASCII) characters: copy the token again from BotFather"
  exit 1
fi

call() {  # the token goes through stdin to curl, it does not appear in visible commands
  printf 'url = "https://api.telegram.org/bot%s/%s"\n' "$token" "$1" \
    | curl -s --max-time 15 --config - || echo '{"ok":false,"description":"network unreachable"}'
}

echo "--- getMe ---"
call getMe | python3 -I -c "
import sys, json
d = json.load(sys.stdin)
print('token accepted by Telegram:', d.get('ok'))
if d.get('ok'): print('bot username: @' + d['result']['username'])
else: print('error:', d.get('description'))"
echo "--- getWebhookInfo ---"
call getWebhookInfo | python3 -I -c "
import sys, json
d = json.load(sys.stdin)
r = d.get('result', {})
print('webhook set:', bool(r.get('url')))
print('messages waiting to be picked up:', r.get('pending_update_count'))
if r.get('last_error_message'): print('last Telegram error:', r['last_error_message'])"
