"""Test di scripts/doctor.py con programmi finti (node, bun, tmux, claude...): nessuna rete, nessun segreto vero.
Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "123456789:" + "Ab3_" * 8 + "xyz"           # finto, con il formato giusto
NOW = "2026-12-01T10:00:00"

CLAUDE_STUB = """#!/usr/bin/env bash
case "$1" in
  --version) echo "2.1.333 (Claude Code)";;
  auth) [ "${STUB_AUTH_RC:-0}" -eq 0 ] || exit 1
        echo "Login method: Claude Pro account"
        echo "Sign-in ends: ${STUB_SIGNIN:-between 2026-12-20 and 2026-12-23 (2026-12-23T10:00:00Z)}";;
  plugin) [ -n "${STUB_NO_PLUGIN:-}" ] && { echo "Installed plugins:"; exit 0; }
          printf 'Installed plugins:\\n\\n  ❯ telegram@claude-plugins-official\\n    Version: 0.0.7\\n    Scope: project\\n    Status: %s\\n' "${STUB_PLUGIN_STATUS:-✔ enabled}";;
esac
"""


class DoctorBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "progetto"
        self.bin = Path(self.tmp.name) / "bin"
        self.bin.mkdir()
        for name, body in {"node": 'echo "v22.1.0"', "bun": "echo 1.4.5", "curl": "exit 0", "perl": "exit 0",
                           "tmux": 'exit "${STUB_TMUX_RC:-0}"', "claude": None}.items():
            script = self.bin / name
            script.write_text(CLAUDE_STUB if name == "claude" else "#!/usr/bin/env bash\n%s\n" % body, encoding="utf-8")
            script.chmod(0o755)
        self.build_good_install()

    def tearDown(self):
        self.tmp.cleanup()

    def build_good_install(self):
        r = self.root
        for sub in (".claude", "scripts", ".local/telegram", ".local/state", ".local/browsers/chromium-1",
                    "node_modules/@playwright/mcp"):
            (r / sub).mkdir(parents=True)
        shutil.copy(ROOT / ".claude" / "settings.json", r / ".claude" / "settings.json")
        shutil.copy(ROOT / "scripts" / "bot.sh", r / "scripts" / "bot.sh")
        (r / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\n" % TOKEN, encoding="utf-8")
        (r / ".env").chmod(0o600)
        os.chmod(r / ".local", 0o700)
        self.write_json(r / ".local/telegram/access.json", {"dmPolicy": "allowlist", "allowFrom": ["42"], "groups": {}, "pending": {}})
        self.write_json(r / ".local/state/tick.json", {"last_tick": "2026-12-01T09:58:00"})
        self.write_json(r / ".claude/settings.local.json", {"enabledMcpjsonServers": ["playwright"], "permissions": {"allow": ["Bash(date)"]}})

    @staticmethod
    def write_json(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def doctor(self, *flags, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")}
        env.update(GREGARIO_ROOT=str(self.root), GREGARIO_DOCTOR_PATH="%s:/usr/bin:/bin" % self.bin,
                   GREGARIO_NOW=NOW, GREGARIO_DOCTOR_OFFLINE="1")
        env.update(extra)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "doctor.py"), *flags], env=env,
                              capture_output=True, text=True, timeout=60)


class TestDoctor(DoctorBase):
    def assertProblem(self, result, text):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("✘", result.stdout)
        self.assertIn(text, result.stdout)

    def assertWarning(self, result, text):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("! " + text, result.stdout)

    def test_installazione_a_posto(self):
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 problemi", result.stdout)
        self.assertNotIn("✘", result.stdout)
        self.assertIn("il bot è acceso", result.stdout)

    def test_il_token_non_compare_mai(self):
        out = self.doctor().stdout + self.doctor("--quiet").stdout
        self.assertNotIn(TOKEN, out)
        self.assertNotIn("Ab3_Ab3_", out)

    def test_senza_env(self):
        (self.root / ".env").unlink()
        self.assertProblem(self.doctor(), ".env non trovato")

    def test_env_leggibile_da_altri(self):
        (self.root / ".env").chmod(0o644)
        result = self.doctor()
        self.assertWarning(result, ".env è leggibile da altri utenti")
        self.assertIn("chmod 600 .env", result.stdout)

    def test_token_formato_errato_o_mancante(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=abc def\n", encoding="utf-8")
        self.assertProblem(self.doctor(), "non ha il formato giusto")
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=\n", encoding="utf-8")
        self.assertProblem(self.doctor(), "TELEGRAM_BOT_TOKEN è vuoto")

    def test_token_con_virgolette_e_spazi_va_bene(self):
        (self.root / ".env").write_text('TELEGRAM_BOT_TOKEN = "%s"\r\n' % TOKEN, encoding="utf-8")
        (self.root / ".env").chmod(0o600)
        self.assertIn("token con il formato giusto", self.doctor().stdout)

    def test_valori_non_validi_nel_env(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=abc\nGREGARIO_EFFORT=enorme\n" % TOKEN, encoding="utf-8")
        out = self.doctor().stdout
        self.assertIn("TELEGRAM_CHAT_ID non è un numero", out)
        self.assertIn("GREGARIO_EFFORT non valido", out)

    def test_manca_un_programma(self):
        (self.bin / "bun").unlink()
        result = self.doctor()
        self.assertProblem(result, "bun non trovato")

    def test_node_troppo_vecchio(self):
        (self.bin / "node").write_text('#!/usr/bin/env bash\necho "v18.19.0"\n', encoding="utf-8")
        self.assertProblem(self.doctor(), "troppo vecchio")

    def test_login(self):
        self.assertWarning(self.doctor(STUB_SIGNIN="between 2026-12-03 and 2026-12-05 (x)"), "il login scade tra il 03/12 e il 05/12")
        self.assertProblem(self.doctor(STUB_SIGNIN="2026-11-30 (x)"), "il login scade o è scaduto")
        self.assertProblem(self.doctor(STUB_AUTH_RC="1"), "non risulti loggato")
        self.assertIn("✔ il login scade tra il 20/12 e il 23/12", self.doctor().stdout)

    def test_chiave_api_nell_ambiente(self):
        result = self.doctor(ANTHROPIC_API_KEY="sk-finta")
        self.assertWarning(result, "ANTHROPIC_API_KEY è impostata in questa shell")
        self.assertNotIn("sk-finta", result.stdout)

    def test_plugin(self):
        self.assertProblem(self.doctor(STUB_NO_PLUGIN="1"), "il plugin Telegram non è installato")
        self.assertProblem(self.doctor(STUB_PLUGIN_STATUS="✘ disabled"), "disattivato")

    def test_allowlist(self):
        access = self.root / ".local/telegram/access.json"
        self.write_json(access, {"dmPolicy": "pairing", "allowFrom": ["42"], "groups": {}})
        self.assertWarning(self.doctor(), "policy dei messaggi: pairing")
        self.write_json(access, {"dmPolicy": "allowlist", "allowFrom": [], "groups": {}})
        self.assertProblem(self.doctor(), "nessun utente nell'allowlist")
        self.write_json(access, {"dmPolicy": "allowlist", "allowFrom": ["42"], "groups": {"-100": {}}})
        self.assertWarning(self.doctor(), "il bot è abilitato in 1 gruppi")
        access.unlink()
        self.assertWarning(self.doctor(), "allowlist non ancora creata")

    def test_modalita_permessi_saltati(self):
        local = self.root / ".claude/settings.local.json"
        self.write_json(local, {"permissions": {"defaultMode": "bypassPermissions"}})
        self.assertProblem(self.doctor(), "modalità permessi locale: bypassPermissions")
        self.write_json(local, {"permissions": {"defaultMode": "auto"}})
        self.assertWarning(self.doctor(), "modalità permessi locale: auto")

    def test_permessi_troppo_larghi(self):
        self.write_json(self.root / ".claude/settings.local.json", {"permissions": {"allow": ["Bash"]}})
        self.assertProblem(self.doctor(), "permesso troppo largo nel file locale: Bash")

    def test_file_locale_dei_permessi_rotto(self):
        (self.root / ".claude/settings.local.json").write_text('{"permissions": {}}\\n', encoding="utf-8")
        self.assertProblem(self.doctor(), "JSON non valido")

    def test_protezioni_tolte_dal_repo(self):
        path = self.root / ".claude/settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["permissions"]["deny"] = [r for r in data["permissions"]["deny"] if "run_code_unsafe" not in r]
        self.write_json(path, data)
        self.assertProblem(self.doctor(), "mancano protezioni nei permessi del progetto")

    def test_bot_non_in_modalita_manuale(self):
        path = self.root / "scripts/bot.sh"
        path.write_text(path.read_text(encoding="utf-8").replace("--permission-mode manual", "--permission-mode auto"), encoding="utf-8")
        self.assertProblem(self.doctor(), "non avvia il bot in modalità manuale")

    def test_controllo_periodico(self):
        self.write_json(self.root / ".local/state/tick.json", {"last_tick": "2026-12-01T08:00:00"})
        self.assertWarning(self.doctor(), "il controllo periodico sembra fermo")
        (self.root / ".local/state/tick.json").unlink()
        self.assertWarning(self.doctor(), "il controllo periodico delle routine non è attivo")

    def test_bot_spento(self):
        self.assertWarning(self.doctor(STUB_TMUX_RC="1"), "il bot non è acceso")

    def test_env_tracciato_da_git(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-f", ".env"], cwd=self.root, check=True)
        self.assertProblem(self.doctor(), ".env è tracciato da git")

    def test_quiet_mostra_solo_avvisi_e_problemi(self):
        (self.root / ".env").chmod(0o644)
        out = self.doctor("--quiet").stdout
        self.assertIn("chmod 600 .env", out)
        self.assertNotIn("✔", out)
        self.assertIn("Riepilogo:", out)

    def test_cartella_dati_aperta(self):
        os.chmod(self.root / ".local", 0o755)
        self.assertWarning(self.doctor(), "la cartella .local (dati personali) è leggibile da altri utenti")


if __name__ == "__main__":
    unittest.main()
