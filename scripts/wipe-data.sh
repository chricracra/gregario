#!/usr/bin/env bash
# Deletes the personal data that Gregario saved IN THIS FOLDER (.local/).
# Shows what it deletes and asks for confirmation. It does not delete anything outside the project:
# for that it prints the commands, you run them yourself (see the "Personal data" section of the README).
#   scripts/wipe-data.sh            deletes Telegram allowlist, transcripts, browser profile, output, saved logins (cookies), logs, state and routines, memory
#   scripts/wipe-data.sh --with-env also deletes .env (then revoke the token from @BotFather with /revoke)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WITH_ENV=0; [ "${1:-}" = "--with-env" ] && WITH_ENV=1

targets=(.local/telegram .local/transcripts .local/browser-profile .local/browser-output .local/browser-sessions .claude/agents/browser-session.md .local/logs .local/state .local/routines .local/memory.md .local/memoria.md)
[ "$WITH_ENV" -eq 1 ] && targets+=(.env)

echo "I am about to delete (if they exist):"
found=0
for t in "${targets[@]}"; do
  if [ -e "$t" ]; then echo "  - $ROOT/$t  ($(du -sh "$t" 2>/dev/null | cut -f1))"; found=1; fi
done
if [ "$found" -eq 0 ]; then echo "  (nothing to delete)"; exit 0; fi

if tmux has-session -t gregario 2>/dev/null; then
  echo
  echo "WARNING: the bot is running. Stop it first with scripts/stop.sh."
  exit 1
fi

echo
echo "By deleting .local/telegram you lose the allowlist: you will have to redo the pairing."
read -r -p 'To confirm type DELETE: ' answer
[ "$answer" = "DELETE" ] || { echo "Cancelled, I did not delete anything."; exit 1; }

for t in "${targets[@]}"; do
  [ -e "$t" ] && rm -rf -- "$t" && echo "deleted: $t"
done

cat <<'EOT'

These stay OUTSIDE this folder (delete them yourself if you want, see README):
  ~/.claude/projects/<project-folder>/               transcripts of the bot's sessions (they contain the chats)
  ~/Library/Caches/claude-cli-nodejs/<project>/      debug logs of the MCP servers
  ~/Library/Caches/ms-playwright/b/                  small browser log files (paths only)
  ~/Library/LaunchAgents/com.gregario.morning.plist  the 8 o'clock routine (scripts/install-launchd.sh uninstall)
  Telegram: the chat with the bot (delete it from the app) and the token (@BotFather, /revoke)

On Linux (server) the same things are elsewhere: ~/.claude/projects/..., cache under ~/.cache/ (claude* and ms-playwright* folders),
login in ~/.claude/.credentials.json, routines with deploy/install-cron.sh remove and deploy/install-systemd.sh remove.
EOT
