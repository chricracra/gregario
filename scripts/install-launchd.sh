#!/usr/bin/env bash
# Gestisce su macOS (launchd) la routine delle 8 ("morning", default) e il controllo periodico delle
# routine create da Telegram ("tick", ogni 5 minuti).
#   scripts/install-launchd.sh install [morning|tick]     genera il plist dal modello e lo attiva
#   scripts/install-launchd.sh run [morning|tick]         lo lancia subito tramite launchd (per provarlo)
#   scripts/install-launchd.sh status [morning|tick]      mostra lo stato
#   scripts/install-launchd.sh uninstall [morning|tick]   disattiva e rimuove
# Scrive in ~/Library/LaunchAgents (fuori dal progetto): lancialo solo dopo aver dato il tuo ok.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
JOB="${2:-morning}"
[[ "$JOB" =~ ^(morning|tick)$ ]] || { echo "Lavoro non valido: $JOB (usa morning oppure tick)" >&2; exit 2; }
LABEL="com.gregario.$JOB"
TEMPLATE="$ROOT/launchd/$LABEL.plist.template"
GENERATED="$ROOT/launchd/$LABEL.plist"          # ignorato da git (contiene percorsi personali)
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

case "${1:-}" in
  install)
    CLAUDE_BIN="$(command -v claude || true)"
    [ -n "$CLAUDE_BIN" ] || { echo "claude non trovato nel PATH" >&2; exit 1; }
    mkdir -p "$ROOT/.local/logs" "$HOME/Library/LaunchAgents"
    ROOT="$ROOT" CLAUDE_BIN="$CLAUDE_BIN" HOME_DIR="$HOME" TEMPLATE="$TEMPLATE" GENERATED="$GENERATED" python3 -I - <<'PY'
import os
from xml.sax.saxutils import escape
claude = os.environ["CLAUDE_BIN"]
path = ":".join(dict.fromkeys([os.path.dirname(claude), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]))
text = open(os.environ["TEMPLATE"], encoding="utf-8").read()
for k, v in {"__ROOT__": os.environ["ROOT"], "__CLAUDE_BIN__": claude, "__PATH__": path}.items():
    text = text.replace(k, escape(v))
open(os.environ["GENERATED"], "w", encoding="utf-8").write(text)
PY
    plutil -lint "$GENERATED"
    cp "$GENERATED" "$TARGET"
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$DOMAIN" "$TARGET"
    echo "Attivato '$JOB' ($TARGET)"
    ;;
  run)
    launchctl kickstart -k "$DOMAIN/$LABEL"
    echo "'$JOB' avviato da launchd. Controlla i log in .local/logs/ oppure /stato."
    ;;
  status)
    launchctl print "$DOMAIN/$LABEL" 2>&1 | grep -E "state|last exit code|runs|program|Hour|Minute" || echo "Non attiva."
    ;;
  uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$TARGET" "$GENERATED"
    echo "'$JOB' rimosso."
    ;;
  *)
    echo "Uso: scripts/install-launchd.sh {install|run|status|uninstall} [morning|tick]" >&2
    exit 2
    ;;
esac
