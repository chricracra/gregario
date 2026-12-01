"""Tests of scripts/transcribe.sh with a fake engine: no model, no network.
The script runs in a temporary copy of the project. Run them with:  python3 -m unittest discover -s tests -v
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
        self.voice = self.inbox / "voice.oga"
        self.voice.write_bytes(b"fake audio")
        self.args_file = self.root / "arguments.txt"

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
        env.update(MLX_WHISPER_BIN="/nonexistent/path/mlx_whisper", ARGS_FILE=str(self.args_file))   # never the real engine
        env.update(extra)
        return subprocess.run([str(self.root / "scripts" / "transcribe.sh"), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=60)

    def write_env(self, text):
        (self.root / ".env").write_text(text, encoding="utf-8")

    # --- protections (valid for every engine)
    def test_only_inbox_files(self):
        outside = self.root / "other.oga"
        outside.write_bytes(b"x")
        result = self.run_script(str(outside))
        self.assertEqual(result.returncode, 1)
        self.assertIn("only transcribe files in .local/telegram/inbox", result.stderr)

    def test_only_audio_formats(self):
        (self.inbox / "note.txt").write_text("hello")
        result = self.run_script(str(self.inbox / "note.txt"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("not an audio format", result.stderr)

    def test_does_not_follow_symbolic_links(self):
        secret = self.root / "secret.txt"
        secret.write_text("confidential data")
        link = self.inbox / "trick.oga"
        link.symlink_to(secret)
        result = self.run_script(str(link))
        self.assertEqual(result.returncode, 1)
        self.assertIn("symbolic links", result.stderr)

    def test_language_and_missing_file(self):
        self.assertIn("2-letter code", self.run_script(str(self.voice), "italian").stderr)
        self.assertIn("file not found", self.run_script(str(self.inbox / "missing.oga")).stderr)
        self.assertIn("usage:", self.run_script().stderr)

    # --- engine choice and use
    def test_without_engines_it_says_what_to_do(self):
        result = self.run_script(str(self.voice))
        self.assertEqual(result.returncode, 1)
        self.assertIn("scripts/install-whisper.sh", result.stderr)
        self.assertIn("write the message as text", result.stderr)

    def test_uses_faster_whisper_if_installed(self):
        self.install_stub()
        result = self.run_script(str(self.voice), STUB_OUT="Hello from the fake engine")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Hello from the fake engine")
        args = self.args_file.read_text(encoding="utf-8").splitlines()
        self.assertTrue(args[0].endswith("transcribe_faster.py"))
        self.assertEqual(args[args.index("--model") + 1], "small")
        self.assertNotIn("--lang", args)                      # no language: detected automatically
        self.assertTrue(args[args.index("--models-dir") + 1].endswith(".local/models"))
        saved = (self.root / ".local" / "transcripts" / "voice.txt").read_text(encoding="utf-8")
        self.assertIn("Hello from the fake engine", saved)

    def test_language_from_env_file(self):
        self.install_stub()
        self.write_env("STT_LANGUAGE=it\n")
        self.run_script(str(self.voice), STUB_OUT="Ciao")
        args = self.args_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(args[args.index("--lang") + 1], "it")

    def test_model_and_language_are_configurable(self):
        self.install_stub()
        self.write_env("WHISPER_MODEL=medium\n")
        self.run_script(str(self.voice), "en", STUB_OUT="Hello")
        args = self.args_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(args[args.index("--model") + 1], "medium")
        self.assertEqual(args[args.index("--lang") + 1], "en")

    def test_invalid_model(self):
        self.install_stub()
        result = self.run_script(str(self.voice), WHISPER_MODEL="small; rm -rf /")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid WHISPER_MODEL", result.stderr)

    def test_engine_error(self):
        self.install_stub()
        result = self.run_script(str(self.voice), STUB_ERR="boom", STUB_EXIT="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("faster-whisper gave an error", result.stderr)

    def test_invalid_forced_engine(self):
        self.install_stub()
        result = self.run_script(str(self.voice), GREGARIO_STT_BACKEND="other")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid STT_BACKEND", result.stderr)

    def test_engine_forced_from_env_file(self):
        self.install_stub()
        self.write_env("STT_BACKEND=mlx\n")
        result = self.run_script(str(self.voice))
        self.assertEqual(result.returncode, 1)
        self.assertIn("mlx_whisper not found", result.stderr)


if __name__ == "__main__":
    unittest.main()
