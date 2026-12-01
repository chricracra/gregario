"""Test di scripts/prepublish-check.sh su repository temporanei (nessuna rete, niente gitleaks, niente test annidati).
Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERSON = "Mario Rossi"                               # identità "globale" finta
PERSON_MAIL = "mario.rossi@mail-privata.test"
NOREPLY = "1+octocat@users.noreply.github.com"
PIN = "0123456789abcdef0123456789abcdef01234567"


class PrepublishBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        (base / "home").mkdir()
        (base / "gitconfig").write_text("[user]\n\tname = %s\n\temail = %s\n" % (PERSON, PERSON_MAIL), encoding="utf-8")
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(base / "gitconfig"), GIT_CONFIG_NOSYSTEM="1",
                        HOME=str(base / "home"), USER="tester", GREGARIO_PATH_EXACT="1")
        for var in ("GREGARIO_ROOT",):
            self.env.pop(var, None)
        shutil.copytree(ROOT / "scripts", self.repo / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "octocat")
        self.git("config", "user.email", NOREPLY)
        self.write(".gitignore", "scripts/\n.local/\n.env\n")
        self.write("README.md", "# Prova\n\n## Avvertenze\nSoftware sperimentale.\n\n## Uso responsabile e termini\nLeggi i termini.\n\n## Licenza\nMIT\n")
        for name in ("LICENSE", "SECURITY.md", "CONTRIBUTING.md", "THIRD_PARTY.md"):
            self.write(name, "contenuto di %s\n" % name)
        self.write(".env.example", "# esempio\nTOKEN=\n")
        self.write(".github/workflows/ci.yml", "jobs:\n  t:\n    steps:\n      - uses: actions/checkout@%s\n" % PIN)
        self.commit("base")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, env=None):
        return subprocess.run(["git", *args], cwd=self.repo, env=env or self.env, capture_output=True, text=True, check=True)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message, env=None, force=()):
        """Salva tutto ciò che git non ignora; `force` aggiunge a mano file ignorati (per simulare uno sbaglio)."""
        for path in force:
            self.git("add", "-f", path, env=env)
        self.git("add", "-A", ".", env=env)                      # scripts/ e .local/ sono nel .gitignore del repository di prova
        self.git("commit", "-q", "--allow-empty", "-m", message, env=env)

    def check(self, *flags):
        return subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--skip-tests", "--skip-gitleaks", *flags],
                              cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=120)


class TestPrepublish(PrepublishBase):
    def assertFails(self, result, text):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("✘", result.stdout)
        self.assertIn(text, result.stdout)
        self.assertNotIn(PERSON, result.stdout)                  # il valore personale non si stampa mai
        self.assertNotIn(PERSON_MAIL, result.stdout)

    def test_repository_pulito(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 problemi", result.stdout)
        self.assertNotIn("✘", result.stdout)
        self.assertIn("controllate", result.stdout)
        self.assertIn("nome in git (globale)", result.stdout)

    def test_env_tracciato(self):
        self.write(".env", "TOKEN=segreto\n")
        self.commit("sbaglio", force=[".env"])
        self.assertFails(self.check(), "tracciato da git: .env")

    def test_dati_locali_tracciati(self):
        self.write(".local/dati.txt", "x\n")
        self.write(".claude/settings.local.json", "{}\n")
        self.commit("sbaglio", force=[".local/dati.txt"])
        out = self.check().stdout
        self.assertIn("tracciato da git: .local/dati.txt", out)
        self.assertIn("tracciato da git: .claude/settings.local.json", out)

    def test_nome_reale_in_un_file(self):
        self.write("docs.md", "Scritto da %s per gli amici\n" % PERSON)
        self.commit("aggiunge docs")
        result = self.check()
        self.assertFails(result, "nome in git (globale): trovato in 1 file")
        self.assertIn("in 1 commit della cronologia", result.stdout)

    def test_dato_solo_nella_cronologia(self):
        self.write("docs.md", "Scritto da %s\n" % PERSON)
        self.commit("aggiunge")
        (self.repo / "docs.md").unlink()
        self.commit("toglie")
        result = self.check()
        self.assertFails(result, "trovato in 0 file, in 2 commit della cronologia")
        self.assertIn("git filter-repo", result.stdout)

    def test_voce_personale_dell_utente(self):
        (self.repo / ".local").mkdir(exist_ok=True)
        (self.repo / ".local" / "personal-patterns.txt").write_text("# le mie voci\ncittà: Springfield\nQuartiereSegreto\n", encoding="utf-8")
        self.write("note.md", "Abito a Springfield, nel QuartiereSegreto, da anni\n")
        self.commit("note")
        result = self.check()
        self.assertFails(result, "tua voce (città): trovato in 1 file")
        self.assertNotIn("Springfield", result.stdout)
        self.assertNotIn("QuartiereSegreto", result.stdout)
        self.assertIn("tua voce n.2", result.stdout)

    def test_voce_con_caratteri_speciali_e_confini_di_parola(self):
        (self.repo / ".local").mkdir(exist_ok=True)
        (self.repo / ".local" / "personal-patterns.txt").write_text("nome: pino\n", encoding="utf-8")
        self.write("a.md", "il progetto pinocchio è pubblico\n")      # "pino" dentro un'altra parola: NON è un riscontro
        self.commit("a")
        self.assertEqual(self.check().returncode, 0)
        self.write("b.md", "scrivimi: pino.\n")                          # parola intera: è un riscontro
        self.commit("b")
        self.assertFails(self.check(), "tua voce (nome): trovato in 1 file")

    def test_dato_personale_in_un_messaggio_di_commit(self):
        self.commit("Aggiunge le note di %s" % PERSON)
        result = self.check()
        self.assertFails(result, "trovato in 0 file, in 0 commit della cronologia e in 1 messaggi di commit")
        self.assertIn("git filter-repo", result.stdout)

    def test_autore_con_email_non_anonima(self):
        env = dict(self.env, GIT_AUTHOR_EMAIL="vera@casa-mia.test", GIT_COMMITTER_EMAIL="vera@casa-mia.test")
        self.write("x.txt", "x\n")
        self.commit("con email vera", env=env)
        self.assertFails(self.check(), "indirizzi email non anonimi tra gli autori")

    def test_nome_reale_come_autore(self):
        env = dict(self.env, GIT_AUTHOR_NAME=PERSON, GIT_COMMITTER_NAME=PERSON)
        self.write("x.txt", "x\n")
        self.commit("con nome vero", env=env)
        self.assertFails(self.check(), "compare come autore")

    def test_file_richiesti_mancanti(self):
        self.git("rm", "-q", "SECURITY.md", "CONTRIBUTING.md")
        self.commit("toglie")
        out = self.check().stdout
        self.assertIn("✘ manca SECURITY.md", out)
        self.assertIn("✘ manca CONTRIBUTING.md", out)

    def test_env_example_con_valori(self):
        self.write(".env.example", "TOKEN=123456\n")
        self.commit("valore")
        self.assertFails(self.check(), ".env.example contiene valori")

    def test_token_con_formato_telegram(self):
        self.write("note.md", "token: %s\n" % ("123456789" + ":" + "A" * 35))
        self.commit("sbaglio")
        self.assertFails(self.check(), "formato di un token Telegram")

    def test_avvisi_che_non_bloccano(self):
        self.write("contatti.md", "scrivimi a qualcuno@azienda-vera.org\npercorso /Users/mario/progetti/x\n")
        (self.repo / "grande.bin").write_bytes(b"0" * (1024 * 1024 + 10))
        self.commit("avvisi")
        (self.repo / "locale.txt").write_text("non salvato", encoding="utf-8")        # modifica non salvata
        self.git("add", "locale.txt")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("! indirizzi email nei file", result.stdout)
        self.assertIn("! percorsi personali nei file", result.stdout)
        self.assertIn("! file sopra 1 MB", result.stdout)
        self.assertIn("! ci sono modifiche non salvate", result.stdout)

    def test_readme_senza_sezione_sui_termini(self):
        self.write("README.md", "# Prova\n\n## Avvertenze\nSoftware sperimentale.\n")
        self.commit("toglie la sezione")
        self.assertFails(self.check(), "non ha la sezione")

    def test_azioni_della_ci_non_fissate(self):
        self.write(".github/workflows/ci.yml", "jobs:\n  t:\n    steps:\n      - uses: actions/checkout@%s\n      - uses: altra/azione@v3\n" % PIN)
        self.commit("non fissata")
        self.assertIn("! nella CI ci sono azioni non fissate", self.check().stdout)

    def test_opzione_sconosciuta_e_aiuto(self):
        bad = subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--boh"], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        good = subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--help"], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(good.returncode, 0)
        self.assertIn("non stampa mai il valore", good.stdout.replace("Non stampa mai", "non stampa mai"))

    def test_promemoria_finale_a_mano(self):
        out = self.check().stdout
        self.assertIn("termini di Anthropic", out)
        self.assertIn("verifica in due passaggi", out)
        self.assertIn("--visibility public", out)


if __name__ == "__main__":
    unittest.main()
