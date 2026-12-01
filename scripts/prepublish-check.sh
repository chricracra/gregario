#!/usr/bin/env bash
# Controllo da fare PRIMA di rendere pubblico il repository. Non cambia nulla.
#   scripts/prepublish-check.sh [--skip-tests] [--skip-gitleaks]
#
# Cerca i TUOI dati personali nei file tracciati e in tutta la cronologia, ma non stampa mai il valore trovato:
# dice solo "etichetta: trovato in N file e in M commit". Le voci da cercare vengono dalla tua configurazione locale
# (nome ed email globali di git, nome utente e cartella home, ID Telegram, token del bot) più un elenco tuo facoltativo
# in .local/personal-patterns.txt (una voce per riga, formato "etichetta: testo" oppure solo "testo").
# Esce con 1 se trova problemi (✘). Gli avvisi (!) vanno guardati ma non bloccano.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

SKIP_TESTS=0; SKIP_GL=0
for arg in "$@"; do
  case "$arg" in
    --skip-tests) SKIP_TESTS=1 ;;
    --skip-gitleaks) SKIP_GL=1 ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "Opzione non riconosciuta: $arg" >&2; exit 2 ;;
  esac
done

problems=0; warnings=0; oks=0
ok()      { printf '✔ %s\n' "$1"; oks=$((oks + 1)); }
warn()    { printf '! %s\n' "$1"; [ -z "${2:-}" ] || printf '    → %s\n' "$2"; warnings=$((warnings + 1)); }
bad()     { printf '✘ %s\n' "$1"; [ -z "${2:-}" ] || printf '    → %s\n' "$2"; problems=$((problems + 1)); }
section() { printf '\n== %s ==\n' "$1"; }

echo "Gregario: controllo prima della pubblicazione"

# ---------------------------------------------------------------- 1. repository
section "Repository"
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  bad "questa cartella non è un repository git"; echo; echo "Riepilogo: 1 problema."; exit 1
fi
if [ -z "$(git status --porcelain)" ]; then
  ok "nessuna modifica non salvata"
else
  warn "ci sono modifiche non salvate: il controllo guarda solo ciò che è già in git" "salva con un commit, poi rilancia"
fi
if git rev-parse HEAD >/dev/null 2>&1; then
  ok "$(git rev-list --count --all) commit, $(git ls-files | wc -l | tr -d ' ') file tracciati"
else
  bad "nessun commit"; echo; echo "Riepilogo: 1 problema."; exit 1
fi

# ---------------------------------------------------------------- 2. file che non devono essere in git
section "File che non devono essere tracciati"
forbidden='^\.env$|^\.env\.(local|prod|production|dev|development|staging)|^\.local/|settings\.local\.json$|^launchd/[^/]*\.plist$|^node_modules/|^\.claude/skills/u-|\.log$|\.(pem|key|p12)$'
found="$(git ls-files | grep -E "$forbidden" || true)"
if [ -z "$found" ]; then
  ok "nessun .env, dato locale, chiave o log tracciato"
else
  while IFS= read -r file; do bad "tracciato da git: $file" "git rm --cached \"$file\" e aggiungilo a .gitignore"; done <<<"$found"
fi

# ---------------------------------------------------------------- 3. segreti
section "Segreti (gitleaks)"
if [ "$SKIP_GL" -eq 1 ]; then
  warn "scansione dei segreti saltata (--skip-gitleaks)"
elif ! command -v gitleaks >/dev/null 2>&1; then
  bad "gitleaks non è installato: non posso controllare i segreti" "brew install gitleaks (Mac)"
elif "$ROOT/scripts/scan-secrets.sh" >/dev/null 2>&1; then
  ok "nessun segreto nei file né nella cronologia"
else
  bad "gitleaks ha trovato possibili segreti" "lancia scripts/scan-secrets.sh per i dettagli"
fi

# ---------------------------------------------------------------- 4. dati personali
section "Dati personali (nei file e in tutta la cronologia)"
PATTERNS="$(mktemp)"
trap 'rm -f "$PATTERNS"' EXIT
chmod 600 "$PATTERNS"
add_pattern() {   # add_pattern "etichetta" "valore"
  [ "${#2}" -ge 3 ] || return 0
  printf '%s\t%s\n' "$1" "$2" >> "$PATTERNS"
}
gname="$(git config --global user.name 2>/dev/null || true)"; lname="$(git config --local user.name 2>/dev/null || true)"
gmail="$(git config --global user.email 2>/dev/null || true)"; lmail="$(git config --local user.email 2>/dev/null || true)"
[ "$gname" = "$lname" ] || add_pattern "nome in git (globale)" "$gname"
[ "$gmail" = "$lmail" ] || add_pattern "email in git (globale)" "$gmail"
case "$lmail" in *@users.noreply.github.com|"") ;; *) add_pattern "email in git (di questo repository)" "$lmail" ;; esac
user="${USER:-$(id -un 2>/dev/null || true)}"
case "$user" in root|admin|ubuntu|ec2-user|user|runner) ;; *) add_pattern "nome utente del computer" "$user" ;; esac
add_pattern "cartella home" "${HOME:-}"
host="$(hostname -s 2>/dev/null || true)"
case "$host" in localhost|"") ;; *) add_pattern "nome del computer" "$host" ;; esac
if [ -f .local/telegram/access.json ]; then
  while IFS= read -r tid; do add_pattern "ID Telegram" "$tid"; done < <(python3 -I -c "
import json
for x in json.load(open('.local/telegram/access.json')).get('allowFrom', []): print(x)" 2>/dev/null || true)
fi
add_pattern "ID Telegram (.env)" "$(read_env_var TELEGRAM_CHAT_ID || true)"
add_pattern "token del bot" "$(read_env_var TELEGRAM_BOT_TOKEN || true)"
extra=0
if [ -f .local/personal-patterns.txt ]; then
  while IFS= read -r line; do
    [ -n "${line// }" ] || continue
    case "$line" in "#"*) continue ;; esac
    extra=$((extra + 1))
    if [[ "$line" == *": "* ]]; then add_pattern "tua voce (${line%%: *})" "${line#*: }"; else add_pattern "tua voce n.$extra" "$line"; fi
  done < .local/personal-patterns.txt
