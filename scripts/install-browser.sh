#!/usr/bin/env bash
# Installs Playwright MCP (version pinned by the lockfile) and Playwright's Chromium,
# all inside the project folder (.local/): nothing global.
# Works on macOS and Linux (also Ubuntu ARM64).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v node >/dev/null || { echo "Node.js not found (version 20 or later is needed)." >&2; exit 1; }
node -e 'process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)' || { echo "Node.js 20 or later is needed." >&2; exit 1; }

mkdir -p .local/npm-cache .local/browsers
# --ignore-scripts: do not run the packages' install scripts; --cache: cache inside the project
npm ci --ignore-scripts --no-audit --no-fund --cache ./.local/npm-cache
PLAYWRIGHT_BROWSERS_PATH="$ROOT/.local/browsers" ./node_modules/.bin/playwright install chromium
echo "Done: Playwright MCP and Chromium installed in this folder."
echo "On Linux, if the browser does not start because of missing libraries, see deploy/oracle-guide.md (it needs sudo, you do it yourself)."
