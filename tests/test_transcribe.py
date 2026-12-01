"""Test di scripts/transcribe.sh con un finto motore: nessun modello, nessuna rete.
Lo script gira in una copia temporanea del progetto. Si lanciano con:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUB_PY = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$ARGS_FILE"
[ -n "${STUB_ERR:-}" ] && printf '%s\\n' "$STUB_ERR" >&2
[ -n "${STUB_OUT:-}" ] && printf '%s\\n' "$STUB_OUT"
exit "${STUB_EXIT:-0}"
"""


class TestTranscribe(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.inbox = self.root / ".local" / "telegram" / "inbox"
        self.inbox.mkdir(parents=True)
        self.voice = self.inbox / "voce.oga"
        self.voice.write_bytes(b"finto audio")
        self.args_file = self.root / "argomenti.txt"

    def tearDown(self):
        self.tmp.cleanup()

    def install_stub(self):
        py = self.root / ".local" / "venv-whisper" / "bin" / "python"
        py.parent.mkdir(parents=True)
        py.write_text(STUB_PY, encoding="utf-8")
        py.chmod(0o755)

    def run_script(self, *args, **extra):
        env = dict(os.environ)
        for var in ("GREGARIO_STT_BACKEND", "STT_BACKEND", "WHISPER_MODEL", "STUB_OUT", "STUB_ERR", "STUB_EXIT"):
            env.pop(var, None)
        env.update(MLX_WHISPER_BIN="/percorso/inesistente/mlx_whisper", ARGS_FILE=str(self.args_file))   # mai il motore vero
        env.update(extra)
        return subprocess.run([str(self.root / "scripts" / "transcribe.sh"), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=60)

    def write_env(self, text):
        (self.root / ".env").write_text(text, encoding="utf-8")

    # --- protezioni (valgono per ogni motore)
    def test_solo_file_della_inbox(self):
        outside = self.root / "altro.oga"
        outside.write_bytes(b"x")
        result = self.run_script(str(outside))
        self.assertEqual(result.returncode, 1)
        self.assertIn("solo file in .local/telegram/inbox", result.stderr)

    def test_solo_formati_audio(self):
        (self.inbox / "note.txt").write_text("ciao")
        result = self.run_script(str(self.inbox / "note.txt"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("formato non audio", result.stderr)

    def test_non_segue_i_collegamenti_simbolici(self):
        secret = self.root / "segreto.txt"
        secret.write_text("dati riservati")
        link = self.inbox / "trucco.oga"
        link.symlink_to(secret)
        result = self.run_script(str(link))
        self.assertEqual(result.returncode, 1)
        self.assertIn("collegamenti simbolici", result.stderr)

    def test_lingua_e_file_mancante(self):
        self.assertIn("2 lettere", self.run_script(str(self.voice), "italiano").stderr)
        self.assertIn("file non trovato", self.run_script(str(self.inbox / "non-c-e.oga")).stderr)
        self.assertIn("uso:", self.run_script().stderr)

    # --- scelta e uso del motore
    def test_senza_motori_dice_cosa_fare(self):
        result = self.run_script(str(self.voice))
        self.assertEqual(result.returncode, 1)
        self.assertIn("scripts/install-whisper.sh", result.stderr)
        self.assertIn("scrivere il messaggio a testo", result.stderr)

    def test_usa_faster_whisper_se_installato(self):
        self.install_stub()
        result = self.run_script(str(self.voice), STUB_OUT="Ciao dal motore finto")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Ciao dal motore finto")
        args = self.args_file.read_text(encoding="utf-8").splitlines()
        self.assertTrue(args[0].endswith("transcribe_faster.py"))
        self.assertEqual(args[args.index("--model") + 1], "small")
        self.assertEqual(args[args.index("--lang") + 1], "it")
        self.assertTrue(args[args.index("--models-dir") + 1].endswith(".local/models"))
        saved = (self.root / ".local" / "transcripts" / "voce.txt").read_text(encoding="utf-8")
        self.assertIn("Ciao dal motore finto", saved)

    def test_modello_e_lingua_configurabili(self):
        self.install_stub()
        self.write_env("WHISPER_MODEL=medium\n")
        self.run_script(str(self.voice), "en", STUB_OUT="Hello")
        args = self.args_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(args[args.index("--model") + 1], "medium")
        self.assertEqual(args[args.index("--lang") + 1], "en")

    def test_modello_non_valido(self):
        self.install_stub()
        result = self.run_script(str(self.voice), WHISPER_MODEL="small; rm -rf /")
        self.assertEqual(result.returncode, 1)
        self.assertIn("WHISPER_MODEL non valido", result.stderr)

    def test_errore_del_motore(self):
        self.install_stub()
        result = self.run_script(str(self.voice), STUB_ERR="boom", STUB_EXIT="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("faster-whisper ha dato errore", result.stderr)

    def test_motore_forzato_non_valido(self):
        self.install_stub()
        result = self.run_script(str(self.voice), GREGARIO_STT_BACKEND="altro")
        self.assertEqual(result.returncode, 1)
        self.assertIn("STT_BACKEND non valido", result.stderr)

    def test_motore_forzato_da_env_file(self):
        self.install_stub()
        self.write_env("STT_BACKEND=mlx\n")
        result = self.run_script(str(self.voice))
        self.assertEqual(result.returncode, 1)
        self.assertIn("mlx_whisper non trovato", result.stderr)


if __name__ == "__main__":
    unittest.main()
