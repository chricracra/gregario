"""Test di scripts/run-routine.sh con un finto "claude": nessuna rete, nessun messaggio vero su Telegram.
Lo script gira in una copia temporanea del progetto. Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$ARGS_FILE"
[ -n "${STUB_ERR:-}" ] && printf '%s\\n' "$STUB_ERR" >&2
[ -n "${STUB_OUT:-}" ] && printf '%s\\n' "$STUB_OUT"
exit "${STUB_EXIT:-0}"
"""


class RunRoutineBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for name in ("scripts", "config"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "routines").mkdir()
        shutil.copy(ROOT / "routines" / "morning.prompt.md", self.root / "routines")
        self.args_file = self.root / "argomenti-claude.txt"
        self.stub = self.root / "claude-finto.sh"
        self.stub.write_text(STUB, encoding="utf-8")
        self.stub.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, **extra):
        env = dict(os.environ)
        for var in ("GREGARIO_ROOT", "GREGARIO_NOW", "GREGARIO_RUN_CMD", "STUB_OUT", "STUB_ERR", "STUB_EXIT"):
            env.pop(var, None)
        env.update(CLAUDE_BIN=str(self.stub), GREGARIO_SEND_STDOUT="1", ARGS_FILE=str(self.args_file))
        env.update(extra)
        return env

    def run_routine(self, name="morning", *flags, **extra):
        return subprocess.run([str(self.root / "scripts" / "run-routine.sh"), name, *flags], cwd=self.root,
                              env=self.env(**extra), capture_output=True, text=True, timeout=120)

    def gregario(self, *args, stdin=None):
        return subprocess.run([str(self.root / "scripts" / "gregario.sh"), *args], cwd=self.root, env=self.env(),
                              input=stdin, capture_output=True, text=True, timeout=60)

    def runs(self):
        path = self.root / ".local" / "state" / "runs.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def claude_args(self):
        return self.args_file.read_text(encoding="utf-8").splitlines() if self.args_file.exists() else None

    def add_routine(self, tools="WebSearch"):
        extra = ["--tools", tools] if tools else []
        result = self.gregario("routines", "add", "ricerca-prova", "--schedule", "daily 08:30",
                               "--description", "routine di prova", *extra, stdin="Cerca sul web una curiosità e riassumila.")
        self.assertEqual(result.returncode, 0, result.stderr)


class TestEsito(RunRoutineBase):
    def test_successo_invia_e_registra(self):
        result = self.run_routine(STUB_OUT="Buongiorno! Oggi è una bella giornata.")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[TELEGRAM] Buongiorno!", result.stdout)
        self.assertEqual([r["status"] for r in self.runs()], ["ok"])

    def test_dry_run_non_invia_e_non_registra(self):
        result = self.run_routine("morning", "--dry-run", STUB_OUT="Testo di prova")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Testo di prova", result.stdout)
        self.assertNotIn("[TELEGRAM]", result.stdout)
        self.assertEqual(self.runs(), [])

    def test_in_pausa_salta_senza_chiamare_claude(self):
        self.gregario("pause")
        result = self.run_routine(STUB_OUT="non deve comparire")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")
        self.assertIsNone(self.claude_args())
        self.assertEqual(self.runs()[-1]["status"], "skipped")

    def test_routine_inesistente(self):
        result = self.run_routine("non-esiste")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Manca la routine", result.stderr)

    def test_morning_senza_strumenti(self):
        self.run_routine(STUB_OUT="Ciao")
        args = self.claude_args()
        self.assertIn("--tools", args)
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertNotIn("--allowedTools", args)
        self.assertIn("--restricted", args)
        self.assertIn("--no-session-persistence", args)


