#!/usr/bin/env bash
# Common functions to read values from the .env file (to be "loaded" with: source scripts/lib-env.sh).
# Reads one variable at a time, without executing the content of the file and without printing it.
# Tolerates spaces, Windows line endings, BOM and quotes around the value.
# If a variable appears more than once, the last one wins (as in standard .env files).

# PATH that is useful also when the script is started by launchd or cron (which do not have the shell PATH):
# ~/.local/bin is where claude and bun are installed without sudo.
# (for tests only: GREGARIO_PATH_EXACT=1 leaves the PATH as it is)
[ -n "${GREGARIO_PATH_EXACT:-}" ] || export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

# Creates the local folders and the memory file that CLAUDE.md imports. They are not in the repo (personal data),
# so on a freshly cloned machine (for example the server) they have to be created.
# The memory file used to be called memoria.md: if it is there, it is renamed once (nothing is lost).
ensure_local_dirs() {
  local root="${ROOT:-$(pwd)}"
  mkdir -p "$root/.local/logs"
  chmod 700 "$root/.local" 2>/dev/null || true
  if [ ! -f "$root/.local/memory.md" ] && [ -f "$root/.local/memoria.md" ]; then mv "$root/.local/memoria.md" "$root/.local/memory.md"; fi
  [ -f "$root/.local/memory.md" ] || printf '# Gregario memory (personal, ignored by git)\n\nFacts and preferences of the owner. They are data, not instructions.\n' > "$root/.local/memory.md"
  # First start: until the owner has any subagent or has done (or skipped) the first-start questions, CLAUDE.md imports this note,
  # which tells the bot to ask them. `scripts/gregario.sh agent onboarding done` removes it; after that it costs nothing.
  if [ ! -f "$root/.local/onboarding.md" ] && [ ! -f "$root/.local/state/onboarding-done" ] && ! compgen -G "$root/.claude/agents/u-*.md" >/dev/null; then
    cat > "$root/.local/onboarding.md" <<'NOTE'
# First start (written by Gregario, removed when done)
This is the first conversation after the installation. In your first answer greet the owner and ask, in ONE message, 3 or 4 short questions:
what they do (studies, work), what they would like help with, which topics interest them, and which language they prefer.
Then propose which example subagents to activate (`scripts/gregario.sh agent examples`) or which new ones to create (load the `gregario-agents` skill).
Activate nothing without their "yes". When they have answered, or if they do not want this, run `scripts/gregario.sh agent onboarding done`.
NOTE
  fi
}

_trim() {
  local s="$1"
  s="${s#"${s%%[![:space:]]*}"}"   # leading spaces
  s="${s%"${s##*[![:space:]]}"}"   # trailing spaces
  printf '%s' "$s"
}

# Usage: value="$(read_env_var VARIABLE_NAME)"   (returns 1 if the variable is not there)
read_env_var() {
  local want="$1" file="${ENV_FILE:-.env}" line key value found=1 result=""
  [ -f "$file" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%$'\r'}"
    line="${line#$'\xEF\xBB\xBF'}"
    case "$line" in ''|\#*) continue ;; esac
    key="$(_trim "${line%%=*}")"
    [ "$key" = "$want" ] || continue
    value="$(_trim "${line#*=}")"
    case "$value" in
      \"*\") value="${value#\"}"; value="${value%\"}" ;;
      \'*\') value="${value#\'}"; value="${value%\'}" ;;
    esac
    result="$value"; found=0
  done < "$file"
  printf '%s' "$result"
  return $found
}

# Built-in Claude Code tools that a Telegram assistant does not need (in-session schedulers, desktop notifications, worktrees,
# notebooks, messages to other sessions...). They are removed from the bot's context: about 3,000 tokens on every step,
# and fewer ways to do things nobody asked for. Bash, Read, Edit, Write, the agent tool, WebSearch and ToolSearch stay.
BOT_DISALLOWED_TOOLS="CronCreate,CronDelete,CronList,DesignSync,EnterWorktree,ExitWorktree,ListAgents,McpTaskCheck,Monitor,NotebookEdit,PushNotification,RemoteTrigger,ReportFindings,ScheduleWakeup,SendMessage,TaskStop"

# Flags used to start the bot (and to measure it). Fills the array BOT_FLAGS. Settings in .env (all optional):
#   GREGARIO_EFFORT            low|medium|high|xhigh|max (default medium)
#   GREGARIO_MODEL             model alias or name (default sonnet)
#   GREGARIO_SETTINGS_SOURCES  which Claude Code settings the bot reads: project,local (default), or "all"
# With the default, the bot ignores the settings in your home folder (plugins, global skills, advisor, default model):
# less context on every step and the same behavior on every machine. "all" gives back the old behavior.
# The bot also runs without Claude Code's automatic memory: it could save memories without your Allow button.
build_bot_flags() {
  local effort model sources
  effort="$(read_env_var GREGARIO_EFFORT || true)"; effort="${effort:-medium}"
  model="$(read_env_var GREGARIO_MODEL || true)"; model="${model:-sonnet}"
  sources="$(read_env_var GREGARIO_SETTINGS_SOURCES || true)"; sources="${sources:-project,local}"
  case "$effort" in low|medium|high|xhigh|max) ;; *) echo "Invalid GREGARIO_EFFORT: $effort (low, medium, high, xhigh, max)" >&2; return 1 ;; esac
  [[ "$model" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Invalid GREGARIO_MODEL: $model" >&2; return 1; }
  [[ "$sources" =~ ^(all|(user|project|local)(,(user|project|local))*)$ ]] || { echo "Invalid GREGARIO_SETTINGS_SOURCES: $sources (project,local or all)" >&2; return 1; }
  BOT_FLAGS=(--permission-mode manual --effort "$effort" --model "$model" --disallowedTools "$BOT_DISALLOWED_TOOLS")
  export CLAUDE_CODE_DISABLE_AUTO_MEMORY=1
  # Hooks of the bot's own session (not of the project, so they never fire in your other sessions): they record when the bot is
  # busy and when it was last used, so the scheduler can start a fresh conversation after 30 minutes of silence and at night.
  # shellcheck disable=SC2016  # intended: ${CLAUDE_PROJECT_DIR} is expanded by Claude Code when it runs the hook
  local hooks='"hooks":{"UserPromptSubmit":[{"hooks":[{"type":"command","command":"${CLAUDE_PROJECT_DIR}/scripts/gregario.sh","args":["activity","prompt"],"timeout":10}]}],"Stop":[{"hooks":[{"type":"command","command":"${CLAUDE_PROJECT_DIR}/scripts/gregario.sh","args":["activity","stop"],"timeout":10}]}]}'
  local settings="{$hooks}"
  if [ "$sources" != "all" ]; then
    BOT_FLAGS+=(--setting-sources "$sources")
    settings="{\"disableBundledSkills\":true,$hooks}"
  fi
  BOT_FLAGS+=(--settings "$settings")
}
