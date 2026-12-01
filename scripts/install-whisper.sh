#!/usr/bin/env bash
# Installa il motore di trascrizione dei vocali che funziona su macOS e su Linux (anche Ubuntu ARM64):
# faster-whisper, in un ambiente Python dentro la cartella del progetto (.local/venv-whisper).
# Niente sudo, niente di globale. Scarica UNA volta il modello (circa 250 MB per "small"); poi funziona offline.
#   scripts/install-whisper.sh [modello]      modelli: tiny, base, small (default), medium, large-v3-turbo
# Il modello si può fissare anche nel .env con WHISPER_MODEL. Più grande = più preciso ma più lento.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

die() { echo "ERRORE: $*" >&2; exit 1; }

MODEL="${1:-$(read_env_var WHISPER_MODEL || true)}"
MODEL="${MODEL:-small}"
[[ "$MODEL" =~ ^(tiny|base|small|medium|large-v3|large-v3-turbo)$ ]] || die "modello non valido: $MODEL (tiny, base, small, medium, large-v3-turbo)"

# Le librerie hanno pacchetti già compilati per Python 3.10-3.13: cerco un interprete in questo intervallo
PY=""
for candidate in "${WHISPER_PYTHON:-}" python3.12 python3.13 python3.11 python3.10 python3; do
  [ -n "$candidate" ] || continue
  command -v "$candidate" >/dev/null 2>&1 || continue
  if "$candidate" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)' 2>/dev/null; then
    PY="$(command -v "$candidate")"; break
  fi
done
[ -n "$PY" ] || die "serve Python da 3.10 a 3.13 (Ubuntu: sudo apt-get install -y python3-venv; Mac: brew install python@3.12)"
echo "Uso $PY ($("$PY" --version 2>&1))"

"$PY" -m venv .local/venv-whisper || die "non riesco a creare l'ambiente Python (su Ubuntu serve: sudo apt-get install -y python3-venv)"
.local/venv-whisper/bin/python -m pip install --quiet --disable-pip-version-check -r scripts/requirements-whisper.txt
mkdir -p .local/models; chmod 700 .local .local/models

echo "Scarico il modello '$MODEL' (una volta sola)..."
.local/venv-whisper/bin/python scripts/transcribe_faster.py --download "$MODEL" --models-dir .local/models
echo "Fatto. Prova con: scripts/transcribe.sh <file-audio-in-.local/telegram/inbox>"
