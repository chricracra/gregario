# Gregario

A personal assistant for **one person's personal use**, inspired by xAI's Grok Bot.
You write to it on Telegram and Claude Code (the official program, signed in with your own account) answers. It can also work on its own
with a few light scheduled routines, which you can ask for in plain words.
It runs on macOS and Linux. On Windows only through WSL2: tried by hand on one PC, not tested by the CI (see [Windows](#windows-through-wsl2-tried-on-one-pc)).

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)

> **Warnings, read before using it.** This is experimental software, provided "as is" (MIT license): you use it at your own risk.
> Claude Code "channels" are a research preview and commands may change. The bot acts on your computer: the
> [Security](#security) section explains what it can do and how to keep it under control. Do not use it with other people's data or
> for automations that a website's terms of use forbid. Using your Claude account is subject to Anthropic's terms:
> read [Responsible use and terms](#responsible-use-and-terms).

## What it can do
The bot answers in the language you write to it. The commands below also work in Italian (`/stato`, `/pausa`, `/riprendi`, `/nuovo`).
**Not `/status`:** the Telegram plugin answers `/start`, `/help` and `/status` by itself (`/status` only says "Paired as ...") and never passes them to the bot. That is why the command is `/info`.

| You write to the bot | What happens |
|---|---|
| `/info` (or `/stato`) | Shows what it is doing, the latest routine runs with their result, the next one, recent errors |
| `/pause` and `/resume` | Suspends and re-enables **all** routines (the bot keeps answering) |
| `/new` | Starts a fresh conversation: the chat history is forgotten, memory, skills, routines and subagents stay. It also happens by itself after 30 minutes of silence and every night at 04:00 |
| "remember that…" / "forget…" | Saves or deletes a fact in a local file and uses it in its answers. Refuses passwords, PINs, cards, IBANs, tax IDs |
| "let me teach you a procedure…" | After your confirmation it saves it as a skill (`.claude/skills/u-<name>/`) and replays it when you ask |
| "every Monday at 9 do X" | Shows you the routine, then creates it. You can list, edit, disable and delete routines |
| "create an assistant for X" | Prepares a specialized subagent (name, description, tools, model, instructions), shows it, saves it only after your Allow. See [Subagents](#subagents) |
| a web page that search cannot answer | The `browser` subagent opens it (read-only) and reads it |
| voice messages | Transcribes them **locally**, no keys and no cost: `mlx_whisper` on Mac; `faster-whisper` on Linux (also ARM64) and on any Mac (`scripts/install-whisper.sh`) |

If a routine fails, it writes to you on Telegram **the reason** (login expired, usage limit, timeout, network), at most once every 6 hours.

## How it works
```mermaid
flowchart LR
  T[Telegram] -->|message| P[Telegram plugin<br/>your account only]
  P --> C[Claude Code<br/>session in tmux<br/>manual permissions]
  C -->|answer| T
  C --- R[CLAUDE.md<br/>rules]
  C --- S[taught skills<br/>.claude/skills/u-*]
  C --- A[subagents<br/>browser + yours]
  C --- B[browser subagent<br/>Playwright MCP, read-only]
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
  The same check starts a fresh conversation of the bot after 30 minutes of silence and at night (see [Speed and consumption](#speed-and-consumption)).
- **Browser:** Playwright MCP, version pinned in `package-lock.json`, with the advanced and dangerous tools removed. It lives in the `browser`
  subagent (`.claude/agents/browser.md`), so the main conversation does not carry it.
- **Core:** `scripts/gregario.py` (Python, standard library only) manages status, pause, memory, skills and routines; it is used through `scripts/gregario.sh`.

## Requirements
macOS or Linux (also Ubuntu ARM64), Node.js 20+, Python 3.9+, Bun, tmux, Claude Code with a login, a Telegram bot created with @BotFather.
For development: git and gitleaks. Windows is not supported natively (see [Windows](#windows-through-wsl2-tried-on-one-pc)).

## Installation
**The easy way, on every system:** get the code (`git clone <this-repo> gregario && cd gregario`) and run `scripts/setup.sh`. It is guided, asks before installing
anything, can be re-run (it skips what is done) and `--dry-run` shows what it would do without doing anything. `--yes` answers yes to the installation questions,
but never to the ones about what keeps acting by itself (the automatic routines, the command menu, the first start): those you answer. In order, it:
1. checks the programs: on a **Mac** it offers Homebrew; on **Ubuntu or WSL2** it prints **one `sudo` command** for the system packages, waits while you run it in another window and checks again;
   Node.js and Bun go in your home folder (`~/.local`, no `sudo`, downloads checked with SHA256);
2. installs **Claude Code** with the official installer if it is missing, and opens `claude` for the **login** and the **folder trust prompt**;
3. installs the browser (Playwright and Chromium, inside the folder); on Linux it checks the system libraries Chromium needs and prints the second `sudo` command;
4. asks for the bot token (typed hidden, it goes only into `.env`, mode 600), installs the Telegram plugin, offers voice transcription;
5. offers the automatic routines (launchd or cron), the command menu on Telegram, and the first start where you pair the bot with your Telegram account;
6. runs `scripts/doctor.sh`, which says what is left to fix.

It never uses `sudo` itself. Four things stay yours on purpose, because they are decisions about your accounts and your computer: creating the bot with @BotFather,
the Claude login, the folder trust prompt and the pairing. On a Mac this was used from the start; on Ubuntu the same steps were done by hand on one Windows PC (see below);
the installer is tested in the CI with fake programs, and **has not been tried yet on a clean Linux server or a clean Windows PC**.

**By hand (macOS)**, if you prefer not to use the installer:
```bash
brew install node bun tmux gitleaks
git clone <this-repo> gregario && cd gregario
scripts/install-hooks.sh          # secret scan on every commit
scripts/install-browser.sh        # Playwright MCP + Chromium, all inside .local/
cp .env.example .env              # then open .env in an editor and paste the bot token (not in chat!)
chmod 600 .env
claude plugin install telegram@claude-plugins-official --scope project
scripts/bot.sh                    # first start in the foreground: accept the folder trust prompt
```
In the Claude Code terminal: write to the bot on Telegram, it answers with a code, then
`/telegram:access pair <code>` and `/telegram:access policy allowlist`. From then on use `scripts/start.sh` (tmux).
Check the token with `scripts/check-telegram.sh`. For the command menu on Telegram (info, pause, resume, new): `scripts/set-telegram-commands.sh`.

**Automatic routines** (needed for the 8 o'clock routine and for the ones created from Telegram):
```bash
scripts/install-launchd.sh install          # the 8 o'clock routine
scripts/install-launchd.sh install tick     # every-5-minutes check of the routines created from Telegram
```
On Linux: `deploy/install-cron.sh` installs both. Other commands: `run`, `status`, `uninstall` (launchd) and `remove` (cron).

**Updating:** `git pull`, then write `/new` to the bot (it reads the rules in `CLAUDE.md` when a conversation starts) and run `scripts/doctor.sh`.
Your data and your own permissions are not in files that git tracks (`.env`, `.local/`, `.claude/settings.local.json`), so a pull does not touch them.
If git stops with "your local changes to `.claude/settings.json` would be overwritten", that file was rewritten by Claude Code when it installed the Telegram plugin
in an older copy (it only moved a block). Look at what changed with `git diff .claude/settings.json`; if it is only that, `git restore .claude/settings.json && git pull` is safe.

### Windows (through WSL2, tried on one PC)
Gregario does not run natively on Windows: its scripts need Bash and `tmux`, and the routines need cron or launchd.
You can run the **Linux version inside WSL2** (Windows Subsystem for Linux). It was **tried by hand on one PC** (Windows 11 Pro, Intel x86_64, Ubuntu 26.04 in WSL2, 2026-12-02);
the CI does not test it. What worked there, with the installation steps done **by hand, one by one** (the single `scripts/setup.sh` that now does them was written after that
trial and **has not been tried on Windows yet**):
- the installation, the pairing and the bot on Telegram, with the Allow button for `bash` commands arriving on Telegram;
- the 349 automatic tests (`tests/run.sh`) and the read-only browser (`scripts/test-browser.sh`, after accepting the folder trust prompt);
- the 5-minute scheduler with `deploy/install-cron.sh` (`scripts/gregario.sh status` showed "Scheduler: last check ... ago"), and a one-time reminder asked in the chat
  ("in 10 minutes ...") that arrived 11 minutes after the request;
- the login window (`browser-session login <site>`): it opened on the Windows screen, the session was saved, listed and removed;
- the bot kept answering with every window closed, once `instanceIdleTimeout=-1` was set (step 4).

**Not tried:** Windows 10, ARM PCs, voice messages, a start after a Windows restart, runs of many days. If you try it, please open an issue with the result, good or bad.
1. In PowerShell as administrator: `wsl --install -d Ubuntu`, restart if asked, and create the Linux user. If it stops with `HCS_E_HYPERV_NOT_INSTALLED`
   ("virtualization is not enabled"), turn on virtualization (Intel VT-x or AMD SVM) in the BIOS/UEFI settings of the PC and run it again.
2. Open the Ubuntu terminal and work **only inside the Linux home** (for example `~/gregario`), not in `/mnt/c/...`: it is faster and it keeps file permissions (`chmod 600 .env` does nothing on the Windows disk).
3. Get the code and run the installer: `sudo apt-get update && sudo apt-get install -y git`, then `git clone <this-repo> gregario && cd gregario` and `scripts/setup.sh`.
   It prints the two `sudo` commands you have to run (the system packages, and the libraries Chromium needs: about 50 packages, about 100 MB to download), installs Node.js, Bun,
   Claude Code and the browser, and opens `claude` for the login (it shows a link to open in the Windows browser) and the **folder trust prompt**. Until the folder is trusted,
   Claude Code ignores the tools of the project's browser subagent and `scripts/test-browser.sh` fails (it says so); once it is, that script must end with "Browser test OK."
   Then the token, the pairing and the routines are in the same installer (`crontab` may be missing on a bare Ubuntu: `sudo apt-get install -y cron`).
4. **The bot lives only while Ubuntu is running.** By default WSL stops Ubuntu when its last window closes, and the bot and the routines stop with it (seen on a real PC: after closing every window,
   `wsl -l -v` said `Stopped` and the bot did not answer). Two ways around it:
   - keep an Ubuntu window open (you can minimize it); or
   - create `%UserProfile%\.wslconfig` with `[general]` and `instanceIdleTimeout=-1` (Microsoft's documentation: "Set to -1 to disable auto shutdown"), run `wsl --shutdown` once and start the bot again
     (`scripts/start.sh`). Tried: the bot answered after 5 minutes with every window closed. Ubuntu then stays in memory, and the setting applies to all your WSL distributions: delete the file to undo it.

   After a Windows restart Ubuntu is stopped: open it and run `scripts/start.sh` again (an automatic start was not built).

## Subagents
A subagent is a small specialist the bot can delegate to. **None is active by default** (apart from the built-in, read-only `browser`):
you choose or create your own, without touching the code.
- **Examples:** `examples/agents/` has `research`, `university` and `jobs`. List them with `scripts/gregario.sh agent examples`, activate one with
  `scripts/gregario.sh agent add <name> --example <example>`.
- **From Telegram:** "create an assistant for X" (or "I don't need the jobs one any more"). The bot prepares name, description, tools, model and
  instructions, shows them, and saves only after your Allow button. Claude Code picks the new subagent up within seconds, no restart.
- **First start:** if you have no subagents yet, the bot asks you 3 or 4 short questions (what you do, what you want help with) and proposes which
  examples to activate or which to create. It asks once; `scripts/gregario.sh agent onboarding done` ends it.
- **Commands:** `scripts/gregario.sh agent list` / `show <name>` / `examples` / `preview` / `add` / `edit` / `disable` / `enable` / `remove`.
  Your subagents are files `.claude/agents/u-<name>.md` (kept out of git); a disabled one is moved to `.local/agents-disabled/`.
- **Limits, checked by the program:** at most **6 active**; tools only from `WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob` (no Bash, Write or Edit);
  model `sonnet` or `haiku`; a short name and description are required. The program writes the file itself from the checked fields (no raw header,
  so no extra settings, MCP servers or hooks), and refuses instructions that try to remove confirmations or safety rules; the rules in `CLAUDE.md`
  always apply to subagents. `scripts/doctor.sh` checks that hand-edited files still respect this.

## Routines created from Telegram
You define them in plain words ("every Monday at 9 do X"): the bot shows you the routine, you confirm, it saves it. The limits are in the **code**, not only in the instructions:
- at most **5 active routines that use Claude** (web search, browser, "news for you"), plus up to **20 messages and reminders** (fixed texts and one-time reminders):
  the script sends those without calling Claude, so they do not weigh on your subscription; and never more often than **once an hour**;
- **news for you**: `--interests` makes a routine that, at most once a day (weekly by default), searches the web with what is in your memory and sends
  up to 3 items with links; it never sends a link it already sent, and with an empty memory it just asks you what you like. Only routines you create
  do this: the bot never writes to you on its own;
- allowed schedules: `daily 08:30`, `weekly mon,thu 09:00`, `monthly 1 09:00`, `hourly 15`, and `once 2026-12-24 09:00` for a **one-time reminder** (computer or server time).
  A one-time routine is deleted after it is sent (a pending reminder counts among the 20 messages and reminders; a one-time routine with a prompt counts among the 5 that use Claude); if the computer was off or the routines were paused for more than 6 hours,
  you get a "missed reminder" message instead. A failed fixed message is retried up to 3 times, a one-time AI routine only once;
- a routine **can only search the web and write a text** that reaches you on Telegram: no Bash, files, email, forms, job applications. It can also **read
  the pages of the sites you list** with the read-only browser (`--browser --sites <site>`, next point);
- a **browser routine** (`--browser --sites www.example.org`, up to 5 sites) opens and reads pages, unattended: no clicks, no forms, and it never logs in by itself (if a page needs a login it stops and says so;
  for a site where you logged in by hand it reuses that session, see [Sites where you are logged in](#sites-where-you-are-logged-in-sessions)). It uses an isolated in-memory browser profile (nothing is saved, no clash with the bot's own browser), no connectors, the block list of
  banks and payments, and only your sites as trusted origins (Playwright says this is a limit, not a security boundary, and it does not cover redirects).
  It respects `robots.txt` unless you made the exception for that exact site;
- a routine can name one of your subagents (`--agent <name>`): its instructions are added to the routine, whose tools stay web search only;
- a routine uses the `sonnet` model, or `haiku` for short simple texts (`--model haiku`; the good-morning routine uses it);
- a reminder with a **fixed text** ("remind me on the 28th to cancel X", `--message "<text>"`) is sent by the script without calling Claude at all;
- before sending, the script **checks that the links in the text answer** and removes the lines whose links do not, with a note saying how many.
  It makes one `HEAD` request per link from your computer (a small `GET` if a site refuses `HEAD`), reads no page content, asks for at most 15 links,
  and never requests private, loopback or link-local addresses (also checked on redirects). If no link can be verified at all (no connection), the text is sent as it is, with a note;
- the text of the results goes through a filter that removes the sites in `config/blocked-domains.txt` (LinkedIn, Indeed, Glassdoor, TikTok, Fiverr, Upwork, Facebook, Instagram);
- if the Mac was asleep, a routine runs on wake-up if less than 3 hours have passed since its time; with `/pause` the skipped runs are **not** made up (a pending one-time reminder is kept: it is sent after `/resume`, or announced as missed);
- a new routine never runs for a time that has already passed.

A ready-made template is in `routines/examples/part-time-jobs.prompt.md` (part-time shift jobs; adapt it with your own area):
```bash
scripts/gregario.sh routines add part-time-jobs --schedule "daily 08:30" \
  --description "Part-time shift jobs" --tools WebSearch < your-text.md
```
Options of `routines add`, `edit` and `preview` (the text of the routine goes on stdin, unless you use `--message`, `--interests` or `--browser` without a text):
- `--schedule "<when>"` and `--description "<one line>"` are needed; `--tools WebSearch`, `--model sonnet|haiku`, `--agent <name>` are optional;
- `--message "<fixed text>"` sends that text without Claude; `--browser --sites <site>[,<site>]` reads those pages with the read-only browser;
- `--interests` is the "news for you" routine (default text; add `--prompt-stdin` to give your own text on stdin); `--no-repeat` never sends a link already sent
  (applied automatically with `--interests`);
- then `routines list`, `show <name>`, `enable <name>`, `disable <name>`, `remove <name>`, and `scripts/run-routine.sh <name> --dry-run` to run one without sending.

To make routines write in a specific language, set `GREGARIO_LANGUAGE` in `.env` (for example `Italian`). Without it, a routine answers in the language of its own instructions.

## Daily use
| What | Command |
|---|---|
| Start the bot in the background | `scripts/start.sh` |
| Look at it / detach | `tmux attach -t gregario` / `Ctrl-b` then `d` |
| Stop it | `scripts/stop.sh` |
| Status, pause, resume | `scripts/gregario.sh status` / `pause` / `resume` |
| Routines | `scripts/gregario.sh routines list` / `show <name>` / `add` / `edit` / `remove` / `enable` / `disable` |
| Sites where you let the browser skip `robots.txt` (`add`: from the chat with Allow, or in a terminal) | `scripts/gregario.sh browser-sites list` / `check <site>` / `add <site>` / `remove <site>` |
| Sites where you logged in by hand, for the bot to read (`login`: terminal only, on the computer with a screen) | `scripts/gregario.sh browser-session list` / `check <site>` / `login <site>` / `remove <site>` / `refresh` / `verify` (`refresh` rebuilds the generated files, the doctor tells you when; `verify` checks them) |
| Try the browser on a public page | `scripts/test-browser.sh` |
| Preview a routine without saving it | `scripts/gregario.sh routines preview <name> <same options as add>` |
| Memory (at most 50 entries and 5000 characters) | `scripts/gregario.sh memory list` / `find <words>` / `add "<sentence>"` / `forget <id>` |
| New conversation now | `scripts/gregario.sh new` |
| How heavy is the bot's context? | `scripts/measure-context.sh` (real tokens per request; `--legacy` for the old flags) |
| Taught skills | `scripts/gregario.sh skill list` / `show <name>` / `remove <name>` |
| Subagents | `scripts/gregario.sh agent list` / `examples` / `add` / `edit` / `disable` / `enable` / `remove` |
| Try a routine without sending | `scripts/run-routine.sh <name> --dry-run` |
| Guided setup / diagnosis | `scripts/setup.sh` / `scripts/doctor.sh` (`--offline`, `--quiet`) |
| Look for secrets in the repo | `scripts/scan-secrets.sh` |
| Check before making the repo public | `scripts/prepublish-check.sh` |
| Install voice transcription (Linux, or Mac without `mlx_whisper`) | `scripts/install-whisper.sh [small\|medium\|large-v3-turbo]` |
| Run all checks | `tests/run.sh` |

**Keeping the Mac awake (macOS).** The bot starts under `caffeinate -i` (`scripts/bot.sh`), so an idle Mac does not go to sleep and the bot and the routines keep working.
- It stops **idle** sleep only: the screen can turn off. **Closing the lid of a laptop still puts it to sleep** (unless the power is plugged in and an external display is connected);
  leave the lid open and plug in the power. Gregario never uses `sudo` or changes system power settings.
- `scripts/doctor.sh` tells you whether the running bot is under `caffeinate`. A bot started before this existed becomes protected at its next restart (`/new`).
- To turn it off: `GREGARIO_NO_CAFFEINATE=1` in `.env`. On Linux there is no `caffeinate`: nothing changes (a server does not sleep).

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
  at most 5 active routines that use Claude (messages and reminders, which do not call Claude, have their own limit of 20), never more than once an hour,
  web search only, effort `low`. Do not work around these limits.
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
- **Subagents** only have web search and reading (a test and `scripts/doctor.sh` check it); the program refuses any other tool and any instruction that tries to remove a confirmation. Playwright's advanced tools (code execution, cookies, upload) and the Gmail and Google Drive/Docs/Sheets/Slides/Calendar connectors are **denied already in the repository** (`.claude/settings.json`), so also on a freshly cloned machine.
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
| `.local/browser-sites.txt` | your `robots.txt` exceptions (site names only) | `browser-sites remove <site>` or delete the file |
| `.local/browser-sessions/` (and the generated `.claude/agents/browser-session.md`) | the logins you saved: **cookies, worth as much as a password** (folder 700, files 600) | `browser-session remove <site>` or `scripts/wipe-data.sh` |
| `.local/transcripts/` | text of the voice messages you sent to the bot | `scripts/wipe-data.sh` |
| `.local/memory.md` | your preferences ("remember that…") | `scripts/wipe-data.sh` or `memory forget` |
| `.local/routines/` | routines created from Telegram (with their text) | `scripts/wipe-data.sh` or `routines remove` |
| `.local/state/` | run log, pause, times already run, when the bot was last used (only a time, not the messages) | `scripts/wipe-data.sh` |
| `.local/logs/` | routine logs (errors, not the message text) and `restart.log` (when a new conversation started) | `scripts/wipe-data.sh` |
| `.local/browser-profile/`, `.local/browser-output/` | cookies and logins of visited sites, screenshots | `scripts/wipe-data.sh` |
| `.claude/skills/u-*/` | the procedures you taught | `scripts/gregario.sh skill remove <name>` |
| `.claude/agents/u-*.md`, `.local/agents-disabled/` | your subagents (active and disabled) | `scripts/gregario.sh agent remove <name>` |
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
The bot is an **agent**, not a chat: for every message it takes 3 to 13 steps, and every step carries the whole context with it
(Claude Code's own instructions and tools, `CLAUDE.md`, the memory, the conversation so far). Less context = fewer tokens on every step.
What the project does about it, measured with `/context` in an interactive session with the same connectors (2026-12-01):

| Step | Context |
|---|---|
| Before | 43,600 tokens |
| The bot ignores the settings in your home folder (global plugins and skills, advisor), bundled skills off, no automatic memory | 36,300 |
| 16 built-in tools a Telegram assistant does not need are removed (in-session schedulers, notifications, worktrees...) | 33,000 |
| `CLAUDE.md` shortened (2.9k to 1.4k): instructions moved into skills loaded only when needed | 31,800 |
| The browser moved into its own subagent | 31,800 |

That is **27% less on every step**. Nothing was removed that the bot needs: connectors, the browser, subagents and memory are all there.
Other savings are not in that number: a fresh conversation after 30 minutes of silence and every night (the history stops growing and being re-read),
the good-morning routine on `haiku`, and reminders with a fixed text that no longer call Claude.
- `scripts/measure-context.sh` measures the fixed cost per request with `claude -p` (median of valid runs; it discards runs where a connector was not connected).
  It does not load the Telegram channel and has no conversation, so its numbers are lower than `/context` in the live bot and cannot be compared with them.
- Settings (all optional, in `.env`): `GREGARIO_MODEL` (default `sonnet`), `GREGARIO_EFFORT` (default `medium`), `GREGARIO_SETTINGS_SOURCES`
  (default `project,local`; `all` also reads the settings in your home folder).
- Measured earlier on a Mac: a trivial question with no tools takes about 1.5 s at any effort level, and a routine with web search about 20 seconds.
- Loading all tools upfront (`ENABLE_TOOL_SEARCH=false`) makes the context bigger, not smaller.
- A new conversation also starts with `/new`; to do it by hand: `scripts/stop.sh && scripts/start.sh`.

## Rules about websites
- The bot respects `robots.txt` and the sites' terms, and does not work around captchas or blocks (skill `.claude/skills/visit-site`).
- No automation on sites that forbid it (LinkedIn, Indeed, TikTok, Fiverr and the others in `config/blocked-domains.txt`), no scraping, and the bot never
  logs in by itself (the only way to a site with a login is a session you made by hand, see below).
- It **never applies** for anything and sends nothing to anyone on your behalf.
- **Your own exception for `robots.txt`.** If a site's `robots.txt` asks programs not to read it, the bot refuses. You can make an exception for one
  exact site (not its subdomains, never a site on the block list, never an IP address, never a bank or payment site), in two ways:
  **in the chat** (ask for that exact site: the bot explains the risks, runs `browser-sites add <site> --chat` and **you confirm with the Allow button**;
  at most 3 sites a day from the chat and 20 on the list; the command is never pre-approved: the project makes it always ask and the doctor checks your local file),
  or **in a terminal** (`scripts/gregario.sh browser-sites add <site>`, you retype the name to confirm). Every addition (it says if it came from the chat) and every use is
  logged in `.local/logs/browser-sites.log`. Remove a site with `browser-sites remove`. A saved **login** is different: only you, in a terminal, never from the chat.
  The exception skips only the `robots.txt` step: the site's own terms and your account's rules still apply to you and the risk is yours; login, forms and
  captchas stay forbidden, and the browser does **not** pretend to be a person (no spoofed identity, no anti-detection tricks). It applies when you ask the
  bot in chat, and to browser routines for the sites they list.
- The flag `--disable-blink-features=AutomationControlled`, which Playwright MCP adds by default to hide automation,
  is turned off in `playwright-mcp.config.json`.

### Sites where you are logged in (sessions)
For a page behind a login (for example your university's lessons page) you log in **yourself, once**, and the bot reuses that session to **read**:
1. In a terminal, on the computer where Gregario runs: `scripts/gregario.sh browser-session login <site>`. Read the warning, retype the site name,
   a browser window opens, you log in as you always do (password, two-step code) and press Enter in the terminal. Gregario never sees your password.
2. Only the cookies and local storage of that **exact site name** are kept (what the window collected for other sites is thrown away), in
   `.local/browser-sessions/` (folder mode 700, files 600, never in git, deleted by `wipe-data.sh`). Banks, payments, IP addresses and sites on the
   block list are refused.
3. The bot then reads that site with the `browser-session` subagent (the same four read-only tools: no clicking, no typing, no forms), in chat and in
   browser routines that list the site (`--browser --sites <site>`). Each run has its own isolated browser, so chat and routines never block each other.
   If the session has expired the page shows a login: the bot stops, says so, and you log in again. `browser-session list` flags logins older than 14 days.
4. **A heads-up before it gets old.** When a saved login is 10 days old, the scheduler sends you **one message** on Telegram (only the site name and its age, between
   09:00 and 20:59, never while paused, once per login; if sending fails it tries again at most once an hour). Claude is not called. Log in again when you are at your computer;
   a new login starts the count again. To renew from far away, use SSH or your computer's screen sharing yourself: the login cannot be started from Telegram.

What you should know, honestly:
- **The cookies are worth as much as a password.** Whoever can read that folder uses your session. Keep the disk encrypted (FileVault, LUKS) and do not
  copy the folder between computers. The login needs a screen: a server without one cannot do it, and it cannot be done from Telegram.
- **It is a limit, not a wall.** The bot can only open the exact sites you saved (Playwright's "allowed origins"), but Playwright itself documents that
  this is not a security barrier and does not stop redirects. The session file holds the cookies of all your saved sites, loaded in every run.
- **A page the bot reads is untrusted text.** The subagent is told never to type and never to open links that act (logout, delete, confirm, buy...), but a
  link is still a request: use this only for sites where merely opening a page is harmless.
- **Terms and sites' rules.** Many sites forbid automatic access to accounts, and some refuse a login in an automated browser (Google sign-in does).
  Gregario does not try to get around either: the risk on your account is yours, as with the rest of this project.
- Not built, on purpose: typing in search boxes, clicking, and a password-manager integration that would log in for you.

## Tests and automatic checks
```bash
tests/run.sh      # syntax, shellcheck and 340+ tests (Python, standard library only; a few minutes)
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
- **The bot is up but does not answer, and `scripts/check-telegram.sh` shows messages waiting:** the Telegram plugin is not running (the doctor says so).
  Restart with `scripts/stop.sh && scripts/start.sh`. Two causes are known: a restart started from inside another Claude Code session (`bot.sh` now starts from a clean state),
  and an old `enabledMcpjsonServers` list left in `.claude/settings.local.json` (the project no longer has a `.mcp.json`: delete that line).
- **The bot seems stuck:** it is probably waiting for a permission from you. `tmux attach -t gregario` and answer (leave with `Ctrl-b` then `d`, never with `Ctrl-C`).
- **`/status` answers "Paired as ...":** that is the Telegram plugin, not Gregario. Write `/info` (or `/stato`).
- **On Windows the bot stops when I close Ubuntu:** see step 4 of the [Windows](#windows-through-wsl2-tried-on-one-pc) section. `tmux attach` says "no sessions" when it has happened.
- **`scripts/test-browser.sh` fails and the log says "this workspace has not been trusted":** run `claude` once in the project folder and accept the trust prompt.
- **⚠️ message from a routine:** it gives the reason. If it is an expired login, open `claude` and run `/login`. Details: `/info` and `.local/logs/`.
- **`/info` says "Scheduler: not active":** the periodic check is missing: `scripts/install-launchd.sh install tick` (Mac) or `deploy/install-cron.sh` (Linux).
- **One bot per token:** do not start two copies (Mac and server) together.

## Running it on a Linux server (optional)
For those who want to run it on a server (for example Oracle Cloud Always Free, Ubuntu ARM64) there are `deploy/oracle-guide.md` and the same `scripts/setup.sh` (`deploy/setup-oracle.sh` just starts it).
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
