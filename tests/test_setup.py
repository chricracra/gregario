"""Tests of scripts/setup.sh: only the dry run and the options, never real installations.
The script runs in a temporary copy of the project. Run them with:  python3 -m unittest discover -s tests -v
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
        # fake programs: the result does not depend on what is installed on the computer running the test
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

    def test_dry_run_changes_nothing(self):
        result = self.run_setup("--dry-run", "--yes")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("DRY RUN", result.stdout)
        self.assertIn("[dry run] would run: cp .env.example .env", result.stdout)
        self.assertIn("[dry run] would run: chmod 600 .env", result.stdout)
        self.assertNotIn("created .env", result.stdout)             # it created nothing: a dry run must not claim it did
        self.assertIn("I would ask you for the bot token (hidden typing)", result.stdout)
        self.assertIn("claude plugin install telegram@claude-plugins-official --scope project", result.stdout)
        self.assertIn("scripts/install-browser.sh", result.stdout)
        self.assertIn("scripts/install-whisper.sh", result.stdout)
        self.assertIn("Next steps", result.stdout)
        self.assertFalse((self.root / ".env").exists(), "the dry run must not create files")
        self.assertFalse((self.root / ".local").exists() and any((self.root / ".local").iterdir()), "nor data folders")

    def test_options_skip_the_steps(self):
        result = self.run_setup("--dry-run", "--yes", "--skip-browser", "--skip-plugin", "--skip-voice")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("skipped (--skip-browser)", result.stdout)
        self.assertIn("skipped (--skip-plugin)", result.stdout)
        self.assertIn("skipped (--skip-voice)", result.stdout)
        self.assertNotIn("claude plugin install", result.stdout.split("Next steps")[0])

    def test_unknown_option(self):
        result = self.run_setup("--do-everything")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unrecognized option", result.stderr)

    def test_help(self):
        result = self.run_setup("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("NEVER uses sudo", result.stdout)

    def test_check_runs_the_doctor(self):
        result = self.run_setup("--check")
        self.assertEqual(result.returncode, 1)            # without .env there is at least one problem
        self.assertIn("Gregario doctor", result.stdout)
        self.assertIn(".env not found", result.stdout)

    def test_never_uses_sudo(self):
        text = (ROOT / "scripts" / "setup.sh").read_text(encoding="utf-8")
        code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#") and "echo" not in l)
        self.assertNotIn("sudo ", code)


if __name__ == "__main__":
    unittest.main()
