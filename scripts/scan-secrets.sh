#!/usr/bin/env bash
# Secret scan with gitleaks: staged changes + project files + git history.
# Run it by hand or from the pre-commit hook (.githooks/pre-commit).
# Exits with an error if it finds something (or if gitleaks is missing): better to block than to let it pass.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if ! command -v gitleaks >/dev/null 2>&1; then
  echo "ERROR: gitleaks is not installed (brew install gitleaks)." >&2
  exit 2
fi

GL=(gitleaks --no-banner --redact)   # --redact: the secret is not printed in the results
fail=0

echo "[1/3] Staged changes..."
if ! "${GL[@]}" git --pre-commit --staged .; then fail=1; fi

echo "[2/3] Project files (excluding those ignored by git, e.g. .env)..."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git ls-files -z --cached --others --exclude-standard \
  | while IFS= read -r -d '' f; do [ -f "$f" ] && printf '%s\0' "$f"; done \
  | tar --null -T - -cf - 2>/dev/null | tar -xf - -C "$tmp"
if ! "${GL[@]}" dir "$tmp"; then fail=1; fi

echo "[3/3] Git history..."
if git rev-parse --verify HEAD >/dev/null 2>&1; then
  if ! "${GL[@]}" git .; then fail=1; fi
else
  echo "      (no commits yet: no history to check)"
fi

if [ "$fail" -ne 0 ]; then
  echo "SCAN FAILED: possible secrets found. Commit blocked." >&2
  exit 1
fi
echo "OK: no secrets found."
