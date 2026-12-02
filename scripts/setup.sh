#!/usr/bin/env bash
# Guided installation of Gregario. It can be re-run: it skips what is already done.
#   scripts/setup.sh [--yes] [--dry-run] [--skip-browser] [--skip-plugin] [--skip-voice] [--check]
#
#   --check          diagnosis only (like scripts/doctor.sh)
#   --dry-run        shows what it would do, without doing anything
#   --yes            answers yes to the questions (you still have to enter the bot token yourself)
#   --skip-browser   does not install Playwright and Chromium     --skip-plugin  does not install the Telegram plugin
#   --skip-voice     does not offer voice transcription
#
# It NEVER uses sudo: if needed, it tells you the command and you run it. The Telegram token is typed hidden
# and goes only into the .env file (mode 600): it does not go through chat or visible commands.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

YES=0; DRY=0; SKIP_BROWSER=0; SKIP_PLUGIN=0; SKIP_VOICE=0; CHECK=0
for arg in "$@"; do
  case "$arg" in
    --yes) YES=1 ;;
    --dry-run) DRY=1 ;;
    --skip-browser) SKIP_BROWSER=1 ;;
    --skip-plugin) SKIP_PLUGIN=1 ;;
    --skip-voice) SKIP_VOICE=1 ;;
    --check) CHECK=1 ;;
    -h|--help) sed -n '2,13p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "Unrecognized option: $arg (see scripts/setup.sh --help)" >&2; exit 2 ;;
  esac
done

[ "$CHECK" -eq 0 ] || exec "$ROOT/scripts/doctor.sh"

say() { printf '\n== %s\n' "$*"; }
act() {   # runs the command, or (--dry-run) only shows it
  if [ "$DRY" -eq 1 ]; then printf '[dry run] would run: %s\n' "$*"; return 0; fi
  "$@"
}
ask() {   # ask "question": returns 0 if the answer is yes
  [ "$YES" -eq 1 ] && return 0
  [ -t 0 ] || return 1
  local answer; read -r -p "$1 [y/N] " answer
  [[ "$answer" =~ ^[yYsS] ]]    # y or Y (the Italian s for "sì" also works)
}

echo "Gregario: guided installation$([ "$DRY" -eq 1 ] && echo ' (DRY RUN: nothing is changed)')"

# --- 1. programs
say "1/6 Programs"
missing=()
for tool in node bun tmux curl perl python3 git; do command -v "$tool" >/dev/null 2>&1 || missing+=("$tool"); done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Missing: ${missing[*]}"
  case "$(uname -s)" in
    Darwin)
      if command -v brew >/dev/null 2>&1; then
        if ask "Install with Homebrew (brew install node bun tmux gitleaks)?"; then
          act brew install node bun tmux gitleaks
        else
          echo "Install them yourself: brew install node bun tmux gitleaks, then run scripts/setup.sh again."
          [ "$DRY" -eq 1 ] || exit 1
        fi
      else
        echo "Install Homebrew (brew.sh) or the programs by hand, then run scripts/setup.sh again."
        [ "$DRY" -eq 1 ] || exit 1
      fi ;;
    *)
      echo "On Ubuntu use deploy/setup-oracle.sh: it checks the programs, installs Node and Bun in your home and tells you the sudo commands to run."
      [ "$DRY" -eq 1 ] || exit 1 ;;
  esac
else
  echo "ok: all the basic programs are there"
fi
if ! command -v claude >/dev/null 2>&1; then
  echo "Claude Code is missing: install it as per the official documentation (code.claude.com) and log in with 'claude', then run again."
  [ "$DRY" -eq 1 ] || exit 1
fi

# --- 2. secret scan on commits (only if it is a git repository)
say "2/6 Secret scan on every commit"
if [ -d .git ]; then
  if [ "$(git config core.hooksPath 2>/dev/null || true)" = ".githooks" ]; then
    echo "ok: already active"
  elif command -v gitleaks >/dev/null 2>&1; then
    act "$ROOT/scripts/install-hooks.sh"
  else
    echo "gitleaks is not there: skipping (only needed if you want to develop and publish). Mac: brew install gitleaks"
  fi
else
  echo "not a git repository: skipping"
fi

# --- 3. browser
say "3/6 Browser (Playwright MCP and Chromium, inside the project folder)"
if [ "$SKIP_BROWSER" -eq 1 ]; then
  echo "skipped (--skip-browser)"
elif [ -d node_modules/@playwright/mcp ] && [ -d .local/browsers ] && [ -n "$(ls -A .local/browsers 2>/dev/null)" ]; then
  echo "ok: already installed"
