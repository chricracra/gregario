#!/usr/bin/env bash
# Check to run BEFORE making the repository public. It changes nothing.
#   scripts/prepublish-check.sh [--skip-tests] [--skip-gitleaks]
#
# It looks for YOUR personal data in the tracked files and in the whole history, but never prints the value found:
# it only says "label: found in N files and in M commits". The entries to look for come from your local configuration
# (global git name and email, user name and home folder, Telegram ID, bot token) plus an optional list of yours
# in .local/personal-patterns.txt (one entry per line, format "label: text" or just "text").
# Exits with 1 if it finds problems (✘). Warnings (!) must be looked at but do not block.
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
    *) echo "Unrecognized option: $arg" >&2; exit 2 ;;
  esac
done

problems=0; warnings=0; oks=0
ok()      { printf '✔ %s\n' "$1"; oks=$((oks + 1)); }
warn()    { printf '! %s\n' "$1"; [ -z "${2:-}" ] || printf '    → %s\n' "$2"; warnings=$((warnings + 1)); }
bad()     { printf '✘ %s\n' "$1"; [ -z "${2:-}" ] || printf '    → %s\n' "$2"; problems=$((problems + 1)); }
section() { printf '\n== %s ==\n' "$1"; }

echo "Gregario: check before publication"

# ---------------------------------------------------------------- 1. repository
section "Repository"
if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  bad "this folder is not a git repository"; echo; echo "Summary: 1 problem."; exit 1
fi
if [ -z "$(git status --porcelain)" ]; then
  ok "no unsaved changes"
else
  warn "there are unsaved changes: the check only looks at what is already in git" "save with a commit, then run again"
fi
if git rev-parse HEAD >/dev/null 2>&1; then
  ok "$(git rev-list --count --all) commits, $(git ls-files | wc -l | tr -d ' ') tracked files"
else
  bad "no commits"; echo; echo "Summary: 1 problem."; exit 1
fi

# ---------------------------------------------------------------- 2. files that must not be in git
section "Files that must not be tracked"
forbidden='^\.env$|^\.env\.(local|prod|production|dev|development|staging)|^\.local/|settings\.local\.json$|^launchd/[^/]*\.plist$|^node_modules/|^\.claude/skills/u-|^\.claude/agents/u-|^\.claude/agents/browser-session|\.log$|\.(pem|key|p12)$'
found="$(git ls-files | grep -E "$forbidden" || true)"
if [ -z "$found" ]; then
  ok "no .env, local data, key or log tracked"
else
  while IFS= read -r file; do bad "tracked by git: $file" "git rm --cached \"$file\" and add it to .gitignore"; done <<<"$found"
fi

# ---------------------------------------------------------------- 3. secrets
section "Secrets (gitleaks)"
if [ "$SKIP_GL" -eq 1 ]; then
  warn "secret scan skipped (--skip-gitleaks)"
elif ! command -v gitleaks >/dev/null 2>&1; then
  bad "gitleaks is not installed: I cannot check for secrets" "brew install gitleaks (Mac)"
elif "$ROOT/scripts/scan-secrets.sh" >/dev/null 2>&1; then
  ok "no secrets in the files or in the history"
else
  bad "gitleaks found possible secrets" "run scripts/scan-secrets.sh for the details"
fi

# ---------------------------------------------------------------- 4. personal data
section "Personal data (in the files and in the whole history)"
PATTERNS="$(mktemp)"
trap 'rm -f "$PATTERNS"' EXIT
chmod 600 "$PATTERNS"
add_pattern() {   # add_pattern "label" "value"
  [ "${#2}" -ge 3 ] || return 0
  printf '%s\t%s\n' "$1" "$2" >> "$PATTERNS"
}
gname="$(git config --global user.name 2>/dev/null || true)"; lname="$(git config --local user.name 2>/dev/null || true)"
gmail="$(git config --global user.email 2>/dev/null || true)"; lmail="$(git config --local user.email 2>/dev/null || true)"
[ "$gname" = "$lname" ] || add_pattern "name in git (global)" "$gname"
[ "$gmail" = "$lmail" ] || add_pattern "email in git (global)" "$gmail"
case "$lmail" in *@users.noreply.github.com|"") ;; *) add_pattern "email in git (of this repository)" "$lmail" ;; esac
user="${USER:-$(id -un 2>/dev/null || true)}"
case "$user" in root|admin|ubuntu|ec2-user|user|runner) ;; *) add_pattern "computer user name" "$user" ;; esac
add_pattern "home folder" "${HOME:-}"
host="$(hostname -s 2>/dev/null || true)"
case "$host" in localhost|"") ;; *) add_pattern "computer name" "$host" ;; esac
if [ -f .local/telegram/access.json ]; then
  while IFS= read -r tid; do add_pattern "Telegram ID" "$tid"; done < <(python3 -I -c "
import json
for x in json.load(open('.local/telegram/access.json')).get('allowFrom', []): print(x)" 2>/dev/null || true)
fi
add_pattern "Telegram ID (.env)" "$(read_env_var TELEGRAM_CHAT_ID || true)"
add_pattern "bot token" "$(read_env_var TELEGRAM_BOT_TOKEN || true)"
extra=0
if [ -f .local/personal-patterns.txt ]; then
  while IFS= read -r line; do
    [ -n "${line// }" ] || continue
    case "$line" in "#"*) continue ;; esac
    extra=$((extra + 1))
    if [[ "$line" == *": "* ]]; then add_pattern "your entry (${line%%: *})" "${line#*: }"; else add_pattern "your entry n.$extra" "$line"; fi
  done < .local/personal-patterns.txt
