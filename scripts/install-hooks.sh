#!/usr/bin/env bash
# Attiva gli hook git del progetto (solo per questo repository).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
chmod +x .githooks/pre-commit scripts/*.sh
git config core.hooksPath .githooks
echo "Hook attivato: ogni commit passa prima da scripts/scan-secrets.sh"