elif ask "Install Playwright and Chromium (about 600 MB, all inside .local/ and node_modules/)?"; then
  act "$ROOT/scripts/install-browser.sh"
else
  echo "skipped: you will do it with scripts/install-browser.sh"
fi

# --- 4. .env and token
say "4/6 .env file and bot token"
if [ ! -f .env ]; then
  act cp .env.example .env
  act chmod 600 .env
  [ "$DRY" -eq 1 ] || echo "created .env from the template (mode 600)"   # a dry run creates nothing: it must not say so
else
  echo "ok: .env already exists"
fi
current=""
[ -f .env ] && current="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
if [ -n "$current" ]; then
  echo "ok: there is already a token in .env (I do not show it)"
elif [ "$DRY" -eq 1 ]; then
  echo "[dry run] I would ask you for the bot token (hidden typing) and write it into .env"
elif [ -t 0 ]; then
  echo "Create the bot with @BotFather on Telegram (/newbot) and copy the token."
  read -r -s -p "Paste the bot token (it will not be shown; press Enter to skip): " token; echo
  if [ -z "$token" ]; then
    echo "skipped: open .env and write the token after TELEGRAM_BOT_TOKEN="
  elif [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
    printf '%s' "$token" | python3 -I -c '
import re, sys
token = sys.stdin.read().strip()
lines = open(".env", encoding="utf-8").read().splitlines()
out, done = [], False
for line in lines:
    if re.match(r"\s*TELEGRAM_BOT_TOKEN\s*=", line):
        out.append("TELEGRAM_BOT_TOKEN=" + token); done = True
    else:
        out.append(line)
if not done:
    out.append("TELEGRAM_BOT_TOKEN=" + token)
open(".env", "w", encoding="utf-8").write("\n".join(out) + "\n")'
    chmod 600 .env
    echo "ok: token written into .env (mode 600)"
  else
    echo "That does not look like a token (numbers:letters, no spaces): I did not save it. Open .env and write it by hand."
  fi
  unset token
else
  echo "Open .env in an editor and write the token after TELEGRAM_BOT_TOKEN= (not in chat)."
fi

# --- 5. Telegram plugin
say "5/6 Telegram plugin for Claude Code"
if [ "$SKIP_PLUGIN" -eq 1 ]; then
  echo "skipped (--skip-plugin)"
elif command -v claude >/dev/null 2>&1 && plugin_list="$(claude plugin list 2>/dev/null)" && grep -q "telegram@claude-plugins-official" <<<"$plugin_list"; then
  echo "ok: already installed"
elif ask "Install the plugin telegram@claude-plugins-official (for this project only)?"; then
  act claude plugin install telegram@claude-plugins-official --scope project
else
  echo "skipped: claude plugin install telegram@claude-plugins-official --scope project"
fi

# --- 6. voice messages (optional)
say "6/6 Voice transcription (optional)"
if [ "$SKIP_VOICE" -eq 1 ]; then
  echo "skipped (--skip-voice)"
elif [ -x .local/venv-whisper/bin/python ] || { [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] && command -v mlx_whisper >/dev/null 2>&1; }; then
  echo "ok: already available"
elif ask "Install local voice transcription (about 700 MB, all inside .local/)?"; then
  act "$ROOT/scripts/install-whisper.sh"
else
  echo "skipped: without it, the bot asks to write as text. If you change your mind: scripts/install-whisper.sh"
fi

# --- end
say "Next steps (you do them)"
cat <<'EOF'
 1. First start in the foreground:   scripts/bot.sh
    Write to your bot on Telegram: it answers with a code. In the Claude Code terminal write
    /telegram:access pair <code>   and then   /telegram:access policy allowlist
    Approve the folder trust prompt (it can only be approved in the terminal).
 2. Leave with /exit and keep the bot running in the background:   scripts/start.sh
 3. Automatic routines (optional):
      Mac:    scripts/install-launchd.sh install   and   scripts/install-launchd.sh install tick
      Linux:  deploy/install-cron.sh
 4. Command menu on Telegram:   scripts/set-telegram-commands.sh
 5. Check that everything is fine:   scripts/doctor.sh

Before really using it read the "Security" and "Responsible use and terms" sections of the README and turn on Telegram's two-step verification.
EOF
if [ "$DRY" -eq 0 ]; then
  echo; echo "== Final diagnosis"; "$ROOT/scripts/doctor.sh" --quiet || true
fi
