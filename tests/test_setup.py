"""Test di scripts/setup.sh: solo "prova a vuoto" e opzioni, mai installazioni vere.
Lo script gira in una copia temporanea del progetto. Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / ".env.example", self.root / ".env.example")
        # programmi finti: il risultato non dipende da cosa è installato sul computer che lancia il test
        self.bin = self.root.parent / (self.root.name + "-bin")
        self.bin.mkdir()
        for name in ("node", "bun", "tmux", "curl", "claude"):
            stub = self.bin / name
            stub.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            stub.chmod(0o755)
        (self.bin / "python3").symlink_to(sys.executable)

    def tearDown(self):
        shutil.rmtree(self.bin, ignore_errors=True)
        self.tmp.cleanup()

    def run_setup(self, *args):
        env = dict(os.environ)
        env.pop("GREGARIO_ROOT", None)
        env.update(PATH="%s:/usr/bin:/bin" % self.bin, GREGARIO_PATH_EXACT="1")
        return subprocess.run([str(self.root / "scripts" / "setup.sh"), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)

    def test_prova_a_vuoto_non_cambia_niente(self):
        result = self.run_setup("--dry-run", "--yes")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PROVA A VUOTO", result.stdout)
        self.assertIn("[prova a vuoto] eseguirei: cp .env.example .env", result.stdout)
        self.assertIn("[prova a vuoto] eseguirei: chmod 600 .env", result.stdout)
        self.assertIn("ti chiederei il token del bot (digitazione nascosta)", result.stdout)
        self.assertIn("claude plugin install telegram@claude-plugins-official --scope project", result.stdout)
        self.assertIn("scripts/install-browser.sh", result.stdout)
        self.assertIn("scripts/install-whisper.sh", result.stdout)
        self.assertIn("Prossimi passi", result.stdout)
        self.assertFalse((self.root / ".env").exists(), "la prova a vuoto non deve creare file")
        self.assertFalse((self.root / ".local").exists() and any((self.root / ".local").iterdir()), "né cartelle di dati")

    def test_le_opzioni_saltano_i_passaggi(self):
        result = self.run_setup("--dry-run", "--yes", "--skip-browser", "--skip-plugin", "--skip-voice")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("saltato (--skip-browser)", result.stdout)
        self.assertIn("saltato (--skip-plugin)", result.stdout)
        self.assertIn("saltata (--skip-voice)", result.stdout)
        self.assertNotIn("claude plugin install", result.stdout.split("Prossimi passi")[0])

    def test_opzione_sconosciuta(self):
        result = self.run_setup("--fai-tutto")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Opzione non riconosciuta", result.stderr)

    def test_aiuto(self):
        result = self.run_setup("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Non usa MAI sudo", result.stdout)

    def test_check_lancia_il_doctor(self):
        result = self.run_setup("--check")
        self.assertEqual(result.returncode, 1)            # senza .env c'è almeno un problema
        self.assertIn("Gregario doctor", result.stdout)
        self.assertIn(".env non trovato", result.stdout)

    def test_non_usa_mai_sudo(self):
        text = (ROOT / "scripts" / "setup.sh").read_text(encoding="utf-8")
        code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#") and "echo" not in l)
        self.assertNotIn("sudo ", code)


if __name__ == "__main__":
    unittest.main()
