#!/usr/bin/env bash
# Trascrive in locale un messaggio vocale ricevuto su Telegram (nessun dato esce dal computer, nessuna chiave API).
#   scripts/transcribe.sh <file-audio> [lingua]      (lingua: codice di 2 lettere, default "it")
# Stampa il testo. Funziona solo con file dentro .local/telegram/inbox/ (dove li mette il plugin):
# così si può pre-approvare questo comando senza dare accesso a file qualsiasi.
#
# Due motori, scelti da soli (o forzati con STT_BACKEND nel .env, oppure GREGARIO_STT_BACKEND):
#  - mlx    : Mac con Apple Silicon e mlx_whisper già installato (più veloce, usa il modello nella cache di Hugging Face)
#  - faster : faster-whisper in .local/venv-whisper, per Linux (anche ARM64) e per ogni Mac: si installa con scripts/install-whisper.sh
# Nessun motore scarica nulla mentre trascrive (offline).
# Variabili facoltative nel .env: STT_BACKEND, WHISPER_MODEL (faster), MLX_WHISPER_BIN, MLX_WHISPER_MODEL (mlx).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

die() { echo "Trascrizione non riuscita: $*" >&2; exit 1; }

FILE="${1:-}"
LANG_CODE="${2:-it}"
[ -n "$FILE" ] || die "uso: scripts/transcribe.sh <file-audio> [lingua]"
[[ "$LANG_CODE" =~ ^[a-z]{2}$ ]] || die "la lingua deve essere un codice di 2 lettere (per esempio it)"
[ -f "$FILE" ] || die "file non trovato"
[ ! -L "$FILE" ] || die "non seguo i collegamenti simbolici"

# Solo file nella cartella della posta in arrivo del plugin, e solo formati audio
INBOX="$(cd "$ROOT/.local/telegram/inbox" 2>/dev/null && pwd -P)" || die "cartella .local/telegram/inbox non trovata"
REAL="$(cd "$(dirname "$FILE")" && pwd -P)/$(basename "$FILE")"
case "$REAL" in "$INBOX"/*) ;; *) die "posso trascrivere solo file in .local/telegram/inbox/" ;; esac
ext="$(printf '%s' "${REAL##*.}" | tr '[:upper:]' '[:lower:]')"
case "$ext" in oga|ogg|opus|mp3|m4a|wav|aac|flac|webm|mp4) ;; *) die "formato non audio: .$ext" ;; esac

# --- scelta del motore ---
MLX="${MLX_WHISPER_BIN:-$(read_env_var MLX_WHISPER_BIN || true)}"
[ -n "$MLX" ] || MLX="$(command -v mlx_whisper || true)"
VENV_PY="$ROOT/.local/venv-whisper/bin/python"
BACKEND="${GREGARIO_STT_BACKEND:-$(read_env_var STT_BACKEND || true)}"
if [ -z "$BACKEND" ]; then
  if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] && [ -n "$MLX" ] && [ -x "$MLX" ] && command -v ffmpeg >/dev/null 2>&1; then
    BACKEND=mlx
  elif [ -x "$VENV_PY" ]; then
    BACKEND=faster
  else
    die "nessun motore di trascrizione installato. Lancia scripts/install-whisper.sh (funziona su Mac e Linux). Intanto chiedi di scrivere il messaggio a testo."
  fi
fi

OUT="$ROOT/.local/transcripts"
mkdir -p "$OUT" "$ROOT/.local/logs"; chmod 700 "$ROOT/.local" "$OUT"
NAME="$(basename "${REAL%.*}")"
LOG="$ROOT/.local/logs/transcribe.log"
LIMIT=240          # secondi: un vocale lunghissimo non deve bloccare il bot

case "$BACKEND" in
  mlx)
    [ -n "$MLX" ] && [ -x "$MLX" ] || die "mlx_whisper non trovato (pip install mlx-whisper), oppure usa scripts/install-whisper.sh"
    command -v ffmpeg >/dev/null 2>&1 || die "ffmpeg non trovato (brew install ffmpeg)"
    MODEL="${MLX_WHISPER_MODEL:-$(read_env_var MLX_WHISPER_MODEL || true)}"
    [ -n "$MODEL" ] || MODEL="mlx-community/whisper-large-v3-turbo"
    if ! HF_HUB_OFFLINE=1 perl -e 'alarm shift @ARGV; exec @ARGV' "$LIMIT" "$MLX" --model "$MODEL" --language "$LANG_CODE" \
         --output-format txt --output-dir "$OUT" --output-name "$NAME" "$REAL" >"$LOG" 2>&1; then
      tail -5 "$LOG" >&2
      die "mlx_whisper ha dato errore o è scaduto il tempo (il modello è nella cache di Hugging Face? vedi .local/logs/transcribe.log)"
    fi
    cat "$OUT/$NAME.txt"
    ;;
  faster)
    [ -x "$VENV_PY" ] || die "faster-whisper non è installato: lancia scripts/install-whisper.sh"
    MODEL="${WHISPER_MODEL:-$(read_env_var WHISPER_MODEL || true)}"
    [ -n "$MODEL" ] || MODEL="small"
    [[ "$MODEL" =~ ^[A-Za-z0-9._-]+$ ]] || die "WHISPER_MODEL non valido"
    if ! perl -e 'alarm shift @ARGV; exec @ARGV' "$LIMIT" "$VENV_PY" "$ROOT/scripts/transcribe_faster.py" "$REAL" \
         --lang "$LANG_CODE" --model "$MODEL" --models-dir "$ROOT/.local/models" >"$OUT/$NAME.txt" 2>"$LOG"; then
      tail -5 "$LOG" >&2
      die "faster-whisper ha dato errore o è scaduto il tempo (il modello '$MODEL' è stato scaricato con scripts/install-whisper.sh? vedi .local/logs/transcribe.log)"
    fi
    cat "$OUT/$NAME.txt"
    ;;
  *)
    die "STT_BACKEND non valido: $BACKEND (usa mlx oppure faster)"
    ;;
esac
