#!/usr/bin/env bash
# Guided installation of Gregario on macOS, Linux and Windows (inside WSL2). It can be re-run: it skips what is already done.
#   scripts/setup.sh [--yes] [--dry-run] [--skip-browser] [--skip-plugin] [--skip-voice] [--check]
#
#   --check          diagnosis only (like scripts/doctor.sh)
#   --dry-run        shows what it would do, without doing anything
#   --yes            answers yes to the installation questions, NOT to the routines, command menu and first start (those you answer)
#   --skip-browser   does not install Playwright and Chromium     --skip-plugin  does not install the Telegram plugin
#   --skip-voice     does not offer voice transcription
#
# It NEVER uses sudo: when something needs it (system packages on Ubuntu), it prints the command, waits and you run it yourself.
# The Telegram token is typed hidden and goes only into the .env file (mode 600): it does not go through chat or visible commands.
# What stays yours, on purpose: creating the bot with @BotFather, the Claude login, the folder trust prompt and the pairing.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

OS="${GREGARIO_OS:-$(uname -s)}"     # GREGARIO_OS exists only for the automatic tests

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
ask_always() {   # like ask, but --yes never answers for you: for what keeps acting by itself (routines) or talks to Telegram (menu)
  if [ "$DRY" -eq 1 ]; then echo "[dry run] I would ask you (even with --yes): $1"; return 0; fi
  [ -t 0 ] || return 1
  local answer; read -r -p "$1 [y/N] " answer
  [[ "$answer" =~ ^[yYsS] ]]
}
tty_ok() { [ -t 0 ] && [ -t 1 ]; }     # true in a real terminal, where a person can type
pause_until_done() {   # pause_until_done "<what you do>": waits for the owner in a terminal; false when nobody can answer
  [ "$DRY" -eq 0 ] && [ "$YES" -eq 0 ] && tty_ok || return 1
  local answer; read -r -p "$1 Press Enter when it is done (or n + Enter to skip): " answer
  [[ ! "$answer" =~ ^[nN] ]]
}
folder_trusted() {   # true if Claude Code has stored that the owner accepted the trust prompt for this folder (or for a parent folder)
  python3 -I -c '
import json, os, sys
try:
    data = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
except Exception:
    sys.exit(1)
projects = data.get("projects") or {}
for start in {sys.argv[1], os.path.realpath(sys.argv[1])}:
    path = start
    while True:
        if (projects.get(path) or {}).get("hasTrustDialogAccepted"):
            sys.exit(0)
        parent = os.path.dirname(path)
        if parent == path:
            break
        path = parent
sys.exit(1)' "$ROOT"
}
logged_in() { claude auth status --text >/dev/null 2>&1; }
node_ok() { command -v node >/dev/null 2>&1 && node -e 'process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)' >/dev/null 2>&1; }

LINUX_PKGS="git curl unzip tmux python3 python3-venv xz-utils ca-certificates perl"
linux_base_missing() {   # prints the missing system programs, separated by spaces
  local missing="" c
  for c in git curl unzip tmux python3 xz perl; do command -v "$c" >/dev/null 2>&1 || missing="$missing $c"; done
  if command -v python3 >/dev/null 2>&1 && ! python3 -c "import ensurepip" >/dev/null 2>&1; then missing="$missing python3-venv"; fi   # voice messages need it
  printf '%s' "$missing"
}

echo "Gregario: guided installation$([ "$DRY" -eq 1 ] && echo ' (DRY RUN: nothing is changed)')"

# --- 1. programs
say "1/8 Programs"
case "$OS" in
  Linux)
    missing="$(linux_base_missing)"
    if [ -n "$missing" ]; then
      echo "Missing system programs:$missing"
      if command -v apt-get >/dev/null 2>&1; then
        echo "Run this yourself, in another terminal window (it needs sudo, and this script never uses sudo):"
        echo "  sudo apt-get update && sudo apt-get install -y $LINUX_PKGS"
        if pause_until_done "Run it now."; then
          missing="$(linux_base_missing)"
          [ -n "$missing" ] || echo "ok: now the system programs are there"
        fi
      else
        echo "This is not Debian or Ubuntu: install these with your package manager: git curl unzip tmux python3 (with venv) xz perl"
      fi
      if [ -n "$missing" ]; then
        echo "Still missing:$missing. Install them and run scripts/setup.sh again."
        [ "$DRY" -eq 1 ] || exit 1
      fi
    else
      echo "ok: the system programs are there"
    fi
    if node_ok && command -v bun >/dev/null 2>&1; then
      echo "ok: Node.js and Bun are there"
    elif ask "Install Node.js 20+ and Bun in your home folder (~/.local, no sudo, downloads checked with SHA256)?"; then
      act "$ROOT/scripts/install-runtimes.sh"
      hash -r; export PATH="$HOME/.local/bin:$PATH"
    else
      echo "skipped: you can do it with scripts/install-runtimes.sh, then run scripts/setup.sh again."
      [ "$DRY" -eq 1 ] || exit 1
    fi ;;
  Darwin)
    missing=()
    for tool in node bun tmux curl perl python3 git; do command -v "$tool" >/dev/null 2>&1 || missing+=("$tool"); done
    if [ "${#missing[@]}" -gt 0 ]; then
      echo "Missing: ${missing[*]}"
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
      fi
    else
      echo "ok: all the basic programs are there"
    fi ;;
  *)
    echo "Unsupported system: $OS. Gregario works on macOS and Linux (on Windows through WSL2: see the README)."
    exit 1 ;;
