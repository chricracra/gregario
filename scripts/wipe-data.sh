#!/usr/bin/env bash
# Cancella i dati personali che Gregario ha salvato IN QUESTA CARTELLA (.local/).
# Mostra cosa cancella e chiede conferma. Non cancella nulla fuori dal progetto:
# per quello stampa i comandi, li lanci tu (vedi la sezione "Dati personali" del README).
#   scripts/wipe-data.sh            cancella allowlist Telegram, trascrizioni, profilo browser, output, log, stato e routine, memoria
#   scripts/wipe-data.sh --with-env cancella anche .env (poi revoca il token da @BotFather con /revoke)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

WITH_ENV=0; [ "${1:-}" = "--with-env" ] && WITH_ENV=1

targets=(.local/telegram .local/transcripts .local/browser-profile .local/browser-output .local/logs .local/state .local/routines .local/memoria.md)
[ "$WITH_ENV" -eq 1 ] && targets+=(.env)

echo "Sto per cancellare (se esistono):"
found=0
for t in "${targets[@]}"; do
  if [ -e "$t" ]; then echo "  - $ROOT/$t  ($(du -sh "$t" 2>/dev/null | cut -f1))"; found=1; fi
done
if [ "$found" -eq 0 ]; then echo "  (niente da cancellare)"; exit 0; fi

if tmux has-session -t gregario 2>/dev/null; then
  echo
  echo "ATTENZIONE: il bot è in esecuzione. Fermalo prima con scripts/stop.sh."
  exit 1
fi

echo
echo "Cancellando .local/telegram perdi l'allowlist: dovrai rifare il pairing."
read -r -p 'Per confermare scrivi CANCELLA: ' answer
[ "$answer" = "CANCELLA" ] || { echo "Annullato, non ho cancellato nulla."; exit 1; }

for t in "${targets[@]}"; do
  [ -e "$t" ] && rm -rf -- "$t" && echo "cancellato: $t"
done

cat <<'EOF'

Restano FUORI da questa cartella (cancellali tu se vuoi, vedi README):
  ~/.claude/projects/<cartella-del-progetto>/        trascrizioni delle sessioni del bot (contengono le chat)
  ~/Library/Caches/claude-cli-nodejs/<progetto>/      log di debug dei server MCP
  ~/Library/Caches/ms-playwright/b/                   piccoli file di registro del browser (solo percorsi)
  ~/Library/LaunchAgents/com.gregario.morning.plist   routine delle 8 (scripts/install-launchd.sh uninstall)
  Telegram: la chat con il bot (eliminala dall'app) e il token (@BotFather, /revoke)

Su Linux (server) le stesse cose stanno altrove: ~/.claude/projects/..., cache sotto ~/.cache/ (cartelle claude* e ms-playwright*),
login in ~/.claude/.credentials.json, routine con deploy/install-cron.sh remove e deploy/install-systemd.sh remove.
EOF
