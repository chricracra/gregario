#!/usr/bin/env bash
# Runs a routine: claude -p writes the text, THIS script sends it on Telegram.
#   Usage:  scripts/run-routine.sh <name> [--dry-run]
#   The prompt is in routines/<name>.prompt.md. With --dry-run it prints the message without sending it.
#
# Security:
# - the model has no tools (--tools "") and never sees the token: it only writes text;
# - --permission-prompts none: anything that would ask for a permission is refused, it does not hang;
# - no session saved to disk (--no-session-persistence): no transcript to delete;
# - uses the Claude Code login (personal account) through the official program, never --bare or API keys.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
# shellcheck source=lib-env.sh
source "$ROOT/scripts/lib-env.sh"

# Only the normal Claude Code login (personal account): with claude -p an ANTHROPIC_API_KEY, if present,
# would always be used (pay per use). We discard it, together with long-lived tokens.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
ensure_local_dirs

NAME="${1:-}"
DRY=0; [ "${2:-}" = "--dry-run" ] && DRY=1
MISSED=0; [ "${2:-}" = "--missed" ] && MISSED=1           # a one-time reminder that could not be sent in time: tell the owner, nothing else
if ! [[ "$NAME" =~ ^[a-z0-9_-]+$ ]]; then
  echo "Usage: scripts/run-routine.sh <name> [--dry-run]   (name: lowercase letters, numbers, - and _)" >&2
  exit 2
fi
# Routines created from Telegram: .local/routines/<name>.json. System routines: routines/<name>.prompt.md
DYNAMIC=0; PROMPT_FILE="routines/$NAME.prompt.md"
NOTICE=0; [ "$NAME" = "session-expiry" ] && NOTICE=1       # reserved: the heads-up about saved logins that are getting old (no routine file, no Claude)
if [ -f "$ROOT/.local/routines/$NAME.json" ]; then
  DYNAMIC=1
elif [ "$NOTICE" -eq 0 ] && [ ! -f "$PROMPT_FILE" ]; then
  echo "Routine $NAME not found" >&2; exit 2
fi

LOG_DIR="$ROOT/.local/logs"
mkdir -p "$LOG_DIR"; chmod 700 "$ROOT/.local" "$LOG_DIR"
LOG="$LOG_DIR/routine-$NAME.log"
log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$LOG"; }

GREG="$ROOT/scripts/gregario.sh"
# Run log (used by /status). With --dry-run nothing is recorded.
record() { [ "$DRY" -eq 1 ] || "$GREG" log-run "$NAME" "$@" || true; }

# Pause: if the owner wrote /pause, the routine does not run
if [ "$DRY" -eq 0 ] && "$GREG" is-paused; then
  log "paused: routine skipped"; record skipped "paused"; exit 0
fi

# --- who I am and where I write (never printed) ---
token="$(read_env_var TELEGRAM_BOT_TOKEN || true)"
chat="$(read_env_var TELEGRAM_CHAT_ID || true)"
if [ -z "$chat" ] && [ -f .local/telegram/access.json ]; then
  # Without TELEGRAM_CHAT_ID in .env: use the only user in the allowlist (in a private chat chat_id = user id)
  chat="$(python3 -I -c "
import json
a = json.load(open('.local/telegram/access.json')).get('allowFrom', [])
print(a[0] if len(a) == 1 else '')" 2>/dev/null || true)"
fi
if [ "$DRY" -eq 0 ] && [ -z "${GREGARIO_SEND_STDOUT:-}" ]; then
  if ! [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then log "ERROR: token missing or invalid in .env"; record error "Telegram token missing or invalid"; echo "Telegram token missing or invalid in .env" >&2; exit 1; fi
  if ! [[ "$chat" =~ ^-?[0-9]+$ ]]; then log "ERROR: chat id missing (TELEGRAM_CHAT_ID or allowlist with a single user)"; record error "Telegram chat id not found"; echo "Telegram chat id not found" >&2; exit 1; fi
fi

send_telegram() {  # the token goes through stdin to curl: it never appears in the process arguments
  local text="$1" resp
  # For tests only: GREGARIO_SEND_STDOUT=1 prints the message instead of sending it
  if [ -n "${GREGARIO_SEND_STDOUT:-}" ]; then printf '[TELEGRAM] %s\n' "$text"; return 0; fi
  resp="$(printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$token" \
    | curl -s --max-time 20 --config - --form-string "chat_id=$chat" --form-string "text=$text" || true)"
  python3 -I -c '
import sys, json
try: d = json.loads(sys.stdin.read() or "{}")
except Exception: d = {}
if d.get("ok"): sys.exit(0)
print("Telegram answered with an error: " + str(d.get("description", "no response")), file=sys.stderr)
sys.exit(1)' <<<"$resp" 2>>"$LOG"
}

# --- error alerts: the owner receives the REASON, at most once every 6 hours per routine ---
ALERT_STAMP="$ROOT/.local/state/alert-$NAME"