esac
if command -v node >/dev/null 2>&1 && ! node_ok; then
  echo "WARNING: Node.js 20 or newer is needed (you have $(node --version 2>/dev/null || echo an unknown version))."
fi

# --- 2. Claude Code: install, login, folder trust
say "2/8 Claude Code: install, login and folder trust"
if ! command -v claude >/dev/null 2>&1; then
  echo "Claude Code is not installed. The official installer (from claude.ai, no sudo) is:"
  echo "  curl -fsSL https://claude.ai/install.sh | bash"
  if ask "Run it now?"; then
    act bash -c 'set -o pipefail; curl -fsSL https://claude.ai/install.sh | bash'
    hash -r; export PATH="$HOME/.local/bin:$PATH"
  fi
  if ! command -v claude >/dev/null 2>&1; then
    if [ "$DRY" -eq 1 ]; then
      echo "[dry run] after the installation I would check the login and the folder trust"
    else
      echo "Claude Code is still missing: install it as per the official documentation (code.claude.com) and run scripts/setup.sh again."
      exit 1
    fi
  fi
fi
if command -v claude >/dev/null 2>&1; then
  if logged_in; then echo "ok: you are logged in to Claude Code"; else echo "You are not logged in to Claude Code yet."; fi
  if folder_trusted; then echo "ok: this folder is trusted by Claude Code"; else echo "This folder is not trusted by Claude Code yet (until it is, the browser tools of the project are ignored)."; fi
  if ! logged_in || ! folder_trusted; then
    echo "Claude Code can open here: log in if it asks (it shows a link to open in a browser), accept the folder trust prompt, then leave with /exit."
    if [ "$DRY" -eq 1 ]; then
      act claude
    elif tty_ok && ask "Open Claude Code now?"; then
      claude || true
      if logged_in; then echo "ok: you are logged in"; else echo "Still not logged in: run claude and use /login."; fi
      if folder_trusted; then echo "ok: the folder is trusted"; else echo "The folder is still not trusted: run claude here and accept the trust prompt."; fi
    else
      echo "Do it yourself: run  claude  in $ROOT, log in, accept the trust prompt and leave with /exit."
    fi
  fi
fi

# --- 3. secret scan on commits (only if it is a git repository)
say "3/8 Secret scan on every commit"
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

# --- 4. browser
say "4/8 Browser (Playwright MCP and Chromium, inside the project folder)"
if [ "$SKIP_BROWSER" -eq 1 ]; then
  echo "skipped (--skip-browser)"
elif [ -d node_modules/@playwright/mcp ] && [ -d .local/browsers ] && [ -n "$(ls -A .local/browsers 2>/dev/null)" ]; then
  echo "ok: already installed"
elif ask "Install Playwright and Chromium (about 600 MB, all inside .local/ and node_modules/)?"; then
  act "$ROOT/scripts/install-browser.sh"
else
  echo "skipped: you will do it with scripts/install-browser.sh"
fi
if [ "$OS" = "Linux" ] && [ "$SKIP_BROWSER" -eq 0 ]; then   # on Linux Chromium also needs system libraries (the only other thing that needs sudo)
  if [ -x node_modules/.bin/playwright ]; then
    for round in 1 2; do
      deps_check="$(node_modules/.bin/playwright install-deps --dry-run chromium 2>&1 || true)"
      libs_hint="$("$ROOT/deploy/chromium-libs-hint.sh" "$ROOT" <<<"$deps_check")"
      echo "$libs_hint"
      if [ "$round" -eq 1 ] && grep -q 'are missing' <<<"$libs_hint"; then
        pause_until_done "Run the command above in another terminal window now." || break
      else
        break
      fi
    done
  else
    echo "(once the browser is installed, I check the system libraries Chromium needs)"
  fi
fi

# --- 5. .env and token
say "5/8 .env file and bot token"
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

# --- 6. Telegram plugin
say "6/8 Telegram plugin for Claude Code"
if [ "$SKIP_PLUGIN" -eq 1 ]; then
  echo "skipped (--skip-plugin)"
elif command -v claude >/dev/null 2>&1 && plugin_list="$(claude plugin list 2>/dev/null)" && grep -q "telegram@claude-plugins-official" <<<"$plugin_list"; then
  echo "ok: already installed"
