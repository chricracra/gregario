# Moving Gregario to Oracle Cloud Always Free (Ubuntu ARM64)

First read the section "Doubts to clear up". The scripts in this folder are written for Linux ARM64
but **have not been tested on Oracle** (development was done on a Mac): read them before running them.
In this guide **[YOU]** = you do it by hand, **[SCRIPT]** = a script in the repo does it.

## 0. Doubts to clear up first
1. **Idle instances.** Oracle's documentation says that idle Always Free instances *may be reclaimed*:
   idle = for 7 days, CPU (95th percentile) below 20%, network below 20% and, for A1, memory below 20%.
   A bot that is almost always idle risks falling into this. The page does not say what happens to the instance, nor whether upgrading to
   "Pay As You Go" avoids reclamation (it only says that Always Free resources stay free). Ask Oracle for confirmation before relying on it.
2. **Anthropic's terms.** It has not been verified that the terms allow an unattended session on a server, nor the use of the same login
   on two machines at once. Read the official terms and the "Responsible use and terms" section of the README before continuing:
   keep routines light and do not share your login with others.
3. **Login that expires.** The login does not last forever: when it expires, the routine sends you a ⚠️ alert and you have to run `/login` again.
   That is why `claude setup-token` (a long-lived token in environment variables) is **not** used: it would mean reusing your login token in the code.
4. **Resources.** Claude Code asks for at least 4 GB of RAM. The Oracle page I read gives a free total of 2 OCPU and 12 GB for Ampere A1
   (re-check the current numbers): use a single VM with 2 OCPU and 12 GB, or at least 4 GB.

## 1. Account and machine **[YOU]**
- Create the Oracle Cloud account yourself (this project never creates accounts for you). Turn on 2FA.
- Create a `VM.Standard.A1.Flex` VM with an **Ubuntu** image (22.04 or 24.04, aarch64), 2 OCPU, 12 GB, 50 GB disk.
- SSH key: generate it on your Mac (`ssh-keygen -t ed25519`) and paste **only the public key** into the form. No passwords are needed.
- Network: keep **only port 22** open, limited to your IP if you can. The bot connects outward: no inbound ports are needed.

## 2. First login and system **[YOU, with sudo]**
```bash
ssh ubuntu@<VM-IP>
sudo apt-get update && sudo apt-get upgrade -y
sudo timedatectl set-timezone <Your/Timezone>      # IMPORTANT: Oracle starts in UTC, otherwise "8 o'clock" is not your 8 o'clock
sudo apt-get install -y git curl unzip tmux python3 python3-venv xz-utils ca-certificates
```