failure_reason() {  # usage: failure_reason <exit-code> <file-with-claude-errors>
  local code="$1" errs
  errs="$(tr '[:upper:]' '[:lower:]' < "$2" 2>/dev/null | tail -n 30)"
  if [ "$code" -eq 142 ]; then
    echo "timed out: claude did not answer in time"
  elif grep -qE 'not logged in|please run /login|invalid api key|unauthorized|authentication|oauth|login expired|401' <<<"$errs"; then
    echo "the Claude login has expired or is missing: open claude on the computer and run /login"
  elif grep -qE 'rate limit|usage limit|limit reached|too many requests|overloaded|quota|429|529' <<<"$errs"; then
    echo "usage limit reached or service overloaded: I will retry at the next run"
  elif grep -qE 'enotfound|econnrefused|econnreset|could not resolve|network|timed out|connection' <<<"$errs"; then
    echo "network problem"
  elif [ "$code" -eq 0 ]; then
    echo "claude answered with an empty text"
  else
    echo "claude error (code $code)"
  fi
}

alert_failure() {  # usage: alert_failure "<reason>"
  local reason="$1"
  [ "$DRY" -eq 1 ] && return 0
  mkdir -p "$ROOT/.local/state"
  if [ -n "$(find "$ALERT_STAMP" -mmin -360 2>/dev/null)" ]; then
    log "alert already sent recently: not repeating it"; return 0
  fi
  if send_telegram "⚠️ Gregario: the routine '$NAME' failed.
Reason: $reason.
Write /status to me for details."; then
    touch "$ALERT_STAMP"
  else
    log "ERROR: cannot send the alert on Telegram"
  fi
}

if [ "$NOTICE" -eq 1 ]; then
  # Only site names and ages go into the message. A login counts as "told" only after the message was really sent.
  hosts="$("$GREG" session-warning hosts)"
  [ -n "$hosts" ] || exit 0
  language="$(read_env_var GREGARIO_LANGUAGE || true)"
  # shellcheck disable=SC2086  # $hosts: validated site names separated by spaces
  notice_text="$("$GREG" session-warning text $hosts --language="$language")"       # the sites first: older Pythons need that order
  if [ "$DRY" -eq 1 ]; then printf '%s\n' "$notice_text"; exit 0; fi
  if send_telegram "$notice_text"; then
    # shellcheck disable=SC2086
    "$GREG" session-warning "done" $hosts
    log "login expiry notice sent"; exit 0
  fi
  log "ERROR: cannot send the login expiry notice"; record error "Telegram: the login expiry notice could not be sent"; exit 1
fi

if [ "$MISSED" -eq 1 ]; then
  if send_telegram "$("$GREG" routine-meta "$NAME" missed-text)"; then log "missed reminder sent"; record skipped "missed reminder sent"; exit 0; fi
  log "ERROR: cannot send the missed-reminder message"; exit 1
fi

# What kind of routine: "fixed" sends the text written in the routine file and never calls claude
KIND=ai
if [ "$DYNAMIC" -eq 1 ]; then KIND="$("$GREG" routine-meta "$NAME" kind 2>/dev/null || echo ai)"; fi

if [ "$KIND" != "fixed" ]; then
  # --- find claude (launchd does not have the shell PATH) ---
  CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || true)}"
  if [ -z "$CLAUDE_BIN" ] || [ ! -x "$CLAUDE_BIN" ]; then
    log "ERROR: claude program not found"; record error "claude program not found"
    alert_failure "the claude program is not installed or is not in the PATH"
    echo "claude not found" >&2; exit 1
  fi
fi

# claude's errors go to a temporary file: the analysis only looks at this run, not old ones.
# The "running" marker (for /status) and the temporary file are removed at the end, whatever happens.
errfile="$(mktemp "${TMPDIR:-/tmp}/gregario-err.XXXXXX")"
cleanup() { rm -f "$errfile"; [ "$DRY" -eq 1 ] || "$GREG" running stop >/dev/null 2>&1 || true; }
trap cleanup EXIT
[ "$DRY" -eq 1 ] || "$GREG" running start "$NAME" || true

if [ "$KIND" = "fixed" ]; then
  msg="$("$GREG" routine-meta "$NAME" message)"; status=0
  log "sending the fixed message of routine '$NAME'$([ "$DRY" -eq 1 ] && echo ' (dry-run)')"