fi

# shellcheck disable=SC2016  # intended: the $ inside sed's square brackets is a literal character to protect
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
    bad "$label: found in $nfiles files, in $ncommits history commits and in $nmsgs commit messages (value not shown)" \
        "$( [ "$nfiles" -gt 0 ] && echo "remove it from the files; " )$( { [ "$ncommits" -gt 0 ] || [ "$nmsgs" -gt 0 ]; } && echo "if it is in the history you must rewrite it (git filter-repo) or publish a new repository without history" )"
  fi
done < "$PATTERNS"
if [ "$checked" -eq 0 ]; then
  warn "no personal entries to look for" "write yours (name, city, email...) in .local/personal-patterns.txt, one per line"
elif [ "$hits" -eq 0 ]; then
  ok "checked $checked personal entries, none found ($labels)"
fi
[ -f .local/personal-patterns.txt ] || printf '  (tip: add your own entries in .local/personal-patterns.txt, for example city, surname, secondary email)\n'

# generic checks: email addresses, personal paths, tokens with the Telegram format
# Fast literal search first, then the expression only on short lines: on a very long line (minified files, 1 MB)
# the email expression would take hours.
emails="$(git grep -I -n -F '@' -- . ':!package-lock.json' ':!tests' 2>/dev/null | awk 'length($0) < 400' \
  | grep -E '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}' | grep -viE 'noreply|example\.|@anthropic\.com|git@github\.com' | cut -d: -f1,2 || true)"
if [ -n "$emails" ]; then warn "email addresses in the files ($(printf '%s\n' "$emails" | wc -l | tr -d ' ')): $(printf '%s\n' "$emails" | head -5 | tr '\n' ' ')" "check that they are not yours"; else ok "no email address in the files"; fi
paths="$(git grep -I -n -F -e '/Users/' -e '/home/' -- . ':!package-lock.json' ':!tests' 2>/dev/null | awk 'length($0) < 400' \
  | grep -E '/(Users|home)/[a-z][a-z0-9_.-]+/' | cut -d: -f1,2 || true)"
if [ -n "$paths" ]; then warn "personal paths in the files: $(printf '%s\n' "$paths" | head -5 | tr '\n' ' ')" "use relative paths or placeholders"; else ok "no personal path in the files"; fi
tokens="$(git grep -I -n -E '[0-9]{8,10}:[A-Za-z0-9_-]{35}' -- . ':!package-lock.json' ':!tests' 2>/dev/null | cut -d: -f1,2 || true)"
if [ -n "$tokens" ]; then bad "something with the format of a Telegram token: $(printf '%s\n' "$tokens" | head -3 | tr '\n' ' ')" "remove it and revoke the token with @BotFather"; else ok "no token with the Telegram format"; fi

# ---------------------------------------------------------------- 5. commit authors
section "Commit authors"
bad_mail=0
while IFS= read -r mail; do
  [ -n "$mail" ] || continue
  case "$mail" in *@users.noreply.github.com|noreply@github.com) ;; *) bad_mail=$((bad_mail + 1)) ;; esac
done < <(git log --all --format='%ae%n%ce' | sort -u)
if [ "$bad_mail" -eq 0 ]; then
  ok "all commits use a GitHub noreply address"
else
  bad "$bad_mail non-anonymous email addresses among the commit authors" "git config user.email <id>+<user>@users.noreply.github.com; old commits must be rewritten (git filter-repo)"
