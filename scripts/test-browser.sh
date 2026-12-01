#!/usr/bin/env bash
# Browser test: claude -p runs the "browser" subagent (.claude/agents/browser.md), which opens a public site (example.com)
# with Playwright MCP. It sends nothing on Telegram: it prints the result here.
#
# The model can use ONLY the browser tools of that subagent (navigate, find in page, snapshot, wait, close).
# No Bash, no files, no saved session, no permission asked (if anything else is needed, it is refused).
# Note: the browser profile is used by one instance at a time: if the bot is using the browser, wait.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"   # only for the PATH

# Only the normal Claude Code login (personal account), never API keys (with -p they would be used pay per use).
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN

CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || true)}"
[ -n "$CLAUDE_BIN" ] || { echo "claude not found" >&2; exit 1; }
[ -d node_modules/@playwright/mcp ] || { echo "Playwright MCP is missing: run 'npm ci --ignore-scripts'" >&2; exit 1; }
[ -d .local/browsers ] || { echo "The browser is missing: run scripts/install-browser.sh" >&2; exit 1; }

mkdir -p .local/logs .local/browser-profile .local/browser-output
chmod 700 .local .local/logs .local/browser-profile
LOG=".local/logs/test-browser.log"

TOOLS=(mcp__playwright__browser_navigate mcp__playwright__browser_snapshot mcp__playwright__browser_find_in_page mcp__playwright__browser_wait_for mcp__playwright__browser_close)

echo "Starting the browser test (it may take a minute)..."
# perl alarm = 4-minute limit (macOS has no "timeout")
perl -e 'alarm shift @ARGV; exec @ARGV' 240 "$CLAUDE_BIN" -p "$(cat tests/browser.prompt.md)" \
  --agent browser --setting-sources project,local \
  --allowedTools "${TOOLS[@]}" \
  --permission-prompts none --no-session-persistence \
  --effort low --model sonnet --output-format text 2>>"$LOG"
