#!/usr/bin/env bash
# Reads on stdin the output of `playwright install-deps --dry-run chromium` and says what to do about the system libraries
# Chromium needs on Linux: how many are missing and the exact command to install them (it needs sudo: you run it yourself).
#   ./node_modules/.bin/playwright install-deps --dry-run chromium 2>&1 | deploy/chromium-libs-hint.sh /path/to/gregario
# Used by deploy/setup-oracle.sh. It installs nothing.
set -euo pipefail

ROOT="${1:-.}"
text="$(cat)"          # captured first: never `command | grep -q` under pipefail (the writer can get SIGPIPE and the test fails at random)

count="$(sed -n 's/^Missing system dependencies (\([0-9][0-9]*\)).*/\1/p' <<<"$text" | head -n 1)"
if [ -n "$count" ]; then
  echo "$count system libraries are missing for Chromium (fonts, graphics and audio libraries, from Ubuntu's own repositories)."
  echo "Install them yourself (it needs sudo; the first run downloads about 100 MB):"
  echo "  cd \"$ROOT\" && sudo env \"PATH=\$PATH\" ./node_modules/.bin/playwright install-deps chromium"
  echo "The full list: ./node_modules/.bin/playwright install-deps --dry-run chromium"
elif grep -q 'All system dependencies are installed' <<<"$text"; then
  echo "ok: all the system libraries Chromium needs are installed"
else
  echo "Could not tell which system libraries are missing. Check by hand:"
  echo "  cd \"$ROOT\" && ./node_modules/.bin/playwright install-deps --dry-run chromium"
fi