fi
# Never `command | grep -q` under pipefail: grep -q exits at the first match, the writer gets SIGPIPE and the whole pipeline
# "fails" at random when the output is bigger than the pipe buffer. Capture the text first, then search it.
author_names="$(git log --all --format='%an%n%cn' | sort -u)"
if [ -n "$gname" ] && [ "$gname" != "$lname" ] && grep -qxF -- "$gname" <<<"$author_names"; then
  bad "your name in git (global) appears as the author of some commits" "use name and email only for this repository: git config user.name <user>"
else
  ok "no real name among the authors"
fi

# ---------------------------------------------------------------- 6. large files
section "Size"
big="$(git rev-list --objects --all | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \
  | awk '$1=="blob" && $2>1048576 {print $3}' | sort -u || true)"
if [ -z "$big" ]; then ok "no file above 1 MB in the history"; else warn "files above 1 MB in the history: $(printf '%s\n' "$big" | head -3 | tr '\n' ' ')" "they usually must not be in git"; fi

# ---------------------------------------------------------------- 7. required files
section "Files of a public repository"
for required in LICENSE README.md SECURITY.md CONTRIBUTING.md THIRD_PARTY.md .gitignore .env.example .github/workflows/ci.yml; do
  if git ls-files --error-unmatch "$required" >/dev/null 2>&1; then ok "$required"; else bad "missing $required"; fi
done
if git ls-files --error-unmatch .env.example >/dev/null 2>&1; then
  with_values="$(git show HEAD:.env.example 2>/dev/null | grep -E '^[A-Za-z_][A-Za-z0-9_]*=.+' || true)"
  if [ -z "$with_values" ]; then ok ".env.example without values"; else bad ".env.example contains values" "they must stay empty"; fi
fi
readme_text="$(git show HEAD:README.md 2>/dev/null || true)"
ci_text="$(git show HEAD:.github/workflows/ci.yml 2>/dev/null || true)"
if grep -qiE "warning|avvertenz" <<<"$readme_text"; then ok "the README has the warnings"; else warn "the README has no warnings section"; fi
if grep -qiE "responsible use|uso responsabile" <<<"$readme_text"; then ok "the README has the responsible use and terms section"; else bad "the README has no \"Responsible use and terms\" section" "it is needed before inviting others to use it"; fi
if grep -qE 'uses: .+@[0-9a-f]{40}' <<<"$ci_text"; then
  unpinned_actions="$(grep -E 'uses:' <<<"$ci_text" | grep -vE '@[0-9a-f]{40}' || true)"
  if [ -n "$unpinned_actions" ]; then warn "the CI has actions not pinned by commit hash"; else ok "CI actions pinned by commit hash"; fi
fi

# ---------------------------------------------------------------- 8. tests
section "Tests"
if [ "$SKIP_TESTS" -eq 1 ]; then
  warn "tests skipped (--skip-tests)"
else
  # keep the output: a failure that cannot be repeated by hand must still leave its cause behind
  test_log="$(mktemp "${TMPDIR:-/tmp}/gregario-tests.XXXXXX")"
  if "$ROOT/tests/run.sh" >"$test_log" 2>&1 </dev/null; then
    ok "syntax, shellcheck and tests pass"
    rm -f "$test_log"
  else
    bad "the tests do not pass" "full output saved in $test_log (run tests/run.sh to see it again); last lines:"
    tail -n 15 "$test_log" | sed 's/^/      /'
  fi
fi

# ---------------------------------------------------------------- 9. GitHub
section "GitHub"
if command -v gh >/dev/null 2>&1 && vis="$(gh repo view --json visibility,url -q '.visibility + " " + .url' 2>/dev/null)" && [ -n "$vis" ]; then
  printf 'i the repository is: %s\n' "$vis"
else
  printf 'i I cannot read the visibility on GitHub (gh not configured or no remote repository)\n'
fi

# ---------------------------------------------------------------- end
cat <<'EOF'

To do BY HAND before making it public (they cannot be checked from here):
 - Read Anthropic's (and Telegram's) terms yourself, as the README's "Responsible use and terms" section says: they can change and the README does not replace them.
 - Turn on two-step verification on your GitHub account.
 - Re-read the README and SECURITY.md through the eyes of a stranger.
 - When everything is fine: gh repo edit --visibility public --accept-visibility-change-consequences
 - Afterwards: on GitHub, Settings > Code security, turn on "Private vulnerability reporting" and secret protection (secret scanning, push protection).
EOF
printf '\nSummary: %d ok, %d warnings, %d problems.\n' "$oks" "$warnings" "$problems"
if [ "$problems" -gt 0 ]; then echo "Fix the problems (✘) and run scripts/prepublish-check.sh again."; exit 1; fi
exit 0
