#!/usr/bin/env bash
# Measures the fixed context cost of one request, with the same flags the bot uses (see scripts/measure-context.py).
#   scripts/measure-context.sh [--legacy] [--runs N] [--no-report] [--json] [--label TEXT]
#   --legacy   measure the way the bot started before the settings were narrowed (permission mode and effort only)
# Uses the normal Claude Code login: it makes a few very small requests.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN

LEGACY=0; passthrough=()
for arg in "$@"; do
  case "$arg" in
    --legacy) LEGACY=1 ;;
    -h|--help) sed -n '2,5p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) passthrough+=("$arg") ;;
  esac
done

if [ "$LEGACY" -eq 1 ]; then
  flags=(--permission-mode manual --effort medium)
else
  build_bot_flags || exit 1
  flags=("${BOT_FLAGS[@]}")
fi
exec python3 "$ROOT/scripts/measure-context.py" ${passthrough[@]+"${passthrough[@]}"} -- "${flags[@]}"
