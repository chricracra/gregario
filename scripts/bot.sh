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
# Speed and consumption: model effort (low|medium|high|xhigh|max), default medium, and an optional model.
# They are changed in .env with GREGARIO_EFFORT and GREGARIO_MODEL (for example haiku for faster answers).
effort="$(read_env_var GREGARIO_EFFORT || true)"; effort="${effort:-medium}"
model="$(read_env_var GREGARIO_MODEL || true)"
case "$effort" in low|medium|high|xhigh|max) ;; *) echo "Invalid GREGARIO_EFFORT: $effort (low, medium, high, xhigh, max)" >&2; exit 1 ;; esac
extra=(--effort "$effort")
if [ -n "$model" ]; then
  [[ "$model" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Invalid GREGARIO_MODEL: $model" >&2; exit 1; }
  extra+=(--model "$model")
fi

exec claude --permission-mode manual "${extra[@]}" --channels plugin:telegram@claude-plugins-official