fi

# shellcheck disable=SC2016  # voluto: il $ dentro le parentesi quadre di sed è un carattere letterale da proteggere
escape_ere() { printf '%s' "$1" | sed 's/[][\.*^$(){}?+|/]/\\&/g'; }
checked=0; hits=0; labels=""
while IFS=$'\t' read -r label value; do
  [ -n "$value" ] || continue
  checked=$((checked + 1)); labels="${labels:+$labels, }$label"
  re="(^|[^[:alnum:]_])$(escape_ere "$value")([^[:alnum:]_]|\$)"
  nfiles="$(git grep -I -l -E "$re" -- . ':!package-lock.json' 2>/dev/null | wc -l | tr -d ' ')"
  ncommits="$(git log --all --oneline -G"$re" 2>/dev/null | wc -l | tr -d ' ')"
  nmsgs="$(git log --all --oneline -E --grep="$re" 2>/dev/null | wc -l | tr -d ' ')"
  if [ "$nfiles" -gt 0 ] || [ "$ncommits" -gt 0 ] || [ "$nmsgs" -gt 0 ]; then
    hits=$((hits + 1))
    bad "$label: trovato in $nfiles file, in $ncommits commit della cronologia e in $nmsgs messaggi di commit (valore non mostrato)" \
        "$( [ "$nfiles" -gt 0 ] && echo "toglilo dai file; " )$( { [ "$ncommits" -gt 0 ] || [ "$nmsgs" -gt 0 ]; } && echo "se è nella cronologia serve riscriverla (git filter-repo) oppure pubblicare un repository nuovo senza cronologia" )"
  fi
done < "$PATTERNS"
if [ "$checked" -eq 0 ]; then
  warn "nessuna voce personale da cercare" "scrivi le tue (nome, città, email...) in .local/personal-patterns.txt, una per riga"
elif [ "$hits" -eq 0 ]; then
  ok "controllate $checked voci personali, nessuna trovata ($labels)"
fi
[ -f .local/personal-patterns.txt ] || printf '  (suggerimento: aggiungi le tue voci in .local/personal-patterns.txt, per esempio città, cognome, email secondaria)\n'

# controlli generici: indirizzi email, percorsi personali, token con il formato di Telegram
# Ricerca letterale veloce, poi l'espressione solo sulle righe corte: su una riga lunghissima (file minimizzati, 1 MB)
# l'espressione per le email impiegherebbe ore.
emails="$(git grep -I -n -F '@' -- . ':!package-lock.json' ':!tests' 2>/dev/null | awk 'length($0) < 400' \
  | grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' | grep -viE 'noreply|example\.|@anthropic\.com|git@github\.com' | cut -d: -f1,2 || true)"
if [ -n "$emails" ]; then warn "indirizzi email nei file ($(printf '%s\n' "$emails" | wc -l | tr -d ' ')): $(printf '%s\n' "$emails" | head -5 | tr '\n' ' ')" "controlla che non siano tuoi"; else ok "nessun indirizzo email nei file"; fi
paths="$(git grep -I -n -F -e '/Users/' -e '/home/' -- . ':!package-lock.json' ':!tests' 2>/dev/null | awk 'length($0) < 400' \
  | grep -E '/(Users|home)/[a-z][a-z0-9_.-]+/' | cut -d: -f1,2 || true)"
if [ -n "$paths" ]; then warn "percorsi personali nei file: $(printf '%s\n' "$paths" | head -5 | tr '\n' ' ')" "usa percorsi relativi o segnaposto"; else ok "nessun percorso personale nei file"; fi
tokens="$(git grep -I -n -E '[0-9]{8,10}:[A-Za-z0-9_-]{35}' -- . ':!package-lock.json' ':!tests' 2>/dev/null | cut -d: -f1,2 || true)"
if [ -n "$tokens" ]; then bad "qualcosa con il formato di un token Telegram: $(printf '%s\n' "$tokens" | head -3 | tr '\n' ' ')" "toglilo e revoca il token con @BotFather"; else ok "nessun token con il formato di Telegram"; fi

