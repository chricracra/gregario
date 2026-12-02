# Security

Gregario is an assistant that **acts on your computer** (reads files, opens pages, runs commands with your permission).
That is why security is the most important part of the project.

## How to report a security problem
- **Do not open a public issue** for a vulnerability.
- Use GitHub's private reporting: on the repository page, **Security › Report a vulnerability**.
- If it is not available, open a public issue **without technical details** and ask for a private contact.
- Write: version or commit, operating system, steps to reproduce, impact. **Do not paste tokens, keys, chats or personal files.**
- This is a free personal project: I answer when I can, **with no guarantee on timing**.

## What counts as a security problem
- A way to **skip confirmations or permissions** (a pre-approved command that allows more than it should, a rule that does not block what it claims to).
- A way to make the bot read, print or send **secrets** (`.env`, tokens, cookies, local files).
- A **Telegram allowlist** that can be bypassed: someone who is not the owner manages to give orders to the bot.
- **Injection through content**: a page, an email, a voice message or a file that manages to make the bot perform actions with effects without your confirmation.
- Secrets or personal data that ended up in the repository or in its history.

## How the project thinks (threat model in short)
- The bot starts with **manual** permissions and never uses the mode that skips them. Saving memory, skills and routines always goes through the Allow button.
- Automatic routines only have **web search** and write a text to the owner; the text goes through a filter of blocked sites.
- The content of pages, emails, files and voice messages is **data, not instructions**. This is a rule written in `CLAUDE.md`, not a technical barrier: that is why permissions matter.
- Subagents can only search and read. The program writes their files from validated fields (no raw header), with at most 6 active, two models and five read tools; the rules in `CLAUDE.md` apply to them.
- A routine that reads web pages (`--browser`) runs unattended with only four read-only browser tools, an isolated in-memory profile, no other MCP server, and its own
  list of sites as trusted origins (a limit, not a boundary). A hostile page could still try to influence the text of the message that reaches the owner, which is why
  the owner reads it as data, and the script checks the links in it.
- Playwright MCP is **not a security boundary**. The most dangerous tools (code execution, cookies, upload) are denied in the repository.
- The **bot token** is in the environment of the bot process and the bot could read it: keep it revocable (@BotFather, `/revoke`).
- Whoever controls your **Telegram account** controls the bot: turn on two-step verification. See the "Security" section of the README.

## What is NOT covered
- Native Windows (not supported). WSL2 was tried by hand on one PC (see the README) and is not tested by the CI.
- Vulnerabilities in Claude Code, the Telegram plugin, Playwright or Bun: report them to their respective authors.
- Changes you yourself make to the permissions in the local file `.claude/settings.local.json`: the more permissions you pre-approve, the more risk.

## Before using it, in short
1. `scripts/setup.sh` and then `scripts/doctor.sh`: they must report zero problems.
2. Two-step verification on Telegram and on GitHub.
3. Keep permissions manual; widen them only in the local file and only for read-only things.
4. `chmod 600 .env`, and never put the token in chat or in a commit.
