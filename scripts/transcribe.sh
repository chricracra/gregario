#!/usr/bin/env bash
# Transcribes locally a voice message received on Telegram (no data leaves the computer, no API key).
#   scripts/transcribe.sh <audio-file> [language]      (language: 2-letter code, for example "en" or "it")
# Without a language it is detected automatically, or taken from STT_LANGUAGE in .env.
# Prints the text. Works only with files inside .local/telegram/inbox/ (where the plugin puts them):
# this way the command can be pre-approved without giving access to arbitrary files.
#
# Two engines, chosen automatically (or forced with STT_BACKEND in .env, or GREGARIO_STT_BACKEND):
#  - mlx    : Mac with Apple Silicon and mlx_whisper already installed (faster, uses the model in the Hugging Face cache)
#  - faster : faster-whisper in .local/venv-whisper, for Linux (also ARM64) and for any Mac: installed with scripts/install-whisper.sh
# Neither engine downloads anything while transcribing (offline).
# Optional variables in .env: STT_BACKEND, STT_LANGUAGE, WHISPER_MODEL (faster), MLX_WHISPER_BIN, MLX_WHISPER_MODEL (mlx).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

die() { echo "Transcription failed: $*" >&2; exit 1; }

FILE="${1:-}"
LANG_CODE="${2:-$(read_env_var STT_LANGUAGE || true)}"
[ -n "$FILE" ] || die "usage: scripts/transcribe.sh <audio-file> [language]"
[ -z "$LANG_CODE" ] || [[ "$LANG_CODE" =~ ^[a-z]{2}$ ]] || die "the language must be a 2-letter code (for example en)"
[ -f "$FILE" ] || die "file not found"
[ ! -L "$FILE" ] || die "I do not follow symbolic links"

# Only files in the plugin's inbox folder, and only audio formats
INBOX="$(cd "$ROOT/.local/telegram/inbox" 2>/dev/null && pwd -P)" || die "folder .local/telegram/inbox not found"
REAL="$(cd "$(dirname "$FILE")" && pwd -P)/$(basename "$FILE")"
case "$REAL" in "$INBOX"/*) ;; *) die "I can only transcribe files in .local/telegram/inbox/" ;; esac
ext="$(printf '%s' "${REAL##*.}" | tr '[:upper:]' '[:lower:]')"
case "$ext" in oga|ogg|opus|mp3|m4a|wav|aac|flac|webm|mp4) ;; *) die "not an audio format: .$ext" ;; esac

# --- engine choice ---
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
    die "no transcription engine installed. Run scripts/install-whisper.sh (works on Mac and Linux). Meanwhile ask to write the message as text."
  fi
fi

OUT="$ROOT/.local/transcripts"
mkdir -p "$OUT" "$ROOT/.local/logs"; chmod 700 "$ROOT/.local" "$OUT"
NAME="$(basename "${REAL%.*}")"
LOG="$ROOT/.local/logs/transcribe.log"
LIMIT=240          # seconds: a very long voice message must not block the bot

case "$BACKEND" in
  mlx)
    [ -n "$MLX" ] && [ -x "$MLX" ] || die "mlx_whisper not found (pip install mlx-whisper), or use scripts/install-whisper.sh"
    command -v ffmpeg >/dev/null 2>&1 || die "ffmpeg not found (brew install ffmpeg)"
    MODEL="${MLX_WHISPER_MODEL:-$(read_env_var MLX_WHISPER_MODEL || true)}"
    [ -n "$MODEL" ] || MODEL="mlx-community/whisper-large-v3-turbo"
    lang_args=(); [ -z "$LANG_CODE" ] || lang_args=(--language "$LANG_CODE")
    if ! HF_HUB_OFFLINE=1 perl -e 'alarm shift @ARGV; exec @ARGV' "$LIMIT" "$MLX" --model "$MODEL" ${lang_args[@]+"${lang_args[@]}"} \
         --output-format txt --output-dir "$OUT" --output-name "$NAME" "$REAL" >"$LOG" 2>&1; then
      tail -5 "$LOG" >&2
      die "mlx_whisper gave an error or ran out of time (is the model in the Hugging Face cache? see .local/logs/transcribe.log)"
    fi
    cat "$OUT/$NAME.txt"
    ;;
  faster)
    [ -x "$VENV_PY" ] || die "faster-whisper is not installed: run scripts/install-whisper.sh"
    MODEL="${WHISPER_MODEL:-$(read_env_var WHISPER_MODEL || true)}"
    [ -n "$MODEL" ] || MODEL="small"
    [[ "$MODEL" =~ ^[A-Za-z0-9._-]+$ ]] || die "invalid WHISPER_MODEL"
    lang_args=(); [ -z "$LANG_CODE" ] || lang_args=(--lang "$LANG_CODE")
    if ! perl -e 'alarm shift @ARGV; exec @ARGV' "$LIMIT" "$VENV_PY" "$ROOT/scripts/transcribe_faster.py" "$REAL" \
         ${lang_args[@]+"${lang_args[@]}"} --model "$MODEL" --models-dir "$ROOT/.local/models" >"$OUT/$NAME.txt" 2>"$LOG"; then
      tail -5 "$LOG" >&2
      die "faster-whisper gave an error or ran out of time (was the model '$MODEL' downloaded with scripts/install-whisper.sh? see .local/logs/transcribe.log)"
    fi
    cat "$OUT/$NAME.txt"
    ;;
  *)
    die "invalid STT_BACKEND: $BACKEND (use mlx or faster)"
    ;;
esac
