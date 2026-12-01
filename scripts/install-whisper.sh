#!/usr/bin/env bash
# Installs the voice transcription engine that works on macOS and Linux (also Ubuntu ARM64):
# faster-whisper, in a Python environment inside the project folder (.local/venv-whisper).
# No sudo, nothing global. Downloads the model ONCE (about 250 MB for "small"); then it works offline.
#   scripts/install-whisper.sh [model]      models: tiny, base, small (default), medium, large-v3-turbo
# The model can also be set in .env with WHISPER_MODEL. Bigger = more accurate but slower.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

die() { echo "ERROR: $*" >&2; exit 1; }

MODEL="${1:-$(read_env_var WHISPER_MODEL || true)}"
MODEL="${MODEL:-small}"
[[ "$MODEL" =~ ^(tiny|base|small|medium|large-v3|large-v3-turbo)$ ]] || die "invalid model: $MODEL (tiny, base, small, medium, large-v3-turbo)"

# The libraries have prebuilt packages for Python 3.10-3.13: I look for an interpreter in this range
PY=""
for candidate in "${WHISPER_PYTHON:-}" python3.12 python3.13 python3.11 python3.10 python3; do
  [ -n "$candidate" ] || continue
  command -v "$candidate" >/dev/null 2>&1 || continue
  if "$candidate" -c 'import sys; sys.exit(0 if (3, 10) <= sys.version_info[:2] <= (3, 13) else 1)' 2>/dev/null; then
    PY="$(command -v "$candidate")"; break
  fi
done
[ -n "$PY" ] || die "Python 3.10 to 3.13 is needed (Ubuntu: sudo apt-get install -y python3-venv; Mac: brew install python@3.12)"
echo "Using $PY ($("$PY" --version 2>&1))"

"$PY" -m venv .local/venv-whisper || die "cannot create the Python environment (on Ubuntu you need: sudo apt-get install -y python3-venv)"
.local/venv-whisper/bin/python -m pip install --quiet --disable-pip-version-check -r scripts/requirements-whisper.txt
mkdir -p .local/models; chmod 700 .local .local/models

echo "Downloading the model '$MODEL' (only once)..."
.local/venv-whisper/bin/python scripts/transcribe_faster.py --download "$MODEL" --models-dir .local/models
echo "Done. Try with: scripts/transcribe.sh <audio-file-in-.local/telegram/inbox>"
