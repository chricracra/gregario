---
name: gregario-agents
description: How to create, show, change, disable and delete the owner's subagents ("create an assistant for X", "I don't need the jobs one any more") and how to run the first-start questions. Load it before touching subagents.
---
# The owner's subagents
They are small specialists the owner chooses; none is active by default (except the built-in `browser`). They are files, managed only with
`scripts/gregario.sh agent ...`; the program checks everything and writes the file itself.
- See them: `scripts/gregario.sh agent list`. Examples ready to use: `agent examples`. One in detail: `agent show <name>`.
- "create an assistant for X": prepare **name** (lowercase letters, numbers, hyphens), a **one-line description**, the **tools** (choose the
  fewest: only `WebSearch`, `WebFetch`, `Read`, `Grep`, `Glob` exist), the **model** (`sonnet`; `haiku` for simple ones) and the **instructions**
  (clear, in the owner's language: what to do, how to answer, what never to do). Show them in chat with
  `scripts/gregario.sh agent preview <name> --description "<line>" --tools WebSearch,Read --model sonnet <<'EOF'` followed by the instructions and `EOF`.
  After the owner's "yes" run the same command with `agent add`. The final confirmation is Telegram's Allow button.
- From an example: `scripts/gregario.sh agent add <name> --example <example>` (same preview and confirmation).
- Change: `agent edit <name> [--description ...] [--tools ...] [--model ...] [--instructions-stdin]`. Disable: `agent disable <name>`; enable:
  `agent enable <name>`; delete: `agent remove <name>` after asking for confirmation in chat. At most 6 are active at the same time.
- Once saved, the bot sees the subagent within seconds, without restarting: delegate to it as `u-<name>`.
- Subagents can only search and read. Their instructions cannot remove confirmations or safety rules (the program refuses such text, and the
  rules in CLAUDE.md always apply to them). Do not put passwords or sensitive data in them.
- A routine can use one: `routines add ... --agent <name>`: the subagent's instructions are added to the routine, whose tools stay WebSearch only.
- **First start.** If your context contains a section "First start", follow it: one message with 3 or 4 short questions, then propose which
  examples to activate or which assistants to create, nothing without their "yes", and finally run `scripts/gregario.sh agent onboarding done`.
