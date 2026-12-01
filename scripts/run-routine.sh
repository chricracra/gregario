#!/usr/bin/env bash
# Esegue una routine: claude -p scrive il testo, QUESTO script lo invia su Telegram.
#   Uso:  scripts/run-routine.sh <nome> [--dry-run]
#   Il prompt sta in routines/<nome>.prompt.md. Con --dry-run stampa il messaggio senza inviarlo.
#
# Sicurezza:
# - il modello non ha nessuno strumento (--tools "") e non vede mai il token: scrive solo testo;
# - --permission-prompts none: tutto ciò che chiederebbe un permesso viene rifiutato, non si blocca;
# - niente sessione salvata su disco (--no-session-persistence): nessuna trascrizione da cancellare;
# - usa il login di Claude Code (abbonamento) tramite il programma ufficiale, mai --bare né chiavi API.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

# Solo il login normale di Claude Code (abbonamento): con claude -p una ANTHROPIC_API_KEY presente
# verrebbe usata sempre (a pagamento). La scartiamo, insieme ai token a lunga durata.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
ensure_local_dirs

NAME="${1:-}"
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
if ! [[ "$NAME" =~ ^[a-z0-9_-]+$ ]]; then
  echo "Uso: scripts/run-routine.sh <nome> [--dry-run]   (nome: lettere minuscole, numeri, - e _)" >&2
  exit 2
fi
# Routine create da Telegram: .local/routines/<nome>.json. Routine di sistema: routines/<nome>.prompt.md
DYNAMIC=0; PROMPT_FILE="routines/$NAME.prompt.md"
if [ -f "$ROOT/.local/routines/$NAME.json" ]; then
  DYNAMIC=1
elif [ ! -f "$PROMPT_FILE" ]; then
  echo "Manca la routine $NAME" >&2; exit 2
fi

LOG_DIR="$ROOT/.local/logs"
mkdir -p "$LOG_DIR"; chmod 700 "$ROOT/.local" "$LOG_DIR"
LOG="$LOG_DIR/routine-$NAME.log"
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"; }

GREG="$ROOT/scripts/gregario.sh"
# Registro delle esecuzioni (serve a /stato). Con --dry-run non registra nulla.
record() { [ "$DRY" -eq 1 ] || "$GREG" log-run "$NAME" "$@" || true; }

# Pausa: se il proprietario ha scritto /pausa, la routine non parte
if [ "$DRY" -eq 0 ] && "$GREG" is-paused; then
  log "in pausa: routine saltata"; record skipped "in pausa"; exit 0
fi

# --- chi sono e dove scrivo (mai stampati) ---
token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
chat="$(read_env_var TELEGRAM_CHAT_ID || true)"
if [ -z "$chat" ] && [ -f .local/telegram/access.json ]; then
  # Senza TELEGRAM_CHAT_ID nel .env: uso l'unico utente dell'allowlist (in chat privata chat_id = id utente)
  chat="$(python3 -I -c "
import json
a = json.load(open('.local/telegram/access.json')).get('allowFrom', [])
print(a[0] if len(a) == 1 else '')" 2>/dev/null || true)"
fi
if [ "$DRY" -eq 0 ] && [ -z "${GREGARIO_SEND_STDOUT:-}" ]; then
  if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then log "ERRORE: token mancante o non valido in .env"; record error "token Telegram mancante o non valido"; echo "Token Telegram mancante o non valido in .env" >&2; exit 1; fi
  if ! [[ "$chat" =~ ^-?[0-9]+$ ]]; then log "ERRORE: chat id mancante (TELEGRAM_CHAT_ID o allowlist con un solo utente)"; record error "chat id Telegram non trovato"; echo "Chat id Telegram non trovato" >&2; exit 1; fi
fi

send_telegram() {  # il token passa da stdin a curl: non compare mai tra gli argomenti dei processi
  local text="$1" resp
  # Solo per i test: GREGARIO_SEND_STDOUT=1 stampa il messaggio invece di inviarlo
  if [ -n "${GREGARIO_SEND_STDOUT:-}" ]; then printf '[TELEGRAM] %s\n' "$text"; return 0; fi
  resp="$(printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$token" \
    | curl -s --max-time 20 --config - --form-string "chat_id=$chat" --form-string "text=$text" || true)"
  python3 -I -c '
import sys, json
try: d = json.loads(sys.stdin.read() or "{}")
except Exception: d = {}
if d.get("ok"): sys.exit(0)
print("Telegram ha risposto con un errore: " + str(d.get("description", "nessuna risposta")), file=sys.stderr)
sys.exit(1)' <<<"$resp" 2>>"$LOG"
}

# --- avvisi di errore: al proprietario arriva il MOTIVO, al massimo una volta ogni 6 ore per routine ---
ALERT_STAMP="$ROOT/.local/state/alert-$NAME"

