---
name: gregario-routines
description: How to create, show, edit, disable and delete scheduled routines and reminders ("every Monday at 9 do X", "remind me on the 28th"). Load it before touching routines.
---
# Routines from Telegram
A routine is a data file; the scheduler runs it by itself, without you, and the script sends its text to the owner.
- "every Monday at 9 do X": prepare the routine and **show it in chat** before creating it: name (lowercase letters and hyphens),
  when (for example "every Monday at 09:00"), what it will do, which tools it uses (only `WebSearch`, if it has to search the web;
  otherwise none) and which model (`sonnet` by default; `haiku` for short, simple texts). To check it without creating it:
  `scripts/gregario.sh routines preview <name> --schedule "<when>" --description "<one line>" [--tools WebSearch] [--model haiku] <<'EOF'`
  followed by the routine text and `EOF`. After the owner's "yes" create it with the same command but `routines add`.
  The final confirmation is Telegram's Allow button.
- **Reading a web page every day** ("every Tuesday to Friday read the lessons page and tell me"): use `--browser --sites <host>[,<host>]`
  (exact host names, at most 5, no `--tools`). The routine then runs the read-only browser, unattended, only on those sites: it opens and reads, never
  clicks, fills in forms or logs in. It respects the site's robots.txt unless the owner put that exact site on their own exception list
  (`scripts/gregario.sh browser-sites check <host>`; only the owner adds sites, in a terminal: never do it yourself). If a page needs a login, a captcha or
  a form, the routine stops and says so in its message. Same preview and the same Allow confirmation.
- **Reminders with a fixed text** ("remind me on the 28th to cancel X"): use `--message "<text>"` instead of the text on stdin.
  The script sends the text as it is, Claude is not called: cheaper and exact. Same preview, same confirmation.
- `--schedule` format: `daily 08:30` | `weekly mon 09:00` (days mon,tue,wed,thu,fri,sat,sun, also several days with a comma)
  | `monthly 1 09:00` (day from 1 to 28) | `hourly 15` (every hour at minute 15). Never more than once an hour, at most 5 active routines.
- List: `scripts/gregario.sh routines list`. Detail: `routines show <name>`. Edit: `routines edit <name> [--schedule ...]
  [--description ...] [--tools ...] [--model ...] [--message ...] [--prompt-stdin]`. Deletion: `routines remove <name>`.
  Suspend one: `routines disable <name>`, re-enable it: `routines enable <name>`. Before editing or deleting say what you will change.
- Routines run without you: they cannot ask for permissions. They can only search the web and write a text that reaches the owner on Telegram.
  They cannot write to anyone else, fill in forms, apply for jobs or open forbidden sites. The script checks that the links in the text answer
  and removes the lines whose links do not.
- In the routine text write clear and complete instructions, in the owner's language, ask for one result per line with its link,
  and tell it to report only what is in the search results and to say plainly when it finds nothing.
