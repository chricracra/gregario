#!/usr/bin/env bash
# Manages on macOS (launchd) the 8 o'clock routine ("morning", default) and the periodic check of the
# routines created from Telegram ("tick", every 5 minutes).
#   scripts/install-launchd.sh install [morning|tick]     generates the plist from the template and activates it
#   scripts/install-launchd.sh run [morning|tick]         starts it right away through launchd (to try it)
#   scripts/install-launchd.sh status [morning|tick]      shows the status
#   scripts/install-launchd.sh uninstall [morning|tick]   deactivates and removes it
# Writes to ~/Library/LaunchAgents (outside the project): run it only after giving your ok.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
JOB="${2:-morning}"
[[ "$JOB" =~ ^(morning|tick)$ ]] || { echo "Invalid job: $JOB (use morning or tick)" >&2; exit 2; }
LABEL="com.gregario.$JOB"
TEMPLATE="$ROOT/launchd/$LABEL.plist.template"
GENERATED="$ROOT/launchd/$LABEL.plist"          # ignored by git (contains personal paths)
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

case "${1:-}" in
  install)
    CLAUDE_BIN="$(command -v claude || true)"
    [ -n "$CLAUDE_BIN" ] || { echo "claude not found in the PATH" >&2; exit 1; }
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
    echo "Activated '$JOB' ($TARGET)"
    ;;
  run)
    launchctl kickstart -k "$DOMAIN/$LABEL"
    echo "'$JOB' started by launchd. Check the logs in .local/logs/ or write /info to the bot."
    ;;
  status)
    launchctl print "$DOMAIN/$LABEL" 2>&1 | grep -E "state|last exit code|runs|program|Hour|Minute" || echo "Not active."
    ;;
  uninstall)
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$TARGET" "$GENERATED"
    echo "'$JOB' removed."
    ;;
  *)
    echo "Usage: scripts/install-launchd.sh {install|run|status|uninstall} [morning|tick]" >&2
    exit 2
    ;;
esac