failure_reason() {  # uso: failure_reason <codice-di-uscita> <file-con-gli-errori-di-claude>
  local code="$1" errs
  errs="$(tr '[:upper:]' '[:lower:]' < "$2" 2>/dev/null | tail -n 30)"
  if [ "$code" -eq 142 ]; then
    echo "tempo scaduto: claude non ha risposto entro 4 minuti"
  elif grep -qE 'not logged in|please run /login|invalid api key|unauthorized|authentication|oauth|login expired|401' <<<"$errs"; then
    echo "il login di Claude è scaduto o manca: apri claude sul computer e fai /login"
  elif grep -qE 'rate limit|usage limit|limit reached|too many requests|overloaded|quota|429|529' <<<"$errs"; then
    echo "limite d'uso raggiunto o servizio sovraccarico: riprovo alla prossima esecuzione"
  elif grep -qE 'enotfound|econnrefused|econnreset|could not resolve|network|timed out|connection' <<<"$errs"; then
    echo "problema di rete"
  elif [ "$code" -eq 0 ]; then
    echo "claude ha risposto con un testo vuoto"
  else
    echo "errore di claude (codice $code)"
  fi
}

alert_failure() {  # uso: alert_failure "<motivo>"
  local reason="$1"
  [ "$DRY" -eq 1 ] && return 0
  mkdir -p "$ROOT/.local/state"
  if [ -n "$(find "$ALERT_STAMP" -mmin -360 2>/dev/null)" ]; then
    log "avviso già inviato di recente: non lo ripeto"; return 0
  fi
  if send_telegram "⚠️ Gregario: la routine '$NAME' non è riuscita.
Motivo: $reason.
Scrivimi /stato per i dettagli."; then
    touch "$ALERT_STAMP"
  else
    log "ERRORE: non riesco a inviare l'avviso su Telegram"
  fi
}

# --- trovo claude (launchd non ha il PATH della shell) ---
CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || true)}"
if [ -z "$CLAUDE_BIN" ] || [ ! -x "$CLAUDE_BIN" ]; then
  log "ERRORE: programma claude non trovato"; record error "programma claude non trovato"
  alert_failure "il programma claude non è installato o non è nel PATH"
  echo "claude non trovato" >&2; exit 1
fi

# Gli errori di claude vanno in un file temporaneo: l'analisi guarda solo questa esecuzione, non le vecchie.
# Il segno "in esecuzione" (per /stato) e il file temporaneo vengono tolti alla fine, comunque vada.
errfile="$(mktemp "${TMPDIR:-/tmp}/gregario-err.XXXXXX")"
cleanup() { rm -f "$errfile"; [ "$DRY" -eq 1 ] || "$GREG" running stop >/dev/null 2>&1 || true; }
trap cleanup EXIT
[ "$DRY" -eq 1 ] || "$GREG" running start "$NAME" || true

# Testo e strumenti: per le routine di Telegram vengono dal file della routine (con le regole di sicurezza davanti)
if [ "$DYNAMIC" -eq 1 ]; then
  base_prompt="$("$GREG" routine-meta "$NAME" prompt)"
  tools="$("$GREG" routine-meta "$NAME" tools)"
else
  base_prompt="$(cat "$PROMPT_FILE")"; tools=""
fi
prompt="$base_prompt"$'\n\n'"Data e ora attuali: $(LC_ALL=it_IT.UTF-8 date '+%A %-d %B %Y, %H:%M')"
# Senza strumenti scrive solo un testo. Con strumenti (solo WebSearch ammesso) sono pre-approvati e nient'altro
tool_args=(--tools "")
# shellcheck disable=SC2206
if [ -n "$tools" ]; then tool_args=(--tools "${tools// /,}" --allowedTools $tools); fi

log "avvio routine '$NAME'$([ "$DRY" -eq 1 ] && echo ' (dry-run)')"
set +e
# perl alarm = limite di 4 minuti (macOS non ha "timeout")
msg="$(perl -e 'alarm shift @ARGV; exec @ARGV' 240 "$CLAUDE_BIN" -p "$prompt" \
  --restricted "${tool_args[@]}" --strict-mcp-config --permission-prompts none \
  --no-session-persistence --disable-slash-commands --effort low --output-format text 2>"$errfile")"
status=$?
set -e
cat "$errfile" >> "$LOG"
# Toglie dal risultato le righe che citano siti non ammessi (config/blocked-domains.txt), poi limita la lunghezza
if [ -n "${msg//[[:space:]]/}" ]; then msg="$(printf '%s' "$msg" | "$GREG" filter-output 2>>"$LOG")"; fi
msg="${msg:0:3900}"   # Telegram accetta al massimo 4096 caratteri

if [ "$status" -ne 0 ] || [ -z "${msg//[[:space:]]/}" ]; then
  reason="$(failure_reason "$status" "$errfile")"
  log "ERRORE: $reason (codice $status)"
  if [ "$DRY" -eq 1 ]; then echo "La routine non è riuscita: $reason. Vedi $LOG" >&2; exit 1; fi
  record error "$reason"
  alert_failure "$reason"
  exit 1
fi

if [ "$DRY" -eq 1 ]; then
  echo "--- messaggio (non inviato) ---"; echo "$msg"
  log "dry-run ok"; exit 0
fi

if send_telegram "$msg"; then
  log "messaggio inviato"; record ok
  rm -f "$ALERT_STAMP"      # tutto a posto: il prossimo errore verrà segnalato subito
else
  log "ERRORE: invio Telegram fallito"; record error "invio su Telegram fallito"; exit 1
fi
