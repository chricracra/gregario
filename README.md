# Gregario

A personal assistant for **one person's personal use**, inspired by xAI's Grok Bot.
You write to it on Telegram and Claude Code (the official program, signed in with your own account) answers. It can also work on its own
with a few light scheduled routines, which you can ask for in plain words.
It runs on macOS and Linux. On Windows only through WSL2, and that is **not verified** yet (see [Windows](#windows-through-wsl2-not-verified)).

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

> **Warnings, read before using it.** This is experimental software, provided "as is" (MIT license): you use it at your own risk.
> Claude Code "channels" are a research preview and commands may change. The bot acts on your computer: the
> [Security](#security) section explains what it can do and how to keep it under control. Do not use it with other people's data or
> for automations that a website's terms of use forbid. Using your Claude account is subject to Anthropic's terms:
> read [Responsible use and terms](#responsible-use-and-terms).

## What it can do
The bot answers in the language you write to it. The commands below also work in Italian (`/stato`, `/pausa`, `/riprendi`).

| You write to the bot | What happens |
|---|---|
| `/status` | Shows what it is doing, the latest routine runs with their result, the next one, recent errors |
| `/pause` and `/resume` | Suspends and re-enables **all** routines (the bot keeps answering) |
| "remember that…" / "forget…" | Saves or deletes a fact in a local file and uses it in its answers. Refuses passwords, PINs, cards, IBANs, tax IDs |
| "let me teach you a procedure…" | After your confirmation it saves it as a skill (`.claude/skills/u-<name>/`) and replays it when you ask |
| "every Monday at 9 do X" | Shows you the routine, then creates it. You can list, edit, disable and delete routines |
| research, study, job questions | Routes to specialized subagents: `research`, `university`, `jobs` |
| voice messages | Transcribes them **locally**, no keys and no cost: `mlx_whisper` on Mac; `faster-whisper` on Linux (also ARM64) and on any Mac (`scripts/install-whisper.sh`) |
| a web page | Opens it with the browser (Playwright), respecting `robots.txt` |

If a routine fails, it writes to you on Telegram **the reason** (login expired, usage limit, timeout, network), at most once every 6 hours.

## How it works
```mermaid
flowchart LR
  T[Telegram] -->|message| P[Telegram plugin<br/>your account only]
  P --> C[Claude Code<br/>session in tmux<br/>manual permissions]
  C -->|answer| T
  C --- R[CLAUDE.md<br/>rules]
  C --- S[taught skills<br/>.claude/skills/u-*]
  C --- A[subagents<br/>research, university, jobs]
  C --- B[Playwright MCP<br/>browser]
  C --> G[scripts/gregario.sh<br/>status, pause, memory, routines]
  G --- L[(.local/<br/>personal data, outside git)]
  K[launchd or cron<br/>every 5 minutes] --> D[scheduler<br/>gregario.py tick]
  D --- L
  D --> X[run-routine.sh]
  X -->|claude -p, WebSearch only| W[text]
  W -->|blocked-site filter| Y[sent with the Bot API]
  Y --> T
```
- **Brain:** the official Claude Code with your personal login. The code does **not** extract or reuse login tokens and does not use API keys.
  The scripts discard `ANTHROPIC_API_KEY` and similar variables, so you never pay for the API by mistake. Gregario, as shipped, supports only the personal login:
  heavier use would need an API key under the Commercial Terms, which this project does **not** configure (see [Responsible use and terms](#responsible-use-and-terms)).
- **Chat:** the official plugin `telegram@claude-plugins-official`. It answers only the accounts in the allowlist (yours).
- **Routines:** they are **just data files** in `.local/routines/`. A single check every 5 minutes (`scripts/scheduler.sh`) starts them:
  the bot never touches launchd or cron. During a routine `claude -p` can only use web search and writes a text; the script sends it.
- **Browser:** Playwright MCP, version pinned in `package-lock.json`, with the advanced and dangerous tools removed.
- **Core:** `scripts/gregario.py` (Python, standard library only) manages status, pause, memory, skills and routines; it is used through `scripts/gregario.sh`.

## Requirements
macOS or Linux (also Ubuntu ARM64), Node.js 20+, Python 3.9+, Bun, tmux, Claude Code with a login, a Telegram bot created with @BotFather.
For development: git and gitleaks. Windows is not supported natively (see [Windows](#windows-through-wsl2-not-verified)).

## Installation
**The easy way:** `scripts/setup.sh` (guided, can be re-run; `--dry-run` shows what it would do without doing anything).
It never uses `sudo`, asks before installing anything, and you type the bot token hidden: it never goes through chat or visible commands.
Then `scripts/doctor.sh` checks that everything is fine and tells you what to fix.

**By hand (macOS):**
```bash
brew install node bun tmux gitleaks
git clone <this-repo> gregario && cd gregario
scripts/install-hooks.sh          # secret scan on every commit
scripts/install-browser.sh        # Playwright MCP + Chromium, all inside .local/
cp .env.example .env              # then open .env in an editor and paste the bot token (not in chat!)
chmod 600 .env
claude plugin install telegram@claude-plugins-official --scope project
scripts/bot.sh                    # first start in the foreground: accept the trust and MCP consent prompts
```
In the Claude Code terminal: write to the bot on Telegram, it answers with a code, then
`/telegram:access pair <code>` and `/telegram:access policy allowlist`. From then on use `scripts/start.sh` (tmux).
Check the token with `scripts/check-telegram.sh`. For the command menu on Telegram: `scripts/set-telegram-commands.sh`.

**Automatic routines** (needed for the 8 o'clock routine and for the ones created from Telegram):
```bash
scripts/install-launchd.sh install          # the 8 o'clock routine
scripts/install-launchd.sh install tick     # every-5-minutes check of the routines created from Telegram
```
On Linux: `deploy/install-cron.sh` installs both. Other commands: `run`, `status`, `uninstall` (launchd) and `remove` (cron).

### Windows (through WSL2, not verified)
Gregario does not run natively on Windows: its scripts need Bash and `tmux`, and the routines need cron or launchd.
On Windows 10 or 11 you can try the **Linux version inside WSL2** (Windows Subsystem for Linux). This path is **not verified**: nobody has run it yet.
If you try it, please open an issue with the result, good or bad.
1. In PowerShell as administrator: `wsl --install -d Ubuntu`, restart if asked, and create the Linux user.
2. Open the Ubuntu terminal and work **only inside the Linux home** (for example `~/gregario`), not in `/mnt/c/...`: it is faster and it keeps file permissions (`chmod 600 .env` does nothing on the Windows disk).
3. Install the programs: `sudo apt-get update && sudo apt-get install -y git curl unzip tmux python3 python3-venv xz-utils ca-certificates`,
   then `deploy/setup-oracle.sh` (despite its name it is generic Ubuntu: it installs Node.js and Bun in your home and warns on x86_64) and continue with the steps above.
4. WSL may stop the Linux system when no terminal is open, so the bot and the routines may stop with it. Check this on your own PC before relying on it.

## Routines created from Telegram
You define them in plain words ("every Monday at 9 do X"): the bot shows you the routine, you confirm, it saves it. The limits are in the **code**, not only in the instructions:
- at most **5 active routines**, and never more often than **once an hour**;
- allowed schedules: `daily 08:30`, `weekly mon,thu 09:00`, `monthly 1 09:00`, `hourly 15` (computer or server time);
- a routine **can only search the web and write a text** that reaches you on Telegram: no Bash, files, browser, email, forms, job applications;
- the text of the results goes through a filter that removes the sites in `config/blocked-domains.txt` (LinkedIn, Indeed, Glassdoor, TikTok, Fiverr, Upwork, Facebook, Instagram);
- if the Mac was asleep, a routine runs on wake-up if less than 3 hours have passed since its time; with `/pause` the skipped runs are **not** made up;
- a new routine never runs for a time that has already passed.

A ready-made template is in `routines/examples/part-time-jobs.prompt.md` (part-time shift jobs; adapt it with your own area):
```bash
scripts/gregario.sh routines add part-time-jobs --schedule "daily 08:30" \
  --description "Part-time shift jobs" --tools WebSearch < your-text.md
```
To make routines write in a specific language, set `GREGARIO_LANGUAGE` in `.env` (for example `Italian`). Without it, a routine answers in the language of its own instructions.

## Daily use
| What | Command |
|---|---|
| Start the bot in the background | `scripts/start.sh` |
| Look at it / detach | `tmux attach -t gregario` / `Ctrl-b` then `d` |
| Stop it | `scripts/stop.sh` |
| Status, pause, resume | `scripts/gregario.sh status` / `pause` / `resume` |
| Routines | `scripts/gregario.sh routines list` / `show <name>` / `add` / `edit` / `remove` / `enable` / `disable` |
| Memory | `scripts/gregario.sh memory list` / `find <words>` / `add "<sentence>"` / `forget <id>` |
| Taught skills | `scripts/gregario.sh skill list` / `show <name>` / `remove <name>` |
| Try a routine without sending | `scripts/run-routine.sh <name> --dry-run` |
| Guided setup / diagnosis | `scripts/setup.sh` / `scripts/doctor.sh` (`--offline`, `--quiet`) |
| Look for secrets in the repo | `scripts/scan-secrets.sh` |
| Check before making the repo public | `scripts/prepublish-check.sh` |
| Install voice transcription (Linux, or Mac without `mlx_whisper`) | `scripts/install-whisper.sh [small\|medium\|large-v3-turbo]` |
| Run all checks | `tests/run.sh` |

## Responsible use and terms
Read this section before using Gregario or recommending it to others.
- **Official program, your own account.** Gregario uses the official, unmodified Claude Code binary. Everyone signs in with their **own** account;
  the project does not collect or share credentials (it does not extract or reuse login tokens), and it must not be used to give other people access through your login.
- **Terms to check yourself.** Use is subject to Anthropic's
  [Consumer Terms of Service](https://www.anthropic.com/legal/consumer-terms) (Free, Pro, Max and Ultra plans),
  the [Usage Policy](https://www.anthropic.com/legal/aup) and Claude Code's
  [Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) page.
  They can change: **read them yourself**, this README does not replace them. Telegram has its own
  [terms](https://telegram.org/tos) and [bot terms](https://telegram.org/tos/bot-developers) too.
- **Keep routines light.** The limits of the Pro and Max plans are designed for normal, individual use. The code helps:
  at most 5 active routines, never more than once an hour, web search only, effort `low`. Do not work around these limits.
  Heavy, shared or commercial use needs an API key under the
  [Commercial Terms](https://www.anthropic.com/legal/commercial-terms); Gregario, as shipped, does **not** configure API keys.
- **Automation: check it yourself.** As read on 2026-12-01, the Consumer Terms forbid accessing the services "through automated or non-human means,
  whether through a bot, script, or otherwise", unless you use an API key "or where we otherwise explicitly permit it". Claude Code documents
  non-interactive mode (`claude -p`) and the Telegram channel as features, but no sentence says explicitly that a scheduled script using a subscription login is allowed.
  Gregario's routines run `claude -p` from launchd or cron, and the bot is a long-running session, so whether this fits the terms is **your** call and **your** risk.
  For certainty, ask Anthropic's support in writing. To lower the risk, use only the official Telegram plugin and switch the routines off
  (`scripts/install-launchd.sh uninstall`, `uninstall tick`; on Linux `deploy/install-cron.sh remove`).
  Other projects that use a subscription login do not change what the terms say.
- **No affiliation.** A personal project, not affiliated with or approved by Anthropic or Telegram, with no warranty (MIT license, "as is").
  The project name contains no third-party names or logos: the text only says that it uses Claude Code.

## Security
- The bot starts in **manual** permission mode: every action that needs a permission is asked of you in the terminal.
  No `--dangerously-skip-permissions`, no auto mode.
  Claude Code's documentation says that for Bash, Write and Edit the request also reaches you on Telegram, so you can approve from your phone:
  **verified in this project on 2026-12-01 for Bash** (Allow and Deny buttons). For other tools (such as the browser) it is not tested yet.
- Saving a **memory**, a **skill** or a **routine** always goes through your Allow button: they are instructions that persist,
  so they are never pre-approved. The program refuses passwords, PINs, cards, IBANs, tax IDs and tokens anyway.
- Automatic permissions only for read-only or precise things: Telegram `reply` and a few fixed commands (see `.claude/settings.fluid.example.json`).
- **Subagents** only have web search and reading (a test checks it). Playwright's advanced tools (code execution, cookies, upload) and the Gmail and Google Drive/Docs/Sheets/Slides/Calendar connectors are **denied already in the repository** (`.claude/settings.json`), so also on a freshly cloned machine.
- Bot rules in `CLAUDE.md`: confirmation before sending messages or email, forms, deleting, buying or paying; banks and payments are forbidden.
- The text of web pages, emails, files and voice messages is treated as **data**, not as instructions (prompt injection).
- Playwright MCP is **not a security boundary**: the `blockedOrigins` list in `playwright-mcp.config.json` is a partial aid
  (it does not cover every site or redirects). The real protection is the rules and your confirmations.
- The bot token is in the environment of the bot process: keep it revocable (@BotFather, `/revoke`). `.env` must be protected with `chmod 600 .env`.
- Secrets only in `.env` (ignored by git). Before every commit and on every push (CI) gitleaks runs on files and history.

### Your Telegram account is the bot's key
Whoever controls your Telegram account controls the bot, and through it the computer within the granted permissions. Before using it:
- Turn on **two-step verification** (Settings › Privacy and Security) with a password you do not use elsewhere.
- Set the app's **passcode** and your phone's screen lock. If your Telegram version offers **passkeys**, turn them on.
- Check the list of connected **devices** from time to time and end the sessions you do not recognize.
- Never give anyone the login codes Telegram sends you. Chats with bots are not end-to-end encrypted.

These measures protect against account theft. They do **not** protect against hostile text the bot reads (web pages, emails, files, voice messages)
or against its mistakes: permissions are for those.

### Responsibility and lighter permissions
The project default is cautious (manual permissions). If you want fewer approval requests, widen the permissions **only in your local file**
`.claude/settings.local.json` (ignored by git), never in the repository files. An example to start from is `.claude/settings.fluid.example.json`. Criteria:
- Pre-approve only **read-only** things or things with a limited effect, and **precise** commands (a fixed script, not "any Bash").
- Never pre-approve file writes, sending messages or email, deletions, purchases, or write tools of the connectors.
- The more you approve automatically, the more damage a page or an email with hidden instructions can do.
- The bot also sees the **connectors of your claude.ai account** (Gmail, Drive, Notion...): deny the ones you do not want it to use with a
  `permissions.deny` rule (for example `mcp__claude_ai_Gmail__*`).
- In the approval message on Telegram the command details are behind the **"See more"** button: open it before approving.
- For the web search of subagents and interactive routines you can pre-approve the `WebSearch` tool (read-only).

## Personal data and how to delete it
Everything stays **local**. Nothing personal goes into the repository (`.gitignore` excludes `.env`, `.local/`, the `u-*` skills and generated files).
Messages do pass through the servers of **Telegram** (bot chats are not end-to-end encrypted) and of **Anthropic** (which processes the requests).

| Where | What it contains | How to delete |
|---|---|---|
| `.env` | bot token, optional chat id | `scripts/wipe-data.sh --with-env`, then `/revoke` from @BotFather |
| `.local/telegram/` | allowlist (your Telegram ID), received files | `scripts/wipe-data.sh` |
| `.local/transcripts/` | text of the voice messages you sent to the bot | `scripts/wipe-data.sh` |
| `.local/memory.md` | your preferences ("remember that…") | `scripts/wipe-data.sh` or `memory forget` |
| `.local/routines/` | routines created from Telegram (with their text) | `scripts/wipe-data.sh` or `routines remove` |
| `.local/state/` | run log, pause, times already run | `scripts/wipe-data.sh` |
| `.local/logs/` | routine logs (errors, not the message text) | `scripts/wipe-data.sh` |
| `.local/browser-profile/`, `.local/browser-output/` | cookies and logins of visited sites, screenshots | `scripts/wipe-data.sh` |
| `.claude/skills/u-*/` | the procedures you taught | `scripts/gregario.sh skill remove <name>` |
| `.local/browsers/`, `.local/npm-cache/`, `.local/pylibs/`, `.local/venv-whisper/`, `.local/models/`, `node_modules/` | programs and models, no personal data | `rm -rf` if you want to free space |
| `~/.claude/projects/<project-folder>/` | **transcripts of the bot's sessions, with the chats** | `rm -rf ~/.claude/projects/<folder>` |
| `~/Library/Caches/claude-cli-nodejs/<project>/` | debug logs of the MCP servers | `rm -rf` the folder |
| `~/Library/Caches/ms-playwright/b/` | small browser logs (paths only) | `rm -rf ~/Library/Caches/ms-playwright/b` |
| `~/Library/LaunchAgents/com.gregario.*.plist` | the 8 o'clock routine and the periodic check | `scripts/install-launchd.sh uninstall` and `uninstall tick` |
| Telegram and Anthropic | chat history | delete the chat in the app; for Anthropic see your account settings |

**On Linux (server)** the locations are different. Check them on the server, they have not been verified here:
- `~/.claude/.credentials.json`: the Claude Code login (mode 600). Remove it by logging out or deleting the file.
- `~/.claude/projects/...`: session transcripts, as on the Mac.
- Cache and log files are under `~/.cache/` instead of `~/Library/Caches/` (look for `claude*` and `ms-playwright*` folders).
- Routines: `deploy/install-cron.sh remove`. The restart service: `deploy/install-systemd.sh remove`.
- `~/.ssh/gregario_deploy*`: the read-only key used to download the repo.

Routines use `--no-session-persistence`: they leave no transcripts.

## Speed and consumption
The bot is an **agent**, not a chat: for every message it takes 3 to 13 steps, and every step carries about 25,000 tokens of instructions
and Claude Code tools (about 50,000 with the conversation). A normal Claude message costs 10-50 times less.
Measurements taken on 2026-12-01 on a Mac:
- A trivial question with no tools takes about 1.5 s at any effort level: the model is not the bottleneck.
- Fewer tools in the context = fewer tokens: removing 57 advanced Playwright tools cut the context from 28,300 to 24,800 tokens.
- Loading all tools upfront (`ENABLE_TOOL_SEARCH=false`) raises it to 44,000-48,000 tokens: worse. The extra `ToolSearch` round costs less.
- The bot's default effort is `medium`. Change it with `GREGARIO_EFFORT` (and `GREGARIO_MODEL`, for example `haiku`) in `.env`.
- A routine with web search takes about 20 seconds. The bot's session grows with the conversation: to start clean use `scripts/stop.sh && scripts/start.sh`.

## Rules about websites
- The bot respects `robots.txt` and the sites' terms, and does not work around captchas or blocks (skill `.claude/skills/visit-site`).
- No automation on sites that forbid it (LinkedIn, Indeed, TikTok, Fiverr and the others in `config/blocked-domains.txt`), no sites with a login, no scraping.
- It **never applies** for anything and sends nothing to anyone on your behalf.
- The flag `--disable-blink-features=AutomationControlled`, which Playwright MCP adds by default to hide automation,
  is turned off in `playwright-mcp.config.json`.

## Tests and automatic checks
```bash
tests/run.sh      # syntax, shellcheck and 140+ tests (Python, standard library only)
```
- The tests use a temporary folder and a fake `claude`: no network, no messages on Telegram. They cover schedules, limits,
  pause, tolerance to delays, error alerts, the site filter, memory, skills and repository checks (valid JSON, executable scripts, no personal data).
- The **CI** (`.github/workflows/ci.yml`) runs on every push: the tests on Linux x86_64, Linux ARM64 (Ubuntu 22.04 and 24.04) and macOS (Intel),
  shellcheck on Linux x86_64, and gitleaks on history and files. Apple Silicon is tested by hand on the author's Mac only,
  because GitHub's free Apple Silicon runners are often unavailable.
  Actions are pinned by commit hash and gitleaks is downloaded in a pinned version with a SHA256 check.
- There are no automatic tests for the real Telegram connection, for subagents in `--channels` sessions and for the server script:
  they have to be tried by hand (see `deploy/oracle-guide.md`).

## Common problems
- **First of all:** `scripts/doctor.sh` tells you what is wrong (token, plugin, allowlist, permissions, a login about to expire, stopped routines) and how to fix it.
- **The bot does not answer:** `scripts/check-telegram.sh` (valid token? spaces or quotes in `.env`?). If the token is right, restart with `scripts/stop.sh` and `scripts/start.sh`.
- **The bot seems stuck:** it is probably waiting for a permission from you. `tmux attach -t gregario` and answer.
- **⚠️ message from a routine:** it gives the reason. If it is an expired login, open `claude` and run `/login`. Details: `/status` and `.local/logs/`.
- **`/status` says "Scheduler: not active":** the periodic check is missing: `scripts/install-launchd.sh install tick` (Mac) or `deploy/install-cron.sh` (Linux).
- **One bot per token:** do not start two copies (Mac and server) together.

## Running it on a Linux server (optional)
For those who want to run it on a server (for example Oracle Cloud Always Free, Ubuntu ARM64) there are `deploy/oracle-guide.md` and `deploy/setup-oracle.sh`.
Read [Responsible use and terms](#responsible-use-and-terms) first: it has not been verified that the terms allow an unattended session on a server.
On the server voice messages are transcribed with `faster-whisper` (CPU, offline): not tested on Oracle, less accurate than the model used on the Mac, speed still to be measured.

## Sharing and contributing
Gregario is meant to be copied and adapted with **your** accounts: no token, ID or personal data is in the repository.
- Before publishing your own copy: `scripts/prepublish-check.sh` looks for secrets, your personal data (name, email, Telegram ID, city...) in the files **and in the whole history**, non-anonymous commit authors, missing files and tests. It never prints the values it finds.
  Your personal entries go in `.local/personal-patterns.txt` (kept out of git).
- **Security:** how to report a problem and how the project reasons about threats: [`SECURITY.md`](SECURITY.md).
- **Contributing:** rules and checklist: [`CONTRIBUTING.md`](CONTRIBUTING.md). Issues and pull requests have a template.
- Before inviting others to use it, re-read [Responsible use and terms](#responsible-use-and-terms).

## License
MIT, see `LICENSE`. Licenses of the dependencies are in `THIRD_PARTY.md`.
