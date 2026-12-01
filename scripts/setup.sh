#!/usr/bin/env bash
# Installazione guidata di Gregario. Si può rilanciare: salta ciò che è già fatto.
#   scripts/setup.sh [--yes] [--dry-run] [--skip-browser] [--skip-plugin] [--skip-voice] [--check]
#
#   --check          solo diagnosi (come scripts/doctor.sh)
#   --dry-run        mostra cosa farebbe, senza fare nulla
#   --yes            risponde sì alle domande (il token del bot lo devi comunque inserire tu)
#   --skip-browser   non installa Playwright e Chromium     --skip-plugin  non installa il plugin Telegram
#   --skip-voice     non propone la trascrizione dei vocali
#
# Non usa MAI sudo: se serve, ti dice il comando e lo lanci tu. Il token Telegram si digita nascosto
# e finisce solo nel file .env (permessi 600): non passa da chat né da comandi visibili.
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
    *) echo "Opzione non riconosciuta: $arg (vedi scripts/setup.sh --help)" >&2; exit 2 ;;
  esac
done

[ "$CHECK" -eq 0 ] || exec "$ROOT/scripts/doctor.sh"

say() { printf '\n== %s\n' "$*"; }
act() {   # esegue il comando, oppure (--dry-run) lo mostra soltanto
  if [ "$DRY" -eq 1 ]; then printf '[prova a vuoto] eseguirei: %s\n' "$*"; return 0; fi
  "$@"
}
ask() {   # ask "domanda": ritorna 0 se la risposta è sì
  [ "$YES" -eq 1 ] && return 0
  [ -t 0 ] || return 1
  local answer; read -r -p "$1 [s/N] " answer
  [[ "$answer" =~ ^[sSyY] ]]
}

echo "Gregario: installazione guidata$([ "$DRY" -eq 1 ] && echo ' (PROVA A VUOTO: non cambia niente)')"

# --- 1. programmi
say "1/6 Programmi"
missing=()
for tool in node bun tmux curl perl python3 git; do command -v "$tool" >/dev/null 2>&1 || missing+=("$tool"); done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Mancano: ${missing[*]}"
  case "$(uname -s)" in
    Darwin)
      if command -v brew >/dev/null 2>&1; then
        if ask "Installo con Homebrew (brew install node bun tmux gitleaks)?"; then
          act brew install node bun tmux gitleaks
        else
          echo "Installali tu: brew install node bun tmux gitleaks, poi rilancia scripts/setup.sh."
          [ "$DRY" -eq 1 ] || exit 1
        fi
      else
        echo "Installa Homebrew (brew.sh) oppure i programmi a mano, poi rilancia scripts/setup.sh."
        [ "$DRY" -eq 1 ] || exit 1
      fi ;;
    *)
      echo "Su Ubuntu usa deploy/setup-oracle.sh: controlla i programmi, installa Node e Bun nella tua home e ti dice i comandi sudo da lanciare."
      [ "$DRY" -eq 1 ] || exit 1 ;;
  esac
else
  echo "ok: tutti i programmi di base ci sono"
fi
if ! command -v claude >/dev/null 2>&1; then
  echo "Manca Claude Code: installalo come da documentazione ufficiale (code.claude.com) e fai il login con 'claude', poi rilancia."
  [ "$DRY" -eq 1 ] || exit 1
fi

# --- 2. scansione dei segreti nei commit (solo se è un repository git)
say "2/6 Scansione dei segreti a ogni commit"
if [ -d .git ]; then
  if [ "$(git config core.hooksPath 2>/dev/null || true)" = ".githooks" ]; then
    echo "ok: già attiva"
  elif command -v gitleaks >/dev/null 2>&1; then
    act "$ROOT/scripts/install-hooks.sh"
  else
    echo "gitleaks non c'è: salto (serve solo se vuoi sviluppare e pubblicare). Mac: brew install gitleaks"
  fi
else
  echo "non è un repository git: salto"
fi

# --- 3. browser
say "3/6 Browser (Playwright MCP e Chromium, dentro la cartella del progetto)"
if [ "$SKIP_BROWSER" -eq 1 ]; then
  echo "saltato (--skip-browser)"