class TestAvvisiDiErrore(RunRoutineBase):
    def failing(self, err="", code=1, out="", **extra):
        return self.run_routine(STUB_ERR=err, STUB_EXIT=str(code), STUB_OUT=out, **extra)

    def test_login_scaduto(self):
        result = self.failing("Error: Not logged in · Please run /login")
        self.assertEqual(result.returncode, 1)
        self.assertIn("[TELEGRAM] ⚠️ Gregario: la routine 'morning' non è riuscita.", result.stdout)
        self.assertIn("login di Claude è scaduto", result.stdout)
        self.assertIn("/stato", result.stdout)
        last = self.runs()[-1]
        self.assertEqual(last["status"], "error")
        self.assertIn("login", last["reason"])

    def test_limite_d_uso(self):
        self.assertIn("limite d'uso", self.failing("API Error: 429 rate limit exceeded").stdout)

    def test_rete(self):
        self.assertIn("problema di rete", self.failing("getaddrinfo ENOTFOUND api.example.com").stdout)

    def test_tempo_scaduto(self):
        self.assertIn("tempo scaduto", self.failing("", code=142).stdout)

    def test_errore_sconosciuto_mostra_solo_il_codice(self):
        result = self.failing("qualcosa di strano e privato 123456789:" + "A" * 35, code=7)
        self.assertIn("errore di claude (codice 7)", result.stdout)
        self.assertNotIn("privato", result.stdout)           # il testo dell'errore non va mai su Telegram
        self.assertNotIn("A" * 35, result.stdout)

    def test_risposta_vuota(self):
        self.assertIn("testo vuoto", self.failing("", code=0, out="").stdout)

    def test_un_solo_avviso_ogni_sei_ore(self):
        first = self.failing("Error: not logged in")
        second = self.failing("Error: not logged in")
        self.assertIn("[TELEGRAM] ⚠️", first.stdout)
        self.assertNotIn("[TELEGRAM]", second.stdout)
        self.assertEqual([r["status"] for r in self.runs()], ["error", "error"])   # ma l'errore resta registrato

    def test_dopo_un_successo_il_prossimo_errore_viene_segnalato(self):
        self.failing("Error: not logged in")
        ok = self.run_routine(STUB_OUT="Ciao")
        self.assertIn("[TELEGRAM] Ciao", ok.stdout)
        again = self.failing("Error: not logged in")
        self.assertIn("[TELEGRAM] ⚠️", again.stdout)

    def test_dry_run_mostra_il_motivo_ma_non_avvisa(self):
        result = self.run_routine("morning", "--dry-run", STUB_ERR="Error: not logged in", STUB_EXIT="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("login di Claude è scaduto", result.stderr)
        self.assertNotIn("[TELEGRAM]", result.stdout)

    def test_claude_non_trovato(self):
        result = self.run_routine(CLAUDE_BIN="/percorso/inesistente/claude")
        self.assertEqual(result.returncode, 1)
        self.assertIn("non è installato", result.stdout)

    def test_i_log_non_contengono_token(self):
        self.failing("errore con token 123456789:" + "B" * 35)
        raw = (self.root / ".local" / "state" / "runs.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("B" * 35, raw)


class TestRoutineDaTelegram(RunRoutineBase):
    def test_strumenti_e_regole_di_sicurezza(self):
        self.add_routine(tools="WebSearch")
        result = self.run_routine("ricerca-prova", STUB_OUT="Una curiosità https://esempio.it/a")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.claude_args()
        self.assertEqual(args[args.index("--tools") + 1], "WebSearch")
        self.assertEqual(args[args.index("--allowedTools") + 1], "WebSearch")
        # il finto claude stampa un argomento per riga: il testo (su più righe) sta tra "-p" e "--restricted"
        prompt = "\n".join(args[args.index("-p") + 1:args.index("--restricted")])
        self.assertIn("routine automatica", prompt)
        self.assertIn("Cerca sul web una curiosità", prompt)
        self.assertIn("non cercare né citare LinkedIn, Indeed", prompt)

    def test_senza_strumenti_non_pre_approva_niente(self):
        self.add_routine(tools=None)
        self.run_routine("ricerca-prova", STUB_OUT="Testo")
        args = self.claude_args()
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertNotIn("--allowedTools", args)

    def test_il_risultato_passa_dal_filtro_dei_siti(self):
        self.add_routine()
        out = ("Barista - https://www.esempio-lavoro.it/barista\n"
               "Cameriere - https://it.indeed.com/viewjob?jk=1\n"
               "Commesso - https://www.linkedin.com/jobs/view/2")
        result = self.run_routine("ricerca-prova", STUB_OUT=out)
        self.assertIn("[TELEGRAM] Barista", result.stdout)
        self.assertNotIn("indeed", result.stdout.lower())
        self.assertNotIn("linkedin", result.stdout.lower())

    def test_se_tutto_viene_scartato_non_e_un_errore(self):
        self.add_routine()
        result = self.run_routine("ricerca-prova", STUB_OUT="https://www.linkedin.com/jobs/1")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Nessun risultato utile", result.stdout)
        self.assertEqual(self.runs()[-1]["status"], "ok")

    def test_routine_in_pausa_dallo_scheduler(self):
        self.add_routine()
        self.gregario("pause")
        result = self.run_routine("ricerca-prova", STUB_OUT="non deve comparire")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "")


if __name__ == "__main__":
    unittest.main()
