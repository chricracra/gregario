#!/usr/bin/env bash
# Kept so that older guides keep working. Everything this script used to do is now part of scripts/setup.sh, which works on
# macOS, on Ubuntu (a server, or Windows through WSL2) and on other Linux systems:
#   Node.js and Bun in your home folder (scripts/install-runtimes.sh), Claude Code, the browser, the system libraries Chromium needs.
# It still never uses sudo: it prints the commands and waits for you to run them.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "deploy/setup-oracle.sh is now scripts/setup.sh: starting it."
exec "$ROOT/scripts/setup.sh" "$@"
