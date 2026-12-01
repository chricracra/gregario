#!/usr/bin/env python3
"""Gregario doctor: controlla l'installazione e dice cosa sistemare. Solo libreria standard (Python 3.9+).

Livelli: ✔ ok, i informazione, ! avviso (da guardare), ✘ problema (da sistemare: l'uscita del programma è 1).
Non stampa mai il token né altri segreti.
Per i test: GREGARIO_ROOT sposta la radice, GREGARIO_DOCTOR_PATH sostituisce il PATH,
GREGARIO_DOCTOR_OFFLINE=1 salta le chiamate di rete, GREGARIO_NOW fissa l'ora (formato ISO).
"""
import argparse
import datetime as dt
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
    """Esegue un comando e ritorna (codice, testo). Mai un'eccezione."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return proc.returncode, (proc.stdout + proc.stderr)
    except (OSError, subprocess.TimeoutExpired):
        return 127, ""


def read_env(name: str):
    """Legge una variabile da .env come gli script (l'ultima vince; tollera spazi, BOM e virgolette)."""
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
        return None, "manca"
    except ValueError as exc:
        return None, "JSON non valido (%s)" % exc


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
    return "su Ubuntu: sudo apt-get install -y %s (bun: vedi deploy/oracle-guide.md)" % package


# ---------------------------------------------------------------- controlli

def check_system(r: Report) -> None:
    r.section("Sistema")
    system = platform.system()
    if system in ("Darwin", "Linux"):
        r.add("ok", "%s, %s" % (os_name(), platform.machine()))
    else:
        r.add("fail", "sistema non supportato: %s" % system, "Gregario funziona su macOS e Linux, non su Windows")
    if sys.version_info >= (3, 9):
        r.add("ok", "Python %d.%d.%d" % sys.version_info[:3])
    else:
        r.add("fail", "Python troppo vecchio (%d.%d)" % sys.version_info[:2], "serve la versione 3.9 o superiore")


def check_tools(r: Report) -> None:
    r.section("Programmi")
    code, out = run(["node", "--version"]) if shutil.which("node") else (127, "")
    match = re.match(r"v(\d+)", out.strip())
    if code == 0 and match and int(match.group(1)) >= 20:
        r.add("ok", "Node.js %s" % out.strip())
    elif code == 0 and match:
        r.add("fail", "Node.js %s è troppo vecchio" % out.strip(), "serve la versione 20 o superiore (%s)" % install_hint("node"))
    else:
        r.add("fail", "Node.js non trovato", install_hint("node"))
    for name, package, why in (("bun", "bun", "serve al plugin Telegram"), ("tmux", "tmux", "tiene il bot acceso in background"),
                               ("curl", "curl", "invia i messaggi delle routine"), ("perl", "perl", "limiti di tempo delle routine"),
                               ("claude", "", "Claude Code: vedi la documentazione ufficiale per installarlo")):
        if shutil.which(name):
            r.add("ok", "%s trovato" % name)
        else:
            r.add("fail", "%s non trovato (%s)" % (name, why), install_hint(package) if package else why)
    for name, package in (("git", "git"), ("gitleaks", "gitleaks")):
        if shutil.which(name):
            r.add("ok", "%s trovato" % name)
        else:
            r.add("warn", "%s non trovato (serve solo per sviluppare e pubblicare)" % name, install_hint(package))


def check_claude(r: Report) -> None:
    r.section("Claude Code")
    if not shutil.which("claude"):
        r.add("fail", "claude non trovato: salto i controlli sul login")
        return
    code, out = run(["claude", "--version"])
    r.add("ok" if code == 0 else "warn", "versione: %s" % (out.strip().splitlines()[0] if out.strip() else "non letta"))
    code, out = run(["claude", "auth", "status", "--text"])
    if code != 0:
        r.add("fail", "non risulti loggato", "apri claude e fai /login")
    else:
        r.add("ok", "login presente")
        line = next((l for l in out.splitlines() if l.lower().startswith("sign-in ends")), "")
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", line)
        if dates:
            first = dt.date.fromisoformat(min(dates))
            last = dt.date.fromisoformat(max(dates))
            days = (first - now().date()).days
            window = "tra il %s e il %s" % (first.strftime("%d/%m"), last.strftime("%d/%m")) if first != last else "il %s" % first.strftime("%d/%m")
            hint = "rifai il login (apri claude e fai /login) prima di quella data, altrimenti le routine falliscono"
            if days <= 0:
                r.add("fail", "il login scade o è scaduto (%s)" % window, hint)
            elif days <= 7:
                r.add("warn", "il login scade %s (tra circa %d giorni)" % (window, days), hint)
            else:
                r.add("ok", "il login scade %s (tra circa %d giorni)" % (window, days))
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"):
        if os.environ.get(var):
            r.add("warn", "%s è impostata in questa shell" % var,
                  "gli script la scartano, ma con chiavi API si paga a consumo: toglila dal tuo profilo della shell")


def check_env(r: Report, offline: bool) -> None:
    r.section("File .env e Telegram")
    path = ROOT / ".env"
    if not path.exists():
        r.add("fail", ".env non trovato", "copia .env.example in .env e inserisci il token (scripts/setup.sh lo fa per te)")
        return
    mode = path.stat().st_mode & 0o777
    if mode & 0o077:
        r.add("warn", ".env è leggibile da altri utenti del computer (permessi %o)" % mode, "lancia: chmod 600 .env")
    else:
        r.add("ok", ".env protetto (permessi 600)")
    tracked = ""
    if (ROOT / ".git").exists():
        _code, tracked = run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", ".env"])
    if tracked.strip() == ".env":
        r.add("fail", ".env è tracciato da git: il token finirebbe su GitHub", "git rm --cached .env e cambia il token con @BotFather (/revoke)")
    token = read_env("TELEGRAM_BOT_TOKEN")
    if not token:
        r.add("fail", "TELEGRAM_BOT_TOKEN è vuoto o manca", "crea il bot con @BotFather e scrivi il token nel .env")
    elif not TOKEN_FORMAT.match(token):
        r.add("fail", "il token non ha il formato giusto (numeri:lettere, senza spazi)", "ricopialo da @BotFather: scripts/check-telegram.sh spiega cosa non va")
    else:
        r.add("ok", "token con il formato giusto")
        if offline:
            r.add("info", "controllo del token con Telegram saltato (modalità offline)")
        else:
            try:
                with urllib.request.urlopen("https://api.telegram.org/bot%s/getMe" % token, timeout=10) as resp:
                    data = json.load(resp)
                if data.get("ok"):
                    r.add("ok", "Telegram accetta il token (bot @%s)" % data["result"]["username"])
                else:
                    r.add("fail", "Telegram non accetta il token", "controlla il token con @BotFather")
            except urllib.error.HTTPError as exc:
                r.add("fail", "Telegram rifiuta il token (errore %d)" % exc.code, "ricopialo da @BotFather o creane uno nuovo con /token")
            except Exception:
                r.add("warn", "non riesco a raggiungere Telegram", "controlla la connessione e rilancia")
    chat = read_env("TELEGRAM_CHAT_ID")
    if chat and not re.fullmatch(r"-?\d+", chat):
        r.add("fail", "TELEGRAM_CHAT_ID non è un numero", "è il tuo ID numerico; se non lo sai lascia il campo vuoto: viene letto dall'allowlist")
    effort = read_env("GREGARIO_EFFORT")
    if effort and effort not in ("low", "medium", "high", "xhigh", "max"):
        r.add("fail", "GREGARIO_EFFORT non valido: %s" % effort, "valori ammessi: low, medium, high, xhigh, max")


def check_plugin_and_access(r: Report) -> None:
    r.section("Plugin Telegram e accesso")
    if shutil.which("claude"):
        _code, out = run(["claude", "plugin", "list"])
        lines = out.splitlines()
        index = next((i for i, l in enumerate(lines) if "telegram@claude-plugins-official" in l), None)
        if index is None:
            r.add("fail", "il plugin Telegram non è installato", "claude plugin install telegram@claude-plugins-official --scope project")
        elif any("enabled" in l and "dis" not in l.lower() for l in lines[index:index + 6]):
            r.add("ok", "plugin Telegram installato e attivo")
        else:
            r.add("fail", "il plugin Telegram è installato ma disattivato", "claude plugin enable telegram@claude-plugins-official")
    access, error = load_json(ROOT / ".local" / "telegram" / "access.json")
    if access is None:
        r.add("warn", "allowlist non ancora creata (%s)" % error, "avvia scripts/bot.sh, scrivi al bot e fai il pairing: /telegram:access pair <codice>")
        return
    allowed = access.get("allowFrom", [])
    if not allowed:
        r.add("fail", "nessun utente nell'allowlist: il bot non risponde a nessuno", "scrivi al bot e fai /telegram:access pair <codice>")
    else:
        r.add("ok", "%d utente nell'allowlist" % len(allowed) if len(allowed) == 1 else "%d utenti nell'allowlist" % len(allowed))
        if len(allowed) > 1:
            r.add("warn", "più di un utente può comandare il bot", "se è un uso personale lascia solo il tuo account")
    if access.get("dmPolicy") == "allowlist":
        r.add("ok", "policy dei messaggi: allowlist (gli sconosciuti sono ignorati)")
    else:
        r.add("warn", "policy dei messaggi: %s" % access.get("dmPolicy", "pairing"),
              "chiudi gli accessi: /telegram:access policy allowlist")
    if access.get("groups"):
        r.add("warn", "il bot è abilitato in %d gruppi" % len(access["groups"]), "per un uso personale non servono: /telegram:access group rm <id>")


def check_permissions(r: Report) -> None:
    r.section("Permessi e sicurezza")
    settings, error = load_json(ROOT / ".claude" / "settings.json")
    if settings is None:
        r.add("fail", ".claude/settings.json: %s" % error, "ripristinalo dal repository (git checkout .claude/settings.json)")
        return
    perms = settings.get("permissions", {})
    deny, allow = perms.get("deny", []), perms.get("allow", [])
    needed = ("Read(./.env)", "mcp__playwright__browser_run_code_unsafe", "mcp__claude_ai_Gmail__*")
    missing = [n for n in needed if n not in deny]
    if missing:
        r.add("fail", "mancano protezioni nei permessi del progetto: %s" % ", ".join(missing), "ripristina .claude/settings.json dal repository")
    else:
        r.add("ok", "protezioni di base presenti (.env, esecuzione di codice del browser, connettori Gmail e Google)")
    if allow == ["mcp__plugin_telegram_telegram__reply"]:
        r.add("ok", "nel repository si pre-approva solo la risposta su Telegram")
    else:
        r.add("warn", "il repository pre-approva altro oltre alla risposta su Telegram", "tieni i permessi personali nel file locale .claude/settings.local.json")
    local, error = load_json(ROOT / ".claude" / "settings.local.json")
    if error and error != "manca":
        r.add("fail", ".claude/settings.local.json: %s" % error, "se è rotto Claude Code lo ignora in silenzio: correggilo o ricrealo da .claude/settings.fluid.example.json")
    for label, data in (("progetto", settings), ("locale", local or {})):
        mode = (data.get("permissions", {}) or {}).get("defaultMode")
        if mode in RISKY_MODES:
            level = RISKY_MODES[mode]
            r.add(level, "modalità permessi %s: %s" % (label, mode), "rimetti la modalità manuale: i permessi non vanno saltati")
        for rule in (data.get("permissions", {}) or {}).get("allow", []):
            if rule in ("*", "Bash", "Bash(*)", "Edit", "Write"):
                r.add("fail", "permesso troppo largo nel file %s: %s" % (label, rule), "pre-approva solo comandi precisi e di sola lettura")
    bot = (ROOT / "scripts" / "bot.sh")
    if bot.exists() and "--permission-mode manual" in bot.read_text(encoding="utf-8"):
        r.add("ok", "il bot parte in modalità permessi manuale")
    else:
        r.add("fail", "scripts/bot.sh non avvia il bot in modalità manuale", "ripristina scripts/bot.sh dal repository")
    local_dir = ROOT / ".local"
    if local_dir.exists() and (local_dir.stat().st_mode & 0o077):
        r.add("warn", "la cartella .local (dati personali) è leggibile da altri utenti", "lancia: chmod 700 .local")


def check_browser(r: Report) -> None:
    r.section("Browser")
    if (ROOT / "node_modules" / "@playwright" / "mcp").exists():
        r.add("ok", "Playwright MCP installato")
    else:
        r.add("warn", "Playwright MCP non installato (il bot non potrà aprire pagine)", "scripts/install-browser.sh")
        return
    browsers = ROOT / ".local" / "browsers"
    if browsers.exists() and any(browsers.iterdir()):
        r.add("ok", "Chromium scaricato in .local/browsers")
    else:
        r.add("warn", "Chromium non scaricato", "scripts/install-browser.sh")
    local, _ = load_json(ROOT / ".claude" / "settings.local.json")
    if "playwright" in (local or {}).get("enabledMcpjsonServers", []):
        r.add("ok", "consenso al server MCP playwright già dato")
    else:
        r.add("info", "al primo avvio il bot chiede il consenso al server MCP playwright: va approvato nel terminale (non da Telegram)")


def check_running(r: Report) -> None:
    r.section("Bot, routine e vocali")
    if shutil.which("tmux"):
        code, _ = run(["tmux", "has-session", "-t", "gregario"])
        if code == 0:
            r.add("ok", "il bot è acceso (sessione tmux 'gregario')")
        else:
            r.add("warn", "il bot non è acceso", "scripts/start.sh")
    tick, error = load_json(ROOT / ".local" / "state" / "tick.json")
    hint = ("scripts/install-launchd.sh install tick" if platform.system() == "Darwin" else "deploy/install-cron.sh")
    if tick is None:
        r.add("warn", "il controllo periodico delle routine non è attivo", hint)
    else:
        age = (now() - dt.datetime.fromisoformat(tick["last_tick"])).total_seconds() / 60
        if age <= 15:
            r.add("ok", "controllo periodico attivo (ultimo %d min fa)" % age)
        else:
            r.add("warn", "il controllo periodico sembra fermo (ultimo %d min fa)" % age, hint)
    routines = list((ROOT / ".local" / "routines").glob("*.json")) if (ROOT / ".local" / "routines").exists() else []
    paused = (ROOT / ".local" / "state" / "paused").exists()
    r.add("info", "routine create da Telegram: %d%s" % (len(routines), " (IN PAUSA: /riprendi)" if paused else ""))
    mlx = shutil.which("mlx_whisper") and platform.system() == "Darwin" and platform.machine() == "arm64" and shutil.which("ffmpeg")
    faster = (ROOT / ".local" / "venv-whisper" / "bin" / "python").exists()
    if mlx or faster:
        r.add("ok", "trascrizione dei vocali disponibile (%s)" % ("mlx_whisper" if mlx else "faster-whisper"))
    else:
        r.add("info", "trascrizione dei vocali non installata: il bot chiederà di scrivere a testo", "scripts/install-whisper.sh (facoltativo)")


def check_dev(r: Report) -> None:
    if not (ROOT / ".git").exists():
        return
    r.section("Sviluppo")
    _code, hooks = run(["git", "-C", str(ROOT), "config", "core.hooksPath"])
    if hooks.strip() == ".githooks":
        r.add("ok", "scansione dei segreti attiva a ogni commit")
    else:
        r.add("warn", "la scansione dei segreti a ogni commit non è attiva", "scripts/install-hooks.sh")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Controlla l'installazione di Gregario")
    parser.add_argument("--offline", action="store_true", help="non chiamare Telegram")
    parser.add_argument("--quiet", action="store_true", help="mostra solo avvisi e problemi")
    args = parser.parse_args(argv)
    setup_path()
    offline = args.offline or bool(os.environ.get("GREGARIO_DOCTOR_OFFLINE"))
    report = Report()
    for check in (check_system, check_tools, check_claude):
        check(report)
    check_env(report, offline)
    for check in (check_plugin_and_access, check_permissions, check_browser, check_running, check_dev):
        check(report)
    print("Gregario doctor")
    report.render(args.quiet)
    totals = report.counts()
    print("\nRiepilogo: %d ok, %d avvisi, %d problemi." % (totals["ok"], totals["warn"], totals["fail"]))
    if totals["fail"]:
        print("Sistema i problemi (✘) e rilancia scripts/doctor.sh.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