# ---------------------------------------------------------------- 5. autori dei commit
section "Autori dei commit"
bad_mail=0
while IFS= read -r mail; do
  [ -n "$mail" ] || continue
  case "$mail" in *@users.noreply.github.com|noreply@github.com) ;; *) bad_mail=$((bad_mail + 1)) ;; esac
done < <(git log --all --format='%ae%n%ce' | sort -u)
if [ "$bad_mail" -eq 0 ]; then
  ok "tutti i commit usano un indirizzo noreply di GitHub"
else
  bad "$bad_mail indirizzi email non anonimi tra gli autori dei commit" "git config user.email <id>+<utente>@users.noreply.github.com; i commit vecchi vanno riscritti (git filter-repo)"
fi
if [ -n "$gname" ] && [ "$gname" != "$lname" ] && git log --all --format='%an%n%cn' | sort -u | grep -qxF "$gname"; then
  bad "il tuo nome in git (globale) compare come autore di alcuni commit" "usa nome e email solo per questo repository: git config user.name <utente>"
else
  ok "nessun nome reale tra gli autori"
fi

# ---------------------------------------------------------------- 6. file grandi
section "Dimensione"
big="$(git rev-list --objects --all | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \
  | awk '$1=="blob" && $2>1048576 {print $3}' | sort -u || true)"
if [ -z "$big" ]; then ok "nessun file sopra 1 MB nella cronologia"; else warn "file sopra 1 MB nella cronologia: $(printf '%s\n' "$big" | head -3 | tr '\n' ' ')" "di solito non devono stare in git"; fi

# ---------------------------------------------------------------- 7. file richiesti
section "File di un repository pubblico"
for required in LICENSE README.md SECURITY.md CONTRIBUTING.md THIRD_PARTY.md .gitignore .env.example .github/workflows/ci.yml; do
  if git ls-files --error-unmatch "$required" >/dev/null 2>&1; then ok "$required"; else bad "manca $required"; fi
done
if git ls-files --error-unmatch .env.example >/dev/null 2>&1; then
  with_values="$(git show HEAD:.env.example 2>/dev/null | grep -E '^[A-Za-z_][A-Za-z0-9_]*=.+' || true)"
  if [ -z "$with_values" ]; then ok ".env.example senza valori"; else bad ".env.example contiene valori" "devono restare vuoti"; fi
fi
if git show HEAD:README.md 2>/dev/null | grep -qi "avvertenz"; then ok "il README ha le avvertenze"; else warn "il README non ha una sezione di avvertenze"; fi
if git show HEAD:README.md 2>/dev/null | grep -qi "uso responsabile"; then ok "il README ha la sezione sull'uso responsabile e i termini"; else bad "il README non ha la sezione \"Uso responsabile e termini\"" "serve prima di invitare altri a usarlo"; fi
if git show HEAD:.github/workflows/ci.yml 2>/dev/null | grep -qE 'uses: .+@[0-9a-f]{40}'; then
  if git show HEAD:.github/workflows/ci.yml | grep -E 'uses:' | grep -vqE '@[0-9a-f]{40}'; then warn "nella CI ci sono azioni non fissate per codice del commit"; else ok "azioni della CI fissate per codice del commit"; fi
fi

# ---------------------------------------------------------------- 8. test
section "Test"
if [ "$SKIP_TESTS" -eq 1 ]; then
  warn "test saltati (--skip-tests)"
elif "$ROOT/tests/run.sh" >/dev/null 2>&1; then
  ok "sintassi, shellcheck e test passano"
else
  bad "i test non passano" "lancia tests/run.sh per i dettagli"
fi

# ---------------------------------------------------------------- 9. GitHub
section "GitHub"
if command -v gh >/dev/null 2>&1 && vis="$(gh repo view --json visibility,url -q '.visibility + " " + .url' 2>/dev/null)" && [ -n "$vis" ]; then
  printf 'i il repository è: %s\n' "$vis"
else
  printf 'i non riesco a leggere la visibilità su GitHub (gh non configurato o nessun repository remoto)\n'
fi

# ---------------------------------------------------------------- fine
cat <<'EOF'

Da fare A MANO prima di renderlo pubblico (non si possono controllare da qui):
 - Leggi tu i termini di Anthropic (e di Telegram), come dice la sezione "Uso responsabile e termini" del README: possono cambiare e il README non li sostituisce.
 - Attiva la verifica in due passaggi sul tuo account GitHub.
 - Rileggi README e SECURITY.md con gli occhi di uno sconosciuto.
 - Quando è tutto a posto: gh repo edit --visibility public --accept-visibility-change-consequences
 - Dopo: su GitHub, Settings > Code security, attiva "Private vulnerability reporting" e la protezione dai segreti (secret scanning, push protection).
EOF
printf '\nRiepilogo: %d ok, %d avvisi, %d problemi.\n' "$oks" "$warnings" "$problems"
if [ "$problems" -gt 0 ]; then echo "Sistema i problemi (✘) e rilancia scripts/prepublish-check.sh."; exit 1; fi
exit 0