else
  # Text and tools: for Telegram routines they come from the routine file (with the safety rules in front)
  if [ "$DYNAMIC" -eq 1 ]; then
    if ! base_prompt="$("$GREG" routine-meta "$NAME" prompt 2>>"$LOG")"; then
      reason="the subagent of this routine is missing or disabled: check it with scripts/gregario.sh agent list"
      log "ERROR: $reason"
      if [ "$DRY" -eq 1 ]; then echo "The routine failed: $reason." >&2; exit 1; fi
      record error "$reason"; alert_failure "$reason"; exit 1
    fi
    tools="$("$GREG" routine-meta "$NAME" tools)"
  else
    base_prompt="$(cat "$PROMPT_FILE")"; tools=""
  fi
  # Model: sonnet by default, haiku for simple texts (the good-morning routine); chosen per routine in the routine file
  model="$("$GREG" routine-meta "$NAME" model 2>/dev/null || true)"
  [[ "$model" =~ ^(sonnet|haiku)$ ]] || model="sonnet"
  prompt="$base_prompt"$'\n\n'"Current date and time: $(LC_ALL=C date '+%A %-d %B %Y, %H:%M')"
  # Optional language of the message (GREGARIO_LANGUAGE in .env, for example "Italian"): letters, spaces and hyphens only.
  language="$(read_env_var GREGARIO_LANGUAGE || true)"
  if [[ "$language" =~ ^[A-Za-z][A-Za-z\ -]{0,29}$ ]]; then prompt+=$'\n'"Write the message in: $language."; fi
  # Without tools it only writes a text. With tools (only WebSearch is allowed) they are pre-approved and nothing else
  tool_args=(--tools "")
  # shellcheck disable=SC2206
  if [ -n "$tools" ]; then tool_args=(--tools "${tools// /,}" --allowedTools $tools); fi
  run_args=(--restricted "${tool_args[@]}" --strict-mcp-config --permission-prompts none
            --no-session-persistence --disable-slash-commands --effort low --model "$model" --output-format text)
  limit=240          # seconds (perl alarm: macOS has no "timeout")
  # A browser routine runs as an inline read-only browser agent: only its 4 browser tools (pre-approved, nothing else), an isolated
  # in-memory profile, and the routine's own sites as the only trusted origins. No other MCP server is loaded.
  browser="no"
  [ "$DYNAMIC" -eq 1 ] && browser="$("$GREG" routine-meta "$NAME" browser 2>/dev/null || echo no)"
  if [ "$browser" = "yes" ]; then
    browser_agent="$("$GREG" routine-meta "$NAME" browser-agent)"
    read -r -a browser_tools <<<"$tools"
    export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
    run_args=(--agents "$browser_agent" --agent routine-browser --setting-sources "project,local" --strict-mcp-config
              --allowedTools "${browser_tools[@]}" --permission-prompts none --no-session-persistence --effort low --model "$model" --output-format text)
    limit=420
  fi

  log "starting routine '$NAME'$([ "$DRY" -eq 1 ] && echo ' (dry-run)')"
  set +e
  msg="$(perl -e 'alarm shift @ARGV; exec @ARGV' "$limit" "$CLAUDE_BIN" -p "$prompt" "${run_args[@]}" 2>"$errfile" </dev/null)"
  status=$?
  set -e
  cat "$errfile" >> "$LOG"
  # Removes from the result the lines that mention blocked sites (config/blocked-domains.txt), then limits the length
  if [ -n "${msg//[[:space:]]/}" ]; then msg="$(printf '%s' "$msg" | "$GREG" filter-output 2>>"$LOG")"; fi
  # Checks that the links answer and removes the lines whose links do not (the script does it, not the model)
  if [ -n "${msg//[[:space:]]/}" ]; then
    checked="$(printf '%s' "$msg" | "$GREG" check-links --language="$language" 2>>"$LOG")" && msg="$checked"
  fi
  # A routine that must not repeat itself: drop the lines whose links it already sent (they are recorded only after a successful send)
  no_repeat="no"
  [ "$DYNAMIC" -eq 1 ] && no_repeat="$("$GREG" routine-meta "$NAME" no-repeat 2>/dev/null || echo no)"
  if [ "$no_repeat" = "yes" ] && [ -n "${msg//[[:space:]]/}" ]; then
    fresh="$(printf '%s' "$msg" | "$GREG" dedupe-links "$NAME" --language="$language" 2>>"$LOG")" && msg="$fresh"
  fi
fi
msg="${msg:0:3900}"   # Telegram accepts at most 4096 characters

if [ "$status" -ne 0 ] || [ -z "${msg//[[:space:]]/}" ]; then
  reason="$(failure_reason "$status" "$errfile")"
  log "ERROR: $reason (code $status)"
  if [ "$DRY" -eq 1 ]; then echo "The routine failed: $reason. See $LOG" >&2; exit 1; fi
  record error "$reason"
  alert_failure "$reason"
  exit 1
fi

if [ "$DRY" -eq 1 ]; then
  echo "--- message (not sent) ---"; echo "$msg"
  log "dry-run ok"; exit 0
fi

if send_telegram "$msg"; then
  log "message sent"; record ok
  [ "${no_repeat:-no}" = "yes" ] && { printf '%s' "$msg" | "$GREG" record-links "$NAME" 2>>"$LOG" || true; }
  rm -f "$ALERT_STAMP"      # all good: the next error will be reported right away
else
  log "ERROR: Telegram send failed"; record error "sending on Telegram failed"; exit 1
fi