elif [ -d node_modules/@playwright/mcp ] && [ -d .local/browsers ] && [ -n "$(ls -A .local/browsers 2>/dev/null)" ]; then
  echo "ok: già installato"
elif ask "Installo Playwright e Chromium (circa 600 MB, tutto dentro .local/ e node_modules/)?"; then
  act "$ROOT/scripts/install-browser.sh"
else
  echo "saltato: lo farai con scripts/install-browser.sh"
fi

# --- 4. .env e token
say "4/6 File .env e token del bot"
if [ ! -f .env ]; then
  act cp .env.example .env
  act chmod 600 .env
  echo "creato .env dal modello (permessi 600)"
else
  echo "ok: .env esiste già"
fi
current=""
[ -f .env ] && current="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
if [ -n "$current" ]; then
  echo "ok: nel .env c'è già un token (non lo mostro)"
elif [ "$DRY" -eq 1 ]; then
  echo "[prova a vuoto] ti chiederei il token del bot (digitazione nascosta) e lo scriverei nel .env"
elif [ -t 0 ]; then
  echo "Crea il bot con @BotFather su Telegram (/newbot) e copia il token."
  read -r -s -p "Incolla il token del bot (non verrà mostrato; Invio per saltare): " token; echo
  if [ -z "$token" ]; then
    echo "saltato: apri .env e scrivi il token dopo TELEGRAM_BOT_TOKEN="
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
    echo "ok: token scritto nel .env (permessi 600)"
  else
    echo "Quello non sembra un token (numeri:lettere, senza spazi): non l'ho salvato. Apri .env e scrivilo a mano."
  fi
  unset token
else
  echo "Apri .env in un editor e scrivi il token dopo TELEGRAM_BOT_TOKEN= (non in chat)."
fi

# --- 5. plugin Telegram
say "5/6 Plugin Telegram per Claude Code"
if [ "$SKIP_PLUGIN" -eq 1 ]; then
  echo "saltato (--skip-plugin)"
elif command -v claude >/dev/null 2>&1 && claude plugin list 2>/dev/null | grep -q "telegram@claude-plugins-official"; then
  echo "ok: già installato"
elif ask "Installo il plugin telegram@claude-plugins-official (solo per questo progetto)?"; then
  act claude plugin install telegram@claude-plugins-official --scope project
else
  echo "saltato: claude plugin install telegram@claude-plugins-official --scope project"
fi

# --- 6. vocali (facoltativo)
say "6/6 Trascrizione dei vocali (facoltativa)"
if [ "$SKIP_VOICE" -eq 1 ]; then
  echo "saltata (--skip-voice)"
elif [ -x .local/venv-whisper/bin/python ] || { [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] && command -v mlx_whisper >/dev/null 2>&1; }; then
  echo "ok: già disponibile"
elif ask "Installo la trascrizione locale dei vocali (circa 700 MB, tutto dentro .local/)?"; then
  act "$ROOT/scripts/install-whisper.sh"
else
  echo "saltata: senza, il bot chiede di scrivere a testo. Se cambi idea: scripts/install-whisper.sh"
fi

# --- fine
say "Prossimi passi (li fai tu)"
cat <<'EOF'
 1. Primo avvio in primo piano:   scripts/bot.sh
    Scrivi al tuo bot su Telegram: ti risponde con un codice. Nel terminale di Claude Code scrivi
    /telegram:access pair <codice>   e poi   /telegram:access policy allowlist
    Approva le finestre di fiducia della cartella e di consenso al server MCP (si approvano solo nel terminale).
 2. Esci con /exit e tieni il bot acceso in background:   scripts/start.sh
 3. Routine automatiche (facoltative):
      Mac:    scripts/install-launchd.sh install   e   scripts/install-launchd.sh install tick
      Linux:  deploy/install-cron.sh
 4. Menu dei comandi su Telegram:   scripts/set-telegram-commands.sh
 5. Controlla che sia tutto a posto:   scripts/doctor.sh

Prima di usarlo davvero leggi la sezione "Sicurezza" del README e attiva la verifica in due passaggi di Telegram.
EOF
if [ "$DRY" -eq 0 ]; then
  echo; echo "== Diagnosi finale"; "$ROOT/scripts/doctor.sh" --quiet || true
fi
