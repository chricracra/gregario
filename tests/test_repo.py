"""Controlli sul repository: file JSON validi, script eseguibili con sintassi corretta, niente dati personali.
Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import json
import os
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSON_FILES = [".claude/settings.json", ".claude/settings.fluid.example.json", ".mcp.json",
              "playwright-mcp.config.json", "package.json", "package-lock.json"]
# Il file locale non sta nel repo: lo controlliamo solo se c'è, perché se è rotto Claude Code lo ignora in silenzio.
LOCAL_JSON = ".claude/settings.local.json"


def shell_scripts():
    return sorted(list((ROOT / "scripts").glob("*.sh")) + list((ROOT / "deploy").glob("*.sh")) + [ROOT / ".githooks" / "pre-commit"])


class TestRepo(unittest.TestCase):
    def test_json_validi(self):
        for name in JSON_FILES + ([LOCAL_JSON] if (ROOT / LOCAL_JSON).exists() else []):
            with self.subTest(file=name):
                json.loads((ROOT / name).read_text(encoding="utf-8"))

    def test_regole_dei_permessi_senza_conflitti(self):
        """Il blocco (deny) vince sempre: una regola permessa in un file e negata in un altro non funzionerebbe."""
        committed = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
        for name in (".claude/settings.fluid.example.json", LOCAL_JSON):
            path = ROOT / name
            if not path.exists():
                continue
            with self.subTest(file=name):
                perms = json.loads(path.read_text(encoding="utf-8")).get("permissions", {})
                deny = set(perms.get("deny", [])) | set(committed["deny"])
                conflicts = [rule for rule in perms.get("allow", []) if rule in deny]
                self.assertEqual(conflicts, [], "regole permesse e negate insieme")

    def test_script_eseguibili(self):
        for path in shell_scripts() + [ROOT / "scripts" / "gregario.py"]:
            with self.subTest(file=str(path.relative_to(ROOT))):
                self.assertTrue(os.access(path, os.X_OK), "manca il permesso di esecuzione")

    def test_sintassi_degli_script(self):
        for path in shell_scripts():
            with self.subTest(file=str(path.relative_to(ROOT))):
                result = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_nessun_dato_personale_nei_file_del_repo(self):
        tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        if not tracked:
            self.skipTest("non è un repository git")
        pattern = re.compile(r"/Users/[a-z0-9_.-]+/|@gmail\.com|@hotmail\.|@outlook\.|\b\d{7,}:[A-Za-z0-9_-]{30,}")
        for name in tracked:
            path = ROOT / name
            if path.suffix in (".png", ".jpg", ".gif") or name == "package-lock.json" or name.startswith("tests/"):
                continue
            with self.subTest(file=name):
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, FileNotFoundError):
                    continue
                self.assertIsNone(pattern.search(text), "possibile dato personale o segreto")

    def test_subagenti_solo_strumenti_di_lettura(self):
        """I subagenti possono solo cercare sul web e leggere: niente Bash, Write, Edit né altri strumenti."""
        consentiti = {"WebSearch", "Read", "Grep", "Glob"}
        agenti = sorted((ROOT / ".claude" / "agents").glob("*.md"))
        self.assertGreaterEqual(len(agenti), 3)
        for path in agenti:
            with self.subTest(agente=path.name):
                testo = path.read_text(encoding="utf-8")
                self.assertTrue(testo.startswith("---\n"), "manca il frontmatter")
                intestazione = testo.split("---\n")[1]
                campi = dict(line.split(":", 1) for line in intestazione.strip().splitlines() if ":" in line)
                campi = {k.strip(): v.strip() for k, v in campi.items()}
                self.assertEqual(campi.get("name"), path.stem)
                self.assertGreater(len(campi.get("description", "")), 20)
                self.assertIn("tools", campi, "senza 'tools' erediterebbe tutti gli strumenti")
                strumenti = {x.strip() for x in campi["tools"].split(",")}
                self.assertTrue(strumenti <= consentiti, "strumenti non ammessi: %s" % (strumenti - consentiti))

    def test_elenco_siti_non_ammessi(self):
        domini = [r.strip() for r in (ROOT / "config" / "blocked-domains.txt").read_text(encoding="utf-8").splitlines()
                  if r.strip() and not r.startswith("#")]
        for obbligatorio in ("linkedin.com", "indeed.com", "tiktok.com", "fiverr.com"):
            self.assertIn(obbligatorio, domini)

    def test_modello_annunci_di_lavoro(self):
        """Il modello di routine deve vietare i siti non ammessi, la candidatura e non contenere dati personali."""
        testo = (ROOT / "routines" / "examples" / "annunci-lavoro.prompt.md").read_text(encoding="utf-8")
        self.assertIn("<PROVINCIA>", testo)                      # segnaposto: la provincia vera sta solo nei dati locali
        for sito in ("linkedin.com", "indeed.com", "glassdoor.com"):
            self.assertIn(sito, testo)
        self.assertIn("non ti candidi", testo)
        self.assertIn("blocked_domains", testo)

    def test_protezioni_principali_stanno_nel_repo(self):
        """Su una macchina appena clonata (il server) il file locale non esiste: le protezioni devono essere già nel repo."""
        perms = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
        deny, allow = perms["deny"], perms["allow"]
        for regola in ("Read(./.env)", "mcp__playwright__browser_run_code_unsafe", "mcp__playwright__browser_evaluate",
                       "mcp__playwright__browser_file_upload", "mcp__playwright__browser_cookie_get",
                       "mcp__claude_ai_Gmail__*", "mcp__claude_ai_Google_Drive__*"):
            with self.subTest(regola=regola):
                self.assertIn(regola, deny)
        # nel repo si pre-approva soltanto la risposta su Telegram
        self.assertEqual(allow, ["mcp__plugin_telegram_telegram__reply"])
        self.assertEqual([r for r in allow if r in deny], [])

    def test_readme_uso_responsabile_e_termini(self):
        """Il README deve rimandare ai termini ufficiali e non invitare a tenere il bot acceso 24 ore su 24 con l'abbonamento."""
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertRegex(readme, r"(?im)^## .*(uso responsabile|responsible use)")
        for link in ("https://www.anthropic.com/legal/consumer-terms", "https://www.anthropic.com/legal/aup",
                     "https://code.claude.com/docs/en/legal-and-compliance", "https://www.anthropic.com/legal/commercial-terms"):
            with self.subTest(link=link):
                self.assertIn(link, readme)
        promo = re.compile(r"sempre acces|sempre attiv|always[- ]on|24/7|24 ore su 24|24 hours a day|round[- ]the[- ]clock", re.IGNORECASE)
        for name in ("README.md", "package.json"):
            with self.subTest(file=name):
                self.assertIsNone(promo.search((ROOT / name).read_text(encoding="utf-8")), "frase promozionale sul bot sempre acceso")

    def test_nome_del_progetto_senza_marchi_di_terzi(self):
        """Nel nome del progetto e nel titolo del README non compaiono nomi o loghi di Claude, Anthropic o Telegram."""
        title = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()[0]
        name = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["name"]
        for text in (title, name):
            self.assertIsNone(re.search(r"claude|anthropic|telegram", text, re.IGNORECASE), text)
        images = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertEqual([f for f in images if f.lower().endswith((".png", ".jpg", ".jpeg", ".svg", ".gif", ".ico"))], [],
                         "il progetto non ha loghi: se ne aggiungi uno, non usare marchi di terzi")

    def test_gitignore_protegge_i_dati_locali(self):
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".env", ".local/", ".claude/settings.local.json", ".claude/skills/u-*/", "node_modules/"):
            with self.subTest(entry=entry):
                self.assertIn(entry, gitignore)


if __name__ == "__main__":
    unittest.main()
