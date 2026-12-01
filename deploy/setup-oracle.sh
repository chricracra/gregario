#!/usr/bin/env bash
# Prepara Gregario su Ubuntu ARM64 (Oracle Cloud Always Free). Va lanciato dentro la cartella del progetto,
# come utente normale: NON usa sudo. Se serve qualcosa con sudo, te lo stampa e lo lanci tu.
#
# ATTENZIONE: scritto per Linux ARM64 e NON provato su Oracle (sviluppato su Mac). Leggilo prima di lanciarlo.
# Cosa fa: controlla i programmi di sistema; installa Node.js (LTS) e Bun nella tua home con controllo SHA256;
# installa Playwright MCP e Chromium dentro la cartella del progetto (scripts/install-browser.sh).
# Cosa NON fa: installare Claude Code, fare il login, creare il .env, installare il plugin Telegram.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

say()  { printf '\n== %s\n' "$*"; }
warn() { printf 'ATTENZIONE: %s\n' "$*" >&2; }
die()  { printf 'ERRORE: %s\n' "$*" >&2; exit 1; }

[ "$(uname -s)" = "Linux" ] || die "questo script è per Linux (sei su $(uname -s))."
[ "$(id -u)" -ne 0 ] || die "non lanciarlo come root: usa il tuo utente normale."

case "$(uname -m)" in
  aarch64|arm64) NODE_ARCH=arm64; BUN_ARCH=aarch64 ;;
  x86_64)        NODE_ARCH=x64;   BUN_ARCH=x64; warn "non sei su ARM64: continuo, ma lo script è pensato per ARM64." ;;
  *)             die "architettura non prevista: $(uname -m)" ;;
esac

say "1/5 Programmi di sistema"
PKGS="git curl unzip tmux python3 python3-venv xz-utils ca-certificates"
missing=()
for c in git curl unzip tmux python3 xz; do command -v "$c" >/dev/null 2>&1 || missing+=("$c"); done
python3 -c "import ensurepip" >/dev/null 2>&1 || missing+=("python3-venv")   # serve per i vocali (scripts/install-whisper.sh)
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Mancano: ${missing[*]}"
  echo "Installali tu (serve sudo):"
  echo "  sudo apt-get update && sudo apt-get install -y $PKGS"
  echo "Poi rilancia questo script."
  exit 1
fi
echo "ok"

mkdir -p "$HOME/.local/bin"
export PATH="$HOME/.local/bin:$PATH"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

verify_sha256() {  # uso: verify_sha256 <cartella> <file> <file-SHASUMS>
  (cd "$1" && grep -E "[[:space:]]\*?$2\$" "$3" | sha256sum -c -) || die "controllo SHA256 fallito per $2"
}

say "2/5 Node.js 20 o superiore"
if command -v node >/dev/null 2>&1 && node -e 'process.exit(parseInt(process.versions.node) >= 20 ? 0 : 1)'; then
  echo "ok ($(node --version))"
else
  ver="$(curl -fsSL https://nodejs.org/dist/index.json | python3 -I -c "import sys,json; print(next(r['version'] for r in json.load(sys.stdin) if r['lts']))")"
  file="node-$ver-linux-$NODE_ARCH.tar.xz"
  echo "Installo Node.js $ver (LTS) in ~/.local/node"
  curl -fsSL -o "$tmp/$file" "https://nodejs.org/dist/$ver/$file"
  curl -fsSL -o "$tmp/SHASUMS256.txt" "https://nodejs.org/dist/$ver/SHASUMS256.txt"
  verify_sha256 "$tmp" "$file" SHASUMS256.txt
  rm -rf "$HOME/.local/node"; mkdir -p "$HOME/.local/node"
  tar -xJf "$tmp/$file" -C "$HOME/.local/node" --strip-components=1
  for b in node npm npx; do ln -sf "$HOME/.local/node/bin/$b" "$HOME/.local/bin/$b"; done
  echo "ok ($(node --version))"
fi

say "3/5 Bun (serve al plugin Telegram)"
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
  warn "Claude Code non è installato. Installalo come da documentazione ufficiale (vedi deploy/oracle-guide.md):"
  echo "  curl -fsSL https://claude.ai/install.sh | bash        (senza sudo)"
  echo "Poi fai il login tu: lancia 'claude' e segui le istruzioni."
fi
[ -z "${ANTHROPIC_API_KEY:-}" ] || warn "ANTHROPIC_API_KEY è impostata in questa shell: gli script la scartano, ma toglila dal tuo profilo."

say "5/5 Playwright MCP e Chromium (dentro la cartella del progetto)"
"$ROOT/scripts/install-browser.sh"
echo "Librerie di sistema richieste da Chromium (le installi tu con sudo, se mancano):"
"$ROOT/node_modules/.bin/playwright" install-deps --dry-run chromium 2>&1 | tail -4 || true

cat <<EOF

Fatto. Prossimi passi (vedi deploy/oracle-guide.md):
  1. login di Claude Code (tu):            claude
  2. file .env con il token (tu):           nano .env     (poi: chmod 600 .env)
  3. plugin Telegram:                       claude plugin install telegram@claude-plugins-official --scope project
  4. primo avvio in primo piano:            scripts/bot.sh   (approva le finestre di fiducia e di consenso MCP)
  5. routine delle 8 (fuso orario!):        deploy/install-cron.sh
  6. vocali (facoltativo, circa 700 MB):      scripts/install-whisper.sh
EOF
