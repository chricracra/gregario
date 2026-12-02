#!/usr/bin/env bash
# Prepares Gregario on Ubuntu ARM64 (Oracle Cloud Always Free). Run it inside the project folder,
# as a normal user: it does NOT use sudo. If something needs sudo, it prints it and you run it yourself.
#
# WARNING: written for Linux ARM64 and NOT tested on Oracle (developed on a Mac). Read it before running it.
# What it does: checks the system programs; installs Node.js (LTS) and Bun in your home with a SHA256 check;
# installs Playwright MCP and Chromium inside the project folder (scripts/install-browser.sh).
# What it does NOT do: install Claude Code, log in, create .env, install the Telegram plugin.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

say()  { printf '\n== %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die()  { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Linux" ] || die "this script is for Linux (you are on $(uname -s))."
[ "$(id -u)" -ne 0 ] || die "do not run it as root: use your normal user."

case "$(uname -m)" in
  aarch64|arm64) NODE_ARCH=arm64; BUN_ARCH=aarch64 ;;
  x86_64)        NODE_ARCH=x64;   BUN_ARCH=x64; warn "you are not on ARM64: continuing, but the script is meant for ARM64." ;;
  *)             die "unexpected architecture: $(uname -m)" ;;
esac

say "1/5 System programs"
PKGS="git curl unzip tmux python3 python3-venv xz-utils ca-certificates"
missing=()
for c in git curl unzip tmux python3 xz; do command -v "$c" >/dev/null 2>&1 || missing+=("$c"); done
python3 -c "import ensurepip" >/dev/null 2>&1 || missing+=("python3-venv")   # needed for voice messages (scripts/install-whisper.sh)
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Missing: ${missing[*]}"
  echo "Install them yourself (needs sudo):"
  echo "  sudo apt-get update && sudo apt-get install -y $PKGS"
  echo "Then run this script again."
  exit 1
fi
echo "ok"

mkdir -p "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

verify_sha256() {  # usage: verify_sha256 <folder> <file> <SHASUMS-file>
  (cd "$1" && grep -E "[[:space:]]\*?$2\$" "$3" | sha256sum -c -) || die "SHA256 check failed for $2"
}

say "2/5 Node.js 20 or later"
if command -v node >/dev/null 2>&1 && node -e 'process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)'; then
  echo "ok ($(node --version))"
else
  ver="$(curl -fsSL https://nodejs.org/dist/index.json | python3 -I -c "import sys,json; print(next(r['version'] for r in json.load(sys.stdin) if r['lts']))")"
  file="node-$ver-linux-$NODE_ARCH.tar.xz"
  echo "Installing Node.js $ver (LTS) in ~/.local/node"
  curl -fsSL -o "$tmp/$file" "https://nodejs.org/dist/$ver/$file"
  curl -fsSL -o "$tmp/SHASUMS256.txt" "https://nodejs.org/dist/$ver/SHASUMS256.txt"
  verify_sha256 "$tmp" "$file" SHASUMS256.txt
  rm -rf "$HOME/.local/node"; mkdir -p "$HOME/.local/node"
  tar -xJf "$tmp/$file" -C "$HOME/.local/node" --strip-components=1
  for b in node npm npx; do ln -sf "$HOME/.local/node/bin/$b" "$HOME/.local/bin/$b"; done
  echo "ok ($(node --version))"
fi

say "3/5 Bun (needed by the Telegram plugin)"
if command -v bun >/dev/null 2>&1; then
  echo "ok ($(bun --version))"
else
  file="bun-linux-$BUN_ARCH.zip"
  base="https://github.com/oven-sh/bun/releases/latest/download"
  curl -fsSL -o "$tmp/$file" "$base/$file"
  curl -fsSL -o "$tmp/SHASUMS256.txt" "$base/SHASUMS256.txt"
  verify_sha256 "$tmp" "$file" SHASUMS256.txt
  unzip -q -o "$tmp/$file" -d "$tmp"
  install -m 755 "$tmp/bun-linux-$BUN_ARCH/bun" "$HOME/.local/bin/bun"
  echo "ok ($(bun --version))"
fi

say "4/5 Claude Code"
if command -v claude >/dev/null 2>&1; then
  echo "ok ($(claude --version 2>/dev/null | head -1))"
else
  warn "Claude Code is not installed. Install it as per the official documentation (see deploy/oracle-guide.md):"
  echo "  curl -fsSL https://claude.ai/install.sh | bash        (without sudo)"
  echo "Then log in yourself: run 'claude' and follow the instructions."
fi
[ -z "${ANTHROPIC_API_KEY:-}" ] || warn "ANTHROPIC_API_KEY is set in this shell: the scripts discard it, but remove it from your profile."

say "5/5 Playwright MCP and Chromium (inside the project folder)"
"$ROOT/scripts/install-browser.sh"
echo "System libraries Chromium needs:"
deps_check="$("$ROOT/node_modules/.bin/playwright" install-deps --dry-run chromium 2>&1 || true)"
"$ROOT/deploy/chromium-libs-hint.sh" "$ROOT" <<<"$deps_check"

cat <<EOF

Done. Next steps (see deploy/oracle-guide.md):
  1. Claude Code login (you):               claude
  2. .env file with the token (you):        nano .env     (then: chmod 600 .env)
  3. Telegram plugin:                       claude plugin install telegram@claude-plugins-official --scope project
  4. first start in the foreground:         scripts/bot.sh   (approve the folder trust prompt)
  5. the 8 o'clock routine (time zone!):    deploy/install-cron.sh
  6. voice messages (optional, ~700 MB):    scripts/install-whisper.sh
EOF
