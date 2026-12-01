"""Test of scripts/restart-bot.sh with stub stop/start scripts: nothing real is stopped or started.
Run it with:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestRestartBot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        self.order = self.root / "order.txt"
        for name in ("stop", "start"):                           # the real ones would touch the real tmux session
            stub = self.root / "scripts" / ("%s.sh" % name)
            stub.write_text('#!/bin/sh\necho %s >> "%s"\n' % (name, self.order), encoding="utf-8")
            stub.chmod(0o755)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        tmux = self.bin / "tmux"
        tmux.write_text('#!/bin/sh\n[ -z "$FAKE_TMUX_DOWN" ]\n', encoding="utf-8")       # has-session: succeeds unless told otherwise
        tmux.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, **extra):
        env = dict(os.environ, PATH="%s:/usr/bin:/bin" % self.bin, GREGARIO_PATH_EXACT="1", GREGARIO_RESTART_PAUSE="0", GREGARIO_RESTART_SETTLE="0")
        env.update(extra)
        return subprocess.run([str(self.root / "scripts" / "restart-bot.sh"), *args], cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_stops_then_starts_and_logs(self):
        result = self.run_script("0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.order.read_text(encoding="utf-8").split(), ["stop", "start"])
        log = (self.root / ".local" / "logs" / "restart.log").read_text(encoding="utf-8")
        self.assertIn("restart requested", log)
        self.assertIn("bot is running again", log)

    def test_reports_when_the_bot_does_not_come_back(self):
        result = self.run_script("0", FAKE_TMUX_DOWN="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR", (self.root / ".local" / "logs" / "restart.log").read_text(encoding="utf-8"))

    def test_invalid_delay_becomes_zero(self):
        result = self.run_script("abc; rm -rf /")
        self.assertEqual(result.returncode, 0)
        self.assertIn("waiting 0s", (self.root / ".local" / "logs" / "restart.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
