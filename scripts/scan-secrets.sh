#!/usr/bin/env bash
# Scansione segreti con gitleaks: modifiche in staging + file del progetto + cronologia git.
# Si lancia a mano o dall'hook di pre-commit (.githooks/pre-commit).
# Esce con errore se trova qualcosa (o se gitleaks manca): meglio bloccare che far passare.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if ! command -v gitleaks >/dev/null 2>&1; then
  echo "ERRORE: gitleaks non è installato (brew install gitleaks)." >&2
  exit 2
fi

GL=(gitleaks --no-banner --redact)   # --redact: nei risultati il segreto non viene stampato
fail=0

echo "[1/3] Modifiche in staging..."
if ! "${GL[@]}" git --pre-commit --staged .; then fail=1; fi

echo "[2/3] File del progetto (esclusi quelli ignorati da git, es. .env)..."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git ls-files -z --cached --others --exclude-standard \
  | while IFS= read -r -d '' f; do [ -f "$f" ] && printf '%s\0' "$f"; done \
  | tar --null -T - -cf - 2>/dev/null | tar -xf - -C "$tmp"
if ! "${GL[@]}" dir "$tmp"; then fail=1; fi

echo "[3/3] Cronologia git..."
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  if ! "${GL[@]}" git .; then fail=1; fi
else
  echo "      (nessun commit ancora: niente cronologia da controllare)"
fi

if [ "$fail" -ne 0 ]; then
  echo "SCANSIONE FALLITA: trovati possibili segreti. Commit bloccato." >&2
  exit 1
fi
echo "OK: nessun segreto trovato."
