#!/usr/bin/env python3
"""Gregario doctor: checks the installation and says what to fix. Standard library only (Python 3.9+).

Levels: ✔ ok, i information, ! warning (to look at), ✘ problem (to fix: the program's exit code is 1).
It never prints the token or other secrets.
For tests: GREGARIO_ROOT moves the root, GREGARIO_DOCTOR_PATH replaces the PATH,
GREGARIO_DOCTOR_OFFLINE=1 skips network calls, GREGARIO_NOW fixes the time (ISO format).
"""
import argparse
import datetime as dt
import fnmatch
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("GREGARIO_ROOT") or Path(__file__).resolve().parent.parent)
SYMBOLS = {"ok": "✔", "info": "i", "warn": "!", "fail": "✘"}
TOKEN_FORMAT = re.compile(r"^[0-9]+:[A-Za-z0-9_-]+$")
RISKY_MODES = {"bypassPermissions": "fail", "auto": "warn", "dontAsk": "warn", "acceptEdits": "warn"}


def now() -> dt.datetime:
    value = os.environ.get("GREGARIO_NOW")
    return dt.datetime.fromisoformat(value) if value else dt.datetime.now().replace(microsecond=0)


def setup_path() -> None:
    custom = os.environ.get("GREGARIO_DOCTOR_PATH")
    if custom:
        os.environ["PATH"] = custom
        return
    extra = [str(Path.home() / ".local" / "bin"), "/opt/homebrew/bin", "/usr/local/bin"]
    os.environ["PATH"] = ":".join(extra + [os.environ.get("PATH", "")])


