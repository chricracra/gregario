# Contributing to Gregario

Thanks for your interest! Gregario is a personal project made public so that others can copy it and adapt it with their own accounts.
You can write issues and pull requests in **English or Italian**.

## Principles (not negotiable)
1. **Privacy.** No personal data in the repository: neither yours nor anyone else's (names, emails, Telegram IDs, cities, paths on your computer, chats).
   Examples use placeholders. Run `scripts/prepublish-check.sh` before opening a pull request.
2. **Cautious permissions.** In the repository only Telegram's `reply` is pre-approved. One more permission in the repository (`.claude/settings.json`)
   will not be accepted: it goes in the user's local file, with the example in `.claude/settings.fluid.example.json`.
3. **Never skip confirmations.** No mode that skips permissions, no API keys, no use of login tokens in the code.
4. **Respect for websites.** No automation on sites that forbid it (list in `config/blocked-domains.txt`), no bypassing of captchas or blocks.
5. **Changes to sensitive files are explained.** If you touch `.claude/settings.json`, `CLAUDE.md`, `scripts/bot.sh`, `scripts/run-routine.sh` or the subagents,
   explain in the description why it does not weaken any protection.

## How to work
```bash
git clone <your-fork> gregario && cd gregario
scripts/setup.sh --dry-run        # see what it would do
scripts/install-hooks.sh          # secret scan on every commit (needs gitleaks)
tests/run.sh                      # syntax, shellcheck and tests: they must pass
```
- Python standard library only (3.9+) and Bash; no new dependencies without a good reason, and they must be added to `THIRD_PARTY.md` with their license.
- Scripts pass `shellcheck` with no warnings. If you silence one, write why in the comment.
- Every change in behavior has a **test** (temporary folders and fake programs are used: no network, no Telegram, no real messages).
- Small, clear commits. No secrets, ever: the commit is blocked if gitleaks finds one.
- It must work on **macOS and Linux** (also Ubuntu ARM64). If you cannot try one of the two, say so in the pull request.

## Before opening the pull request
- [ ] `tests/run.sh` passes
- [ ] `scripts/prepublish-check.sh --skip-tests` finds no problems
- [ ] no personal data, no path of your computer
- [ ] documentation updated (README, server guide) if the behavior changes
- [ ] explained how you tried it and what you could **not** try
