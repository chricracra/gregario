#!/usr/bin/env bash
# Starts Gregario in the foreground (Claude Code + Telegram channel).
# - reads ONLY TELEGRAM_BOT_TOKEN from the .env file (the token never goes through chat)
# - moves the plugin state (allowlist, inbox) to .local/telegram/
# Use it directly the first time to approve the trust prompts;
# then use scripts/start.sh to keep it running inside tmux.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

# A bot restarted from inside another Claude Code session (the /new command, the scheduler) inherits that session's variables
# and would take itself for a child session: it would then NOT start the Telegram plugin and stay deaf. Start from a clean state.
for name in $(compgen -e); do
  case "$name" in CLAUDECODE|CLAUDE_CODE_*|CLAUDE_PID|CLAUDE_EFFORT|GREGARIO_BOT) unset "$name" ;; esac
done

# Only the normal Claude Code login (personal account): discards API keys and long-lived tokens,
# so the API is never billed by mistake and no login token ends up in the environment.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
ensure_local_dirs

if [ ! -f .env ]; then
  echo "The .env file is missing: copy .env.example to .env and enter the bot token." >&2
  exit 1
fi

# Warning (I do not modify your file): .env should be readable only by you
# shellcheck disable=SC2012  # fixed file name: ls -l is the portable way (macOS and Linux) to read permissions
if [ "$(ls -l .env | cut -c5-10)" != "------" ]; then
  echo "Advice: run 'chmod 600 .env' (right now other users of this computer might be able to read it)." >&2
fi

token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"

if [ -z "$token" ]; then
  echo "TELEGRAM_BOT_TOKEN is empty or missing in .env" >&2
  exit 1
fi
if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  echo "The value of TELEGRAM_BOT_TOKEN does not have the format of a Telegram token (numbers:letters)." >&2
  echo "Check .env: no spaces inside the value, no extra text. Run scripts/check-telegram.sh." >&2
  exit 1
fi

export TELEGRAM_BOT_TOKEN="$token"
export TELEGRAM_STATE_DIR="$ROOT/.local/telegram"
mkdir -p "$TELEGRAM_STATE_DIR"
chmod 700 "$ROOT/.local" "$TELEGRAM_STATE_DIR"

# --permission-mode manual: every action that needs a permission is asked of you
# (in the terminal or, for Bash/Write/Edit, also on Telegram). Never bypass, never "auto".
# Effort, model and which settings are read: see build_bot_flags in scripts/lib-env.sh (GREGARIO_* variables in .env).
build_bot_flags || exit 1
export GREGARIO_BOT=1                                             # the hooks only count activity of this session
"$ROOT/scripts/gregario.sh" activity reset >/dev/null 2>&1 || true   # a fresh start: nothing to reset until someone writes

# Keep the Mac awake while the bot runs: an idle Mac goes to sleep and then neither the bot nor the routines work. `caffeinate -i` stops only idle sleep
# (the screen can still turn off; on a laptop the lid must stay open or an external display be connected, and plugging in the power is wise).
# macOS only: where there is no `caffeinate` nothing changes. To turn it off: GREGARIO_NO_CAFFEINATE=1 in .env.
no_caffeinate="${GREGARIO_NO_CAFFEINATE:-$(read_env_var GREGARIO_NO_CAFFEINATE || true)}"
if [ -z "$no_caffeinate" ] && command -v caffeinate >/dev/null 2>&1; then
  exec caffeinate -i claude "${BOT_FLAGS[@]}" --channels plugin:telegram@claude-plugins-official
fi
exec claude "${BOT_FLAGS[@]}" --channels plugin:telegram@claude-plugins-official
