#!/usr/bin/env bash
# Makes Gregario start by itself after a server reboot (user systemd service, no sudo).
#   deploy/install-systemd.sh            installs and starts
#   deploy/install-systemd.sh remove     deactivates and removes
# Before using it: do the first start by hand with scripts/bot.sh, to approve the trust prompts
# and the MCP consent: they are NOT forwarded to Telegram and the service would stay stuck there.
# To start the service even without an SSH login you need (once, with sudo, you run it):
#   sudo loginctl enable-linger "$USER"
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_DIR="$HOME/.config/systemd/user"
UNIT="$UNIT_DIR/gregario.service"

command -v systemctl >/dev/null || { echo "systemctl not found: Linux with systemd is needed." >&2; exit 1; }

if [ "${1:-}" = "remove" ]; then
  systemctl --user disable --now gregario.service 2>/dev/null || true
  rm -f "$UNIT"; systemctl --user daemon-reload
  echo "Service removed."
  exit 0
fi

mkdir -p "$UNIT_DIR"
ROOT="$ROOT" UNIT="$UNIT" python3 -I -c '
import os
root = os.environ["ROOT"]
t = open(root + "/deploy/gregario.service.template", encoding="utf-8").read()
open(os.environ["UNIT"], "w", encoding="utf-8").write(t.replace("__ROOT__", root))'
systemctl --user daemon-reload
systemctl --user enable --now gregario.service
systemctl --user --no-pager status gregario.service | head -6 || true
echo
echo "Check that starting after a reboot works: loginctl show-user \"\$USER\" | grep Linger  (it must say Linger=yes)"
