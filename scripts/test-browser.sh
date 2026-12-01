#!/usr/bin/env bash
# Test del browser: claude -p apre un sito pubblico (example.com) con Playwright MCP.
# Non invia nulla su Telegram: stampa il risultato qui.
#
# Il modello può usare SOLO tre strumenti del browser (navigate, snapshot, close).
# Niente Bash, niente file, nessuna sessione salvata, nessun permesso richiesto (se serve altro, viene rifiutato).
# Nota: il profilo del browser è usato da una sola istanza alla volta: se il bot sta usando il browser, aspetta.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # solo per il PATH

# Solo il login normale di Claude Code (abbonamento), mai chiavi API (con -p verrebbero usate a pagamento).
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN

CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || true)}"
[ -n "$CLAUDE_BIN" ] || { echo "claude non trovato" >&2; exit 1; }
[ -d node_modules/@playwright/mcp ] || { echo "Manca Playwright MCP: lancia 'npm ci --ignore-scripts'" >&2; exit 1; }
[ -d .local/browsers ] || { echo "Manca il browser: lancia scripts/install-browser.sh" >&2; exit 1; }

mkdir -p .local/logs .local/browser-profile .local/browser-output
chmod 700 .local .local/logs .local/browser-profile
LOG=".local/logs/test-browser.log"

TOOLS=(mcp__playwright__browser_navigate mcp__playwright__browser_snapshot mcp__playwright__browser_close)

echo "Avvio il test del browser (può richiedere un minuto)..."
# perl alarm = limite di 4 minuti (macOS non ha "timeout")
perl -e 'alarm shift @ARGV; exec @ARGV' 240 "$CLAUDE_BIN" -p "$(cat tests/browser.prompt.md)" \
  --restricted --tools "" \
  --mcp-config .mcp.json --strict-mcp-config \
  --allowedTools "${TOOLS[@]}" \
  --permission-prompts none --no-session-persistence --disable-slash-commands \
  --effort low --output-format text 2>>"$LOG"