elif ask "Install the plugin telegram@claude-plugins-official (for this project only)?"; then
  act claude plugin install telegram@claude-plugins-official --scope project
else
  echo "skipped: claude plugin install telegram@claude-plugins-official --scope project"
fi

# --- 7. voice messages (optional)
say "7/8 Voice transcription (optional)"
if [ "$SKIP_VOICE" -eq 1 ]; then
  echo "skipped (--skip-voice)"
elif [ -x .local/venv-whisper/bin/python ] || { [ "$OS" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] && command -v mlx_whisper >/dev/null 2>&1; }; then
  echo "ok: already available"
elif ask "Install local voice transcription (about 700 MB, all inside .local/)?"; then
  act "$ROOT/scripts/install-whisper.sh"
else
  echo "skipped: without it, the bot asks to write as text. If you change your mind: scripts/install-whisper.sh"
fi

# --- 8. automatic routines, command menu, first start (all optional)
say "8/8 Automatic routines, command menu and first start (optional)"
routines_installed=0
case "$OS" in
  Darwin)
    if [ -f "$HOME/Library/LaunchAgents/com.gregario.tick.plist" ]; then routines_installed=1; fi
    if [ "$routines_installed" -eq 1 ]; then
      echo "ok: the automatic routines are already installed"
    elif ask_always "Install the automatic routines (the 8 o'clock routine and the 5-minute check; you can remove them later)?"; then
      act "$ROOT/scripts/install-launchd.sh" install
      act "$ROOT/scripts/install-launchd.sh" install tick
    else
      echo "skipped: scripts/install-launchd.sh install   and   scripts/install-launchd.sh install tick"
    fi ;;
  Linux)
    crontab_text=""
    if command -v crontab >/dev/null 2>&1; then crontab_text="$(crontab -l 2>/dev/null || true)"; fi
    if ! command -v crontab >/dev/null 2>&1; then
      echo "crontab is missing: install it yourself (sudo apt-get install -y cron), then run deploy/install-cron.sh"
    elif grep -q '# gregario-tick' <<<"$crontab_text"; then
      echo "ok: the automatic routines are already installed"
    elif ask_always "Install the automatic routines (the 8 o'clock routine and the 5-minute check; you can remove them later)?"; then
      act "$ROOT/deploy/install-cron.sh"
    else
      echo "skipped: deploy/install-cron.sh"
    fi ;;
esac

token_now=""
[ -f .env ] && token_now="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
if [ -z "$token_now" ] && [ "$DRY" -eq 0 ]; then
  echo "No bot token yet: the command menu and the first start wait until it is in .env."
else
  if ask_always "Put the command menu (info, pause, resume, new) on Telegram?"; then
    act "$ROOT/scripts/set-telegram-commands.sh"
  else
    echo "skipped: scripts/set-telegram-commands.sh"
  fi
  if [ -f .local/telegram/access.json ]; then
    echo "ok: the bot is already paired with a Telegram account"
  elif [ "$DRY" -eq 1 ]; then
    echo "[dry run] I would offer to start the bot now (scripts/bot.sh) so that you pair it with your Telegram account"
  elif tty_ok && [ "$YES" -eq 0 ] && ask "Start the bot now, for the first time? (you write to it on Telegram and pair it)"; then
    echo "Write to your bot on Telegram: it answers with a code. In this terminal write:"
    echo "  /telegram:access pair <code>     and then     /telegram:access policy allowlist"
    echo "Then leave with /exit: scripts/start.sh keeps it running in the background."
    "$ROOT/scripts/bot.sh" || true
  else
    echo "skipped: the first start is  scripts/bot.sh  (it needs you at the terminal)"
  fi
fi

# --- end
say "Next steps (you do them)"
cat <<'EOF'
 1. First start in the foreground (if you did not do it above):   scripts/bot.sh
    Write to your bot on Telegram: it answers with a code. In the Claude Code terminal write
    /telegram:access pair <code>   and then   /telegram:access policy allowlist
    Approve the folder trust prompt (it can only be approved in the terminal).
 2. Leave with /exit and keep the bot running in the background:   scripts/start.sh
 3. Automatic routines (if you skipped them):
      Mac:    scripts/install-launchd.sh install   and   scripts/install-launchd.sh install tick
      Linux:  deploy/install-cron.sh
 4. Command menu on Telegram:   scripts/set-telegram-commands.sh
 5. Check that everything is fine:   scripts/doctor.sh
 On Windows (WSL2): the bot lives only while Ubuntu runs: see the Windows section of the README.

Before really using it read the "Security" and "Responsible use and terms" sections of the README and turn on Telegram's two-step verification.
EOF
if [ "$DRY" -eq 0 ]; then
  echo; echo "== Final diagnosis"; "$ROOT/scripts/doctor.sh" --quiet || true
fi