## 3. Claude Code **[YOU]**
Official native method, without sudo (you can verify the signature as described in Claude Code's documentation):
```bash
curl -fsSL https://claude.ai/install.sh | bash
```
Alternatively the signed apt repository (official documentation: `code.claude.com/docs/en/setup`).
Then the **login, which you do yourself**: run `claude`; if the browser does not open, copy the address it shows you,
open it on your computer and paste the code into the terminal. Check with `claude auth status --text`.
The credentials are in `~/.claude/.credentials.json` (mode 600): do not copy them elsewhere.

## 4. The code **[YOU]**
If your repo is private, use a read-only **deploy key**, not your password.
```bash
ssh-keygen -t ed25519 -f ~/.ssh/gregario_deploy -N ""
cat ~/.ssh/gregario_deploy.pub        # paste this line on GitHub: repo > Settings > Deploy keys (WITHOUT "write access")
GIT_SSH_COMMAND="ssh -i ~/.ssh/gregario_deploy -o IdentitiesOnly=yes" git clone git@github.com:<YOUR-USER>/gregario.git
cd gregario
```

## 5. Preparation and setup **[SCRIPT, with you at the keyboard]**
```bash
scripts/setup.sh
```
This is the same guided installer as on a Mac (`deploy/setup-oracle.sh` still exists and just starts it). On Ubuntu it:
- prints **one `sudo` command** for the system packages, waits while you run it in another window, and checks again (the script never uses `sudo` itself);
- installs Node.js and Bun in your home (`scripts/install-runtimes.sh`, with a SHA256 check), and Claude Code with the official installer (it asks first);
- opens `claude` for the login and the folder trust prompt, installs Playwright MCP and Chromium inside the folder, and prints the **second `sudo` command**
  (the system libraries Chromium needs: it is `playwright install-deps`, read what it installs);
- asks for the bot token (hidden), installs the Telegram plugin, offers the routines (cron), the command menu and the first start with the pairing.

You can re-run it whenever you like: it skips what is already done. Steps 6 and 7 below are what it does, written out in case you prefer to do them by hand.

## 6. The token **[YOU]**
Do not paste it in chat and do not pass it on the command line (it would end up in the shell history):
```bash
cp .env.example .env
nano .env && chmod 600 .env
```
One bot per token: **stop the one on the Mac** (`scripts/stop.sh` and `scripts/install-launchd.sh uninstall`) before starting the one on the server.
To avoid redoing the pairing you can copy `.local/telegram/access.json` from the Mac (it contains your Telegram ID); otherwise redo the pairing.

## 7. Plugin and first start **[YOU]**
```bash
claude plugin install telegram@claude-plugins-official --scope project
scripts/bot.sh
```
The first time, the folder trust prompt appears: **it must be approved here, in the terminal**
(Telegram does not forward it). If you did not copy the allowlist: pairing with `/telegram:access pair <code>` and `/telegram:access policy allowlist`.
Leave with `/exit`, then:
```bash
scripts/start.sh              # starts in tmux
tmux attach -t gregario       # to look at it; Ctrl-b then d to detach
```

## 8. Routines **[SCRIPT]**
```bash
deploy/install-cron.sh                        # the 8 o'clock routine + every-5-minutes check of the routines created from Telegram
scripts/run-routine.sh morning --dry-run      # try without sending
scripts/run-routine.sh morning                # real send
scripts/gregario.sh status                    # (or /info from Telegram) must say "Scheduler: last check ... ago" within 5 minutes
```
The script warns you if the server is in UTC. If the "8 o'clock" is wrong, the time zone is not set (step 2).

**Personal data to bring from the Mac, if you want it** (they are outside git, you copy them yourself, for example with `scp`; it is your choice):
- `.local/routines/` (routines created from Telegram), `.local/memory.md` (memory), `.claude/skills/u-*/` (taught procedures);
- `.local/telegram/access.json` (allowlist), if you do not want to redo the pairing.
- The **relaxed permission profile** (`.claude/settings.local.json`) must **not** be copied as it is: it contains Mac paths. On the server create it starting from `.claude/settings.fluid.example.json` (and after the first start approve the `playwright` MCP consent). The main protections (Playwright's advanced tools and the Gmail/Drive/Docs/Sheets/Slides/Calendar connectors denied) are already in the repository, so they are there even without this file.
Routines created on the Mac run from the server only if the Mac **no longer** runs them: stop it (`scripts/stop.sh`, `scripts/install-launchd.sh uninstall` and `uninstall tick`).

**Voice messages on the server:** `mlx_whisper` is Mac-only, so on the server a portable engine is used, `faster-whisper`: CPU only, offline, no keys and no cost.
You install it with `scripts/install-whisper.sh` (about 700 MB between libraries and model, all inside the folder; it downloads the model only once).
- I verified that prebuilt packages already exist for Ubuntu ARM64 (22.04 and 24.04), and I tried it on a Mac. **I did not try it on Oracle.**
- It is less accurate than the large model used on the Mac: on the test voice message the text from the `small` model was only 58% similar. For more accuracy `scripts/install-whisper.sh medium` (slower, more memory); for more speed `base`. The model is set in `.env` with `WHISPER_MODEL`.
- How slow it will be on 2 ARM cores I do not know: on this Mac it is 4.7 seconds for 6 seconds of audio. Measure it with a real voice message.
- Without the engine, the bot answers that it cannot understand the voice message and asks you to write in text.

**Optional check after installing:** `tests/run.sh` (needs `bash`, `perl` and `python3`; shellcheck is optional).

## 9. Restart after a reboot (optional)
**[YOU, with sudo, once]** `sudo loginctl enable-linger "$USER"` — then **[SCRIPT]** `deploy/install-systemd.sh`.
Do it only after the first manual start (step 7), otherwise the service stays stuck on the trust prompts.

## 10. If the bot gets stuck
The bot asks for permission for every action that is not pre-approved. If you do not answer, it **waits** (it does not break).
1. **From Telegram:** for Bash the request also arrives in chat, with the Allow and Deny buttons (verified on 2026-12-01). The first message only says
   "Permission: Bash": to see the command tap **See more** before approving. For other tools (for example the browser) it is not
   tested yet: run a test from home before counting on it while away. If it does not arrive, use point 2.
2. **From SSH:** `ssh` into the server and `tmux attach -t gregario`, then answer the request. From a phone, apps like Termius work.
3. **For things you repeat often:** pre-approve in `.claude/settings.json` only precise, read-only tools (as is already done for `reply`).
   Never the actions that change something.
4. **For scheduled tasks:** turn them into routines (`routines/<name>.prompt.md` and `scripts/run-routine.sh`): with `claude -p` whatever is not
   pre-approved is simply refused, it does not wait.
5. **Chromium does not start** (sandbox or namespace error): it is a possible symptom on Ubuntu, I have not verified it. First check the system libraries
   from step 5 and the messages in `.local/logs/test-browser.log`. Do not use `--no-sandbox` as a first fix: it removes a browser protection.
6. **The bot does not answer at all:** `claude auth status --text` (login expired? run `/login` again), `scripts/check-telegram.sh` (token),
   `tmux ls` (is the session there?), and one bot per token (error 409 = two copies active).

## 11. Server security
- SSH with a key only, no password. No inbound ports other than 22.
- Updates: Ubuntu installs security ones by itself; from time to time run `sudo apt-get update && sudo apt-get upgrade`.
- The server holds the bot token and the Claude login: protect SSH access the way you protect your phone.
- Deleting data: `scripts/wipe-data.sh` and the table in the README.
