#!/usr/bin/env bash
# Installs Node.js (LTS) and Bun in YOUR home folder (~/.local), on Linux, without sudo. Each download is checked against the
# SHA256 list published next to it. Used by scripts/setup.sh; you can also run it by hand.
#   scripts/install-runtimes.sh
# It skips what is already installed (Node.js 20 or newer, Bun). It does not touch the system.
#
# Tested on Ubuntu 26.04 x86_64 (WSL2); written for ARM64 as well (Oracle Cloud Always Free), not tried there.
# GREGARIO_OS and GREGARIO_ARCH exist only for the automatic tests.
set -euo pipefail

say()  { printf '\n== %s\n' "$*"; }
die()  { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

OS="${GREGARIO_OS:-$(uname -s)}"
ARCH="${GREGARIO_ARCH:-$(uname -m)}"
[ "$OS" = "Linux" ] || die "this script is for Linux (you are on $OS): on a Mac use Homebrew (brew install node bun)."
[ "$(id -u)" -ne 0 ] || die "do not run it as root: use your normal user."

case "$ARCH" in
  aarch64|arm64) NODE_ARCH=arm64; BUN_ARCH=aarch64 ;;
  x86_64)        NODE_ARCH=x64;   BUN_ARCH=x64 ;;
  *)             die "unexpected architecture: $ARCH" ;;
esac

for tool in curl tar xz unzip python3; do
  command -v "$tool" >/dev/null 2>&1 || die "$tool is missing: install it first (sudo apt-get install -y curl xz-utils unzip python3)."
done

mkdir -p "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

verify_sha256() {  # usage: verify_sha256 <folder> <file> <SHASUMS-file>
  local check
  if command -v sha256sum >/dev/null 2>&1; then check="sha256sum -c -"; else check="shasum -a 256 -c -"; fi
  # shellcheck disable=SC2086  # $check is one of the two fixed commands above
  (cd "$1" && grep -E "[[:space:]]\*?$2\$" "$3" | $check) || die "SHA256 check failed for $2"
}

say "Node.js 20 or later"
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

say "Bun (needed by the Telegram plugin)"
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

echo
echo "Installed in $HOME/.local/bin. On Ubuntu a new terminal finds it by itself; if yours does not, add this line to ~/.bashrc:"
# shellcheck disable=SC2016  # intended: the owner copies the line as it is, $HOME must stay written like this
echo '  export PATH="$HOME/.local/bin:$PATH"'