def run(args, timeout=20):
    """Runs a command and returns (code, text). Never an exception."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return proc.returncode, (proc.stdout + proc.stderr)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def read_env(name: str):
    """Reads a variable from .env like the scripts do (the last one wins; tolerates spaces, BOM and quotes)."""
    path = ROOT / ".env"
    if not path.exists():
        return None
    value = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.lstrip("﻿").rstrip("\r")
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        if key.strip() != name:
            continue
        raw = raw.strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
            raw = raw[1:-1]
        value = raw
    return value


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, "missing"
    except ValueError as exc:
        return None, "invalid JSON (%s)" % exc


class Report:
    def __init__(self):
        self.sections = []

    def section(self, title: str) -> None:
        self.sections.append((title, []))

    def add(self, level: str, text: str, hint: str = "") -> None:
        self.sections[-1][1].append((level, text, hint))

    def counts(self) -> dict:
        totals = {"ok": 0, "info": 0, "warn": 0, "fail": 0}
        for _title, items in self.sections:
            for level, _text, _hint in items:
                totals[level] += 1
        return totals

    def render(self, quiet: bool) -> None:
        for title, items in self.sections:
            shown = [i for i in items if not quiet or i[0] in ("warn", "fail")]
            if not shown:
                continue
            print("\n== %s ==" % title)
            for level, text, hint in shown:
                print("%s %s" % (SYMBOLS[level], text))
                if hint and level in ("warn", "fail"):
                    print("    → %s" % hint)


def os_name() -> str:
    return {"Darwin": "macOS", "Linux": "Linux"}.get(platform.system(), platform.system())


def install_hint(package: str) -> str:
    if platform.system() == "Darwin":
        return "brew install %s" % package
    return "on Ubuntu: sudo apt-get install -y %s (bun: see deploy/oracle-guide.md)" % package


# ---------------------------------------------------------------- checks

def check_system(r: Report) -> None:
    r.section("System")
    system = platform.system()
    if system in ("Darwin", "Linux"):
        r.add("ok", "%s, %s" % (os_name(), platform.machine()))
    else:
        r.add("fail", "unsupported system: %s" % system, "Gregario works on macOS and Linux, not on Windows")
    if sys.version_info >= (3, 9):
        r.add("ok", "Python %d.%d.%d" % sys.version_info[:3])
    else:
        r.add("fail", "Python too old (%d.%d)" % sys.version_info[:2], "version 3.9 or later is needed")


def check_tools(r: Report) -> None:
    r.section("Programs")
    code, out = run(["node", "--version"]) if shutil.which("node") else (127, "")
    match = re.match(r"v(\d+)", out.strip())
    if code == 0 and match and int(match.group(1)) >= 20:
        r.add("ok", "Node.js %s" % out.strip())
    elif code == 0 and match:
        r.add("fail", "Node.js %s is too old" % out.strip(), "version 20 or later is needed (%s)" % install_hint("node"))
    else:
        r.add("fail", "Node.js not found", install_hint("node"))
    for name, package, why in (("bun", "bun", "needed by the Telegram plugin"), ("tmux", "tmux", "keeps the bot running in the background"),
                               ("curl", "curl", "sends the routines' messages"), ("perl", "perl", "time limits of routines"),
                               ("claude", "", "Claude Code: see the official documentation to install it")):
        if shutil.which(name):
            r.add("ok", "%s found" % name)
        else:
            r.add("fail", "%s not found (%s)" % (name, why), install_hint(package) if package else why)
    for name, package in (("git", "git"), ("gitleaks", "gitleaks")):
        if shutil.which(name):
            r.add("ok", "%s found" % name)
        else:
            r.add("warn", "%s not found (only needed to develop and publish)" % name, install_hint(package))


def folder_trusted(root: Path) -> bool:
    """True if Claude Code has stored that the owner accepted the trust prompt for this folder or for one of its parents
    (`projects.<path>.hasTrustDialogAccepted` in ~/.claude.json)."""
    try:
        data = json.loads((Path.home() / ".claude.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    projects = data.get("projects") if isinstance(data, dict) else None
    if not isinstance(projects, dict):
        return False
    for start in {root, root.resolve()}:
        for folder in (start, *start.parents):
            entry = projects.get(str(folder))
            if isinstance(entry, dict) and entry.get("hasTrustDialogAccepted"):
                return True
    return False


def check_claude(r: Report) -> None:
    r.section("Claude Code")
    if not shutil.which("claude"):
        r.add("fail", "claude not found: skipping the login checks")
        return
    code, out = run(["claude", "--version"])
    r.add("ok" if code == 0 else "warn", "version: %s" % (out.strip().splitlines()[0] if out.strip() else "not read"))
    code, out = run(["claude", "auth", "status", "--text"])
    if code != 0:
        r.add("fail", "you are not logged in", "open claude and run /login")
    else:
        r.add("ok", "login present")
        line = next((l for l in out.splitlines() if l.lower().startswith("sign-in ends")), "")
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", line)
        if dates:
            first = dt.date.fromisoformat(min(dates))
            last = dt.date.fromisoformat(max(dates))
            days = (first - now().date()).days
            window = "between %s and %s" % (first.isoformat(), last.isoformat()) if first != last else "on %s" % first.isoformat()
            hint = "log in again (open claude and run /login) before that date, otherwise the routines fail"
            if days <= 0:
                r.add("fail", "the login expires or has expired (%s)" % window, hint)
            elif days <= 7:
                r.add("warn", "the login expires %s (in about %d days)" % (window, days), hint)
            else:
                r.add("ok", "the login expires %s (in about %d days)" % (window, days))
    if folder_trusted(ROOT):
        r.add("ok", "this folder is trusted by Claude Code")
    else:
        r.add("warn", "this folder is not trusted by Claude Code yet",
              "run claude here once and accept the trust prompt: until then Claude Code ignores the project's browser tools (the browser subagent "
              "and the browser routines do not work)")
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
        if os.environ.get(var):
            r.add("warn", "%s is set in this shell" % var,
                  "the scripts discard it, but API keys are billed per use: remove it from your shell profile")


def check_env(r: Report, offline: bool) -> None:
    r.section(".env file and Telegram")
    path = ROOT / ".env"
    if not path.exists():
        r.add("fail", ".env not found", "copy .env.example to .env and enter the token (scripts/setup.sh does it for you)")
        return
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        r.add("warn", ".env is readable by other users of the computer (mode %o)" % mode, "run: chmod 600 .env")
    else:
        r.add("ok", ".env protected (mode 600)")
    tracked = ""
    if (ROOT / ".git").exists():
        _code, tracked = run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", ".env"])
    if tracked.strip() == ".env":
        r.add("fail", ".env is tracked by git: the token would end up on GitHub", "git rm --cached .env and change the token with @BotFather (/revoke)")
    token = read_env("TELEGRAM_BOT_TOKEN")
    if not token:
        r.add("fail", "TELEGRAM_BOT_TOKEN is empty or missing", "create the bot with @BotFather and write the token in .env")
    elif not TOKEN_FORMAT.match(token):
        r.add("fail", "the token does not have the right format (numbers:letters, no spaces)", "copy it again from @BotFather: scripts/check-telegram.sh explains what is wrong")
    else:
        r.add("ok", "token with the right format")
        if offline:
            r.add("info", "token check with Telegram skipped (offline mode)")
        else:
            try:
                with urllib.request.urlopen("https://api.telegram.org/bot%s/getMe" % token, timeout=10) as resp:
                    data = json.load(resp)
                if data.get("ok"):
                    r.add("ok", "Telegram accepts the token (bot @%s)" % data["result"]["username"])
                else:
                    r.add("fail", "Telegram does not accept the token", "check the token with @BotFather")
            except urllib.error.HTTPError as exc:
                r.add("fail", "Telegram rejects the token (error %d)" % exc.code, "copy it again from @BotFather or create a new one with /token")
            except Exception:
                r.add("warn", "cannot reach Telegram", "check the connection and run again")
    chat = read_env("TELEGRAM_CHAT_ID")
    if chat and not re.fullmatch(r"-?\d+", chat):
        r.add("fail", "TELEGRAM_CHAT_ID is not a number", "it is your numeric ID; if you do not know it leave the field empty: it is read from the allowlist")
    effort = read_env("GREGARIO_EFFORT")
    if effort and effort not in ("low", "medium", "high", "xhigh", "max"):
        r.add("fail", "invalid GREGARIO_EFFORT: %s" % effort, "allowed values: low, medium, high, xhigh, max")


def check_plugin_and_access(r: Report) -> None:
    r.section("Telegram plugin and access")
    if shutil.which("claude"):
        _code, out = run(["claude", "plugin", "list"])
        lines = out.splitlines()
        index = next((i for i, l in enumerate(lines) if "telegram@claude-plugins-official" in l), None)
        if index is None:
            r.add("fail", "the Telegram plugin is not installed", "claude plugin install telegram@claude-plugins-official --scope project")
        elif any("enabled" in l and "dis" not in l.lower() for l in lines[index:index + 6]):
            r.add("ok", "Telegram plugin installed and active")
        else:
            r.add("fail", "the Telegram plugin is installed but disabled", "claude plugin enable telegram@claude-plugins-official")
    access, error = load_json(ROOT / ".local" / "telegram" / "access.json")
    if access is None:
        r.add("warn", "allowlist not created yet (%s)" % error, "start scripts/bot.sh, write to the bot and do the pairing: /telegram:access pair <code>")
        return
    allowed = access.get("allowFrom", [])
    if not allowed:
        r.add("fail", "no user in the allowlist: the bot answers nobody", "write to the bot and run /telegram:access pair <code>")
    else:
        r.add("ok", "%d user in the allowlist" % len(allowed) if len(allowed) == 1 else "%d users in the allowlist" % len(allowed))
        if len(allowed) > 1:
            r.add("warn", "more than one user can command the bot", "for personal use leave only your account")
    if access.get("dmPolicy") == "allowlist":
        r.add("ok", "message policy: allowlist (strangers are ignored)")
    else:
        r.add("warn", "message policy: %s" % access.get("dmPolicy", "pairing"),
              "close the access: /telegram:access policy allowlist")
    if access.get("groups"):
        r.add("warn", "the bot is enabled in %d groups" % len(access["groups"]), "they are not needed for personal use: /telegram:access group rm <id>")


ALWAYS_ASK = ("Bash(scripts/gregario.sh browser-sites add *)", "Bash(scripts/gregario.sh browser-session login *)")
SENSITIVE_COMMANDS = ("scripts/gregario.sh browser-sites add example.org --chat", "scripts/gregario.sh browser-session login example.org")


def rule_covers(rule: str, command: str) -> bool:
    """Whether a pre-approval like Bash(scripts/gregario.sh *) would let this command run without asking."""
    if rule in ("Bash", "Bash(*)", "*"):
        return True
    if not (rule.startswith("Bash(") and rule.endswith(")")):
        return False
    return fnmatch.fnmatchcase(command, rule[5:-1].replace(":*", " *"))


def check_permissions(r: Report) -> None:
    r.section("Permissions and security")
    settings, error = load_json(ROOT / ".claude" / "settings.json")
    if settings is None:
        r.add("fail", ".claude/settings.json: %s" % error, "restore it from the repository (git checkout .claude/settings.json)")
        return
    perms = settings.get("permissions", {})
    deny, allow = perms.get("deny", []), perms.get("allow", [])
    needed = ("Read(./.env)", "mcp__playwright__browser_run_code_unsafe", "mcp__claude_ai_Gmail__*")
    missing = [n for n in needed if n not in deny]
    if missing:
        r.add("fail", "protections are missing in the project permissions: %s" % ", ".join(missing), "restore .claude/settings.json from the repository")
    else:
        r.add("ok", "basic protections present (.env, browser code execution, Gmail and Google connectors)")
    missing_ask = [n for n in ALWAYS_ASK if n not in perms.get("ask", [])]
    if missing_ask:
        r.add("fail", "the project no longer makes these commands always ask: %s" % ", ".join(missing_ask), "restore .claude/settings.json from the repository")
    if allow == ["mcp__plugin_telegram_telegram__reply"]:
        r.add("ok", "the repository pre-approves only the reply on Telegram")
    else:
        r.add("warn", "the repository pre-approves more than the reply on Telegram", "keep personal permissions in the local file .claude/settings.local.json")
    local, error = load_json(ROOT / ".claude" / "settings.local.json")
    if error and error != "missing":
        r.add("fail", ".claude/settings.local.json: %s" % error, "if it is broken Claude Code ignores it silently: fix it or recreate it from .claude/settings.fluid.example.json")
    if (local or {}).get("enabledMcpjsonServers"):
        r.add("warn", ".claude/settings.local.json has an enabledMcpjsonServers list: after it was left there the bot restarted without the Telegram plugin (deaf)",
              "remove the enabledMcpjsonServers line (the project has no .mcp.json any more), then restart: scripts/stop.sh && scripts/start.sh")
    for label, data in (("project", settings), ("local", local or {})):
        mode = (data.get("permissions", {}) or {}).get("defaultMode")
        if mode in RISKY_MODES:
            level = RISKY_MODES[mode]
            r.add(level, "%s permission mode: %s" % (label, mode), "put the manual mode back: permissions must not be skipped")
        for rule in (data.get("permissions", {}) or {}).get("allow", []):
            if rule in ("*", "Bash", "Bash(*)", "Edit", "Write"):
                r.add("fail", "permission too broad in the %s file: %s" % (label, rule), "pre-approve only precise, read-only commands")
            elif any(rule_covers(rule, command) for command in SENSITIVE_COMMANDS):
                r.add("fail", "the %s file pre-approves a command that must always ask (it adds a site to the robots.txt list or saves a login): %s" % (label, rule),
                      "remove that rule: the Allow button on Telegram is the confirmation")
    bot = ROOT / "scripts" / "bot.sh"
    lib = ROOT / "scripts" / "lib-env.sh"       # the flags of the bot are built here
    bot_text = bot.read_text(encoding="utf-8") if bot.exists() else ""
    lib_text = lib.read_text(encoding="utf-8") if lib.exists() else ""
    if "build_bot_flags" in bot_text and "--permission-mode manual" in lib_text and "bypassPermissions" not in bot_text + lib_text \
            and "--dangerously-skip-permissions" not in bot_text + lib_text:
        r.add("ok", "the bot starts in manual permission mode")
    else:
        r.add("fail", "scripts/bot.sh does not start the bot in manual mode", "restore scripts/bot.sh and scripts/lib-env.sh from the repository")
    local_dir = ROOT / ".local"
    if local_dir.exists() and (local_dir.stat().st_mode & 0o077):
        r.add("warn", "the .local folder (personal data) is readable by other users", "run: chmod 700 .local")


def check_browser(r: Report) -> None:
    r.section("Browser")
    if (ROOT / "node_modules" / "@playwright" / "mcp").exists():
        r.add("ok", "Playwright MCP installed")
    else:
        r.add("warn", "Playwright MCP not installed (the bot will not be able to open pages)", "scripts/install-browser.sh")
        return
    browsers = ROOT / ".local" / "browsers"
    if browsers.exists() and any(browsers.iterdir()):
        r.add("ok", "Chromium downloaded in .local/browsers")
    else:
        r.add("warn", "Chromium not downloaded", "scripts/install-browser.sh")
    if (ROOT / ".claude" / "agents" / "browser.md").exists():
        r.add("ok", "the browser subagent is installed (the browser is loaded only when it is used)")
    else:
        r.add("warn", "the browser subagent .claude/agents/browser.md is missing: the bot cannot open pages", "restore it from the repository")


AGENT_TOOLS_ALLOWED = {"WebSearch", "WebFetch", "Read", "Grep", "Glob"}
BROWSER_TOOLS = {"mcp__playwright__browser_navigate", "mcp__playwright__browser_snapshot",
                 "mcp__playwright__browser_wait_for", "mcp__playwright__browser_close"}
AGENT_FORBIDDEN_KEYS = ("mcpServers", "hooks", "permissionMode", "isolation", "omitClaudeMd")


def check_agents(r: Report) -> None:
    """Subagent files can be edited by hand: they must still only read and search (the built-in browser has its own list)."""
    agents = sorted((ROOT / ".claude" / "agents").glob("*.md")) if (ROOT / ".claude" / "agents").exists() else []
    if not agents:
        return
    r.section("Subagents")
    problems = 0
    for path in agents:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        header = text.split("\n---\n", 1)[0] if text.startswith("---\n") else ""
        keys = {line.split(":", 1)[0].strip(): line.split(":", 1)[1].strip() for line in header.splitlines()[1:]
                if ":" in line and not line[0].isspace() and not line.startswith("-")}
        tools = {x.strip() for x in keys.get("tools", "").split(",") if x.strip()}
        browser_like = path.stem in ("browser", "browser-session")          # the second one is written by the program, from validated sites
        allowed = BROWSER_TOOLS if browser_like else AGENT_TOOLS_ALLOWED
        bad_tools = sorted(tools - allowed) if tools else ["(no tools line: it would inherit every tool)"]
        extra = [k for k in AGENT_FORBIDDEN_KEYS if k in keys and not (browser_like and k == "mcpServers")]
        if keys.get("background", "false") != "false":              # the program writes "background: false": subagents run in the foreground
            extra.append("background")
        if bad_tools or extra:
            problems += 1
            r.add("fail", "subagent %s: tools or settings that are not allowed (%s)" % (path.stem, ", ".join(bad_tools + extra)),
                  "a subagent can only search and read: fix the file or remove it with scripts/gregario.sh agent remove")
    if not problems:
        r.add("ok", "%d subagent file(s), all read-only" % len(agents))


def check_sessions(r: Report) -> None:
    """Logins the owner saved by hand: private files, and the subagent that uses them must be exactly the generated one."""
    if not (ROOT / ".local" / "browser-sessions").exists() and not (ROOT / ".claude" / "agents" / "browser-session.md").exists():
        return
    r.section("Saved logins")
    code, out = run([sys.executable, str(Path(__file__).resolve().parent / "gregario.py"), "browser-session", "verify"])
    problems = [line[len("problem: "):] for line in out.splitlines() if line.startswith("problem: ")]
    if code == 127:
        r.add("warn", "could not check the saved logins", "scripts/gregario.sh browser-session verify")
    for problem in problems:
        r.add("fail", "saved logins: " + problem, "scripts/gregario.sh browser-session refresh (or remove the login and make it again)")
    if not problems and code != 127:
        r.add("ok", "saved logins: private files, and the subagent is the generated one (%s)" % (out.strip().splitlines() or ["ok"])[-1].replace("ok: ", ""))


def check_running(r: Report) -> None:
    r.section("Bot, routines and voice messages")
    if shutil.which("tmux"):
        code, _ = run(["tmux", "has-session", "-t", "gregario"])
        if code == 0:
            r.add("ok", "the bot is running (tmux session 'gregario')")
            _c, procs = run(["ps", "-axo", "command"])
            if shutil.which("caffeinate"):
                if re.search(r"caffeinate -i (-w \d+|claude )", procs):
                    r.add("ok", "the Mac is kept awake while the bot runs (caffeinate)")
                else:
                    r.add("warn", "the bot is running without caffeinate: an idle Mac goes to sleep and the bot and the routines stop",
                          "restart the bot (send /new, or scripts/stop.sh && scripts/start.sh): it starts under caffeinate by itself")
            if "claude-plugins-official/telegram" in procs and "bun" in procs:
                r.add("ok", "the Telegram plugin is running: the bot can hear you")
            else:
                r.add("warn", "the bot is running but the Telegram plugin is not: it cannot hear you (messages wait on Telegram)",
                      "restart it: scripts/stop.sh && scripts/start.sh")
        else:
            r.add("warn", "the bot is not running", "scripts/start.sh")
    tick, error = load_json(ROOT / ".local" / "state" / "tick.json")
    hint = ("scripts/install-launchd.sh install tick" if platform.system() == "Darwin" else "deploy/install-cron.sh")
    if tick is None:
        r.add("warn", "the periodic routine check is not active", hint)
    else:
        age = (now() - dt.datetime.fromisoformat(tick["last_tick"])).total_seconds() / 60
        if age <= 15:
            r.add("ok", "periodic check active (last one %d min ago)" % age)
        else:
            r.add("warn", "the periodic check seems stopped (last one %d min ago)" % age, hint)
    routines = list((ROOT / ".local" / "routines").glob("*.json")) if (ROOT / ".local" / "routines").exists() else []
    paused = (ROOT / ".local" / "state" / "paused").exists()
    r.add("info", "routines created from Telegram: %d%s" % (len(routines), " (PAUSED: /resume)" if paused else ""))
    mlx = shutil.which("mlx_whisper") and platform.system() == "Darwin" and platform.machine() == "arm64" and shutil.which("ffmpeg")
    faster = (ROOT / ".local" / "venv-whisper" / "bin" / "python").exists()
    if mlx or faster:
        r.add("ok", "voice transcription available (%s)" % ("mlx_whisper" if mlx else "faster-whisper"))
    else:
        r.add("info", "voice transcription not installed: the bot will ask to write as text", "scripts/install-whisper.sh (optional)")


def check_dev(r: Report) -> None:
    if not (ROOT / ".git").exists():
        return
    r.section("Development")
    _code, hooks = run(["git", "-C", str(ROOT), "config", "core.hooksPath"])
    if hooks.strip() == ".githooks":
        r.add("ok", "secret scan active on every commit")
    else:
        r.add("warn", "the secret scan on every commit is not active", "scripts/install-hooks.sh")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Checks Gregario's installation")
    parser.add_argument("--offline", action="store_true", help="do not call Telegram")
    parser.add_argument("--quiet", action="store_true", help="show only warnings and problems")
    args = parser.parse_args(argv)
    setup_path()
    offline = args.offline or bool(os.environ.get("GREGARIO_DOCTOR_OFFLINE"))
    report = Report()
    for check in (check_system, check_tools, check_claude):
        check(report)
    check_env(report, offline)
    for check in (check_plugin_and_access, check_permissions, check_browser, check_agents, check_sessions, check_running, check_dev):
        check(report)
    print("Gregario doctor")
    report.render(args.quiet)
    totals = report.counts()
    print("\nSummary: %d ok, %d warnings, %d problems." % (totals["ok"], totals["warn"], totals["fail"]))
    if totals["fail"]:
        print("Fix the problems (✘) and run scripts/doctor.sh again.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
