#!/usr/bin/env bash
# Registers on Telegram the bot's command menu (it appears when you type "/").
# Uses the token from .env (never printed). You can re-run it whenever you like: it replaces the list.
# The bot also understands the Italian names /stato, /pausa and /riprendi (see CLAUDE.md).
# NOT /status: the Telegram plugin answers /start, /help and /status by itself ("Paired as ...") and never passes them to the bot.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
[[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]] || { echo "TELEGRAM_BOT_TOKEN missing or invalid in .env" >&2; exit 1; }

commands='[{"command":"info","description":"What it is doing, latest routines and errors"},{"command":"pause","description":"Suspend all routines"},{"command":"resume","description":"Re-enable the routines"},{"command":"new","description":"New conversation (forgets this chat, keeps memory)"}]'

resp="$(printf 'url = "https://api.telegram.org/bot%s/setMyCommands"\n' "$token" \
  | curl -s --max-time 20 --config - --data-urlencode "commands=$commands" || true)"
python3 -I -c '
import sys, json
try: d = json.loads(sys.stdin.read() or "{}")
except Exception: d = {}
if d.get("ok"): print("Command menu updated on Telegram."); sys.exit(0)
print("Telegram error: " + str(d.get("description", "no response")), file=sys.stderr); sys.exit(1)' <<<"$resp"
