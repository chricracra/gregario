#!/usr/bin/env bash
# Avvia Gregario in primo piano (Claude Code + canale Telegram).
# - legge SOLO TELEGRAM_BOT_TOKEN dal file .env (il token non passa mai in chat)
# - sposta lo stato del plugin (allowlist, posta in arrivo) in .local/telegram/
# Usalo direttamente la prima volta per approvare le finestre di fiducia;
# poi usa scripts/start.sh per tenerlo attivo dentro tmux.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

# Solo il login normale di Claude Code (abbonamento): scarta chiavi API e token a lunga durata,
# così non si addebita mai l'API per sbaglio e nessun token di login finisce nell'ambiente.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
ensure_local_dirs

if [ ! -f .env ]; then
  echo "Manca il file .env: copia .env.example in .env e inserisci il token del bot." >&2
  exit 1
fi

# Avviso (non modifico il tuo file): il .env dovrebbe essere leggibile solo da te
# shellcheck disable=SC2012  # nome file fisso: ls -l è il modo portatile (macOS e Linux) per leggere i permessi
if [ "$(ls -l .env | cut -c5-10)" != "------" ]; then
  echo "Consiglio: lancia 'chmod 600 .env' (ora altri utenti di questo computer potrebbero leggerlo)." >&2
fi

token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"

if [ -z "$token" ]; then
  echo "TELEGRAM_BOT_TOKEN è vuoto o manca in .env" >&2
  exit 1
fi
if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
  echo "Il valore di TELEGRAM_BOT_TOKEN non ha il formato di un token Telegram (numeri:lettere)." >&2
  echo "Controlla .env: niente spazi dentro il valore, niente testo in più. Lancia scripts/check-telegram.sh." >&2
  exit 1
fi

export TELEGRAM_BOT_TOKEN="$token"
export TELEGRAM_STATE_DIR="$ROOT/.local/telegram"
mkdir -p "$TELEGRAM_STATE_DIR"
chmod 700 "$ROOT/.local" "$TELEGRAM_STATE_DIR"

# --permission-mode manual: ogni azione che richiede un permesso viene chiesta a te
# (nel terminale o, per Bash/Write/Edit, anche su Telegram). Mai bypass, mai "auto".
# Velocità e consumi: impegno del modello (low|medium|high|xhigh|max), default medium, e modello opzionale.
# Si cambiano nel .env con GREGARIO_EFFORT e GREGARIO_MODEL (per esempio haiku per risposte più rapide).
effort="$(read_env_var GREGARIO_EFFORT || true)"; effort="${effort:-medium}"
model="$(read_env_var GREGARIO_MODEL || true)"
case "$effort" in low|medium|high|xhigh|max) ;; *) echo "GREGARIO_EFFORT non valido: $effort (low, medium, high, xhigh, max)" >&2; exit 1 ;; esac
extra=(--effort "$effort")
if [ -n "$model" ]; then
  [[ "$model" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "GREGARIO_MODEL non valido: $model" >&2; exit 1; }
  extra+=(--model "$model")
fi

exec claude --permission-mode manual "${extra[@]}" --channels plugin:telegram@claude-plugins-official
