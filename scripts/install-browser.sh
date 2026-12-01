#!/usr/bin/env bash
# Installa Playwright MCP (versione bloccata dal lockfile) e il Chromium di Playwright,
# tutto dentro la cartella del progetto (.local/): niente di globale.
# Funziona su macOS e su Linux (anche Ubuntu ARM64).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v node >/dev/null || { echo "Node.js non trovato (serve la versione 20 o superiore)." >&2; exit 1; }
node -e 'process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)' || { echo "Serve Node.js 20 o superiore." >&2; exit 1; }

mkdir -p .local/npm-cache .local/browsers
# --ignore-scripts: non eseguire script di installazione dei pacchetti; --cache: cache dentro il progetto
npm ci --ignore-scripts --no-audit --no-fund --cache ./.local/npm-cache
PLAYWRIGHT_BROWSERS_PATH="$ROOT/.local/browsers" ./node_modules/.bin/playwright install chromium
echo "Fatto: Playwright MCP e Chromium installati in questa cartella."
echo "Su Linux, se il browser non parte per librerie mancanti, vedi deploy/oracle-guide.md (serve sudo, lo fai tu)."
