"""Test of scripts/bot.sh with a stub claude: it must start from a clean state, even when launched from inside another Claude Code session.
Run it with:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "123456789:" + "Ab3_" * 8 + "xyz"           # fake, with the right format


class TestBotStart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\n" % TOKEN, encoding="utf-8")
        (self.root / ".env").chmod(0o600)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        stub = self.bin / "claude"
        stub.write_text('#!/bin/sh\nenv | cut -d= -f1 | sort > "%s/names"\nprintf \'%%s\\n\' "$@" > "%s/args"\n'
                        'printf \'%%s %%s\\n\' "${CLAUDE_CODE_DISABLE_AUTO_MEMORY:-}" "${GREGARIO_BOT:-}" > "%s/values"\n' % (self.root, self.root, self.root),
                        encoding="utf-8")
        stub.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def run_bot(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "TELEGRAM", "GREGARIO"))}
        env.update(PATH="%s:/usr/bin:/bin" % self.bin, GREGARIO_PATH_EXACT="1")
        env.update(extra)
        return subprocess.run([str(self.root / "scripts" / "bot.sh")], cwd=self.root, env=env, capture_output=True, text=True, timeout=60)

    def test_starts_clean_when_launched_from_inside_another_claude_session(self):
        """Variables of a parent session make claude take itself for a child session, which does not start the Telegram plugin."""
        polluted = dict(CLAUDECODE="1", CLAUDE_CODE_CHILD_SESSION="1", CLAUDE_CODE_SESSION_ID="abc", CLAUDE_CODE_MESSAGING_TOKEN="secret",
                        CLAUDE_CODE_ENTRYPOINT="cli", CLAUDE_PID="123", GREGARIO_BOT="0")
        result = self.run_bot(**polluted)
        self.assertEqual(result.returncode, 0, result.stderr)
        names = (self.root / "names").read_text(encoding="utf-8").split()
        for name in ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_PID"):
            with self.subTest(name=name):
                self.assertNotIn(name, names)
        self.assertIn("TELEGRAM_BOT_TOKEN", names)                        # the bot's own settings are there
        self.assertIn("TELEGRAM_STATE_DIR", names)
        self.assertEqual((self.root / "values").read_text(encoding="utf-8").strip(), "1 1")   # automatic memory off, the bot's own hooks on

    def test_the_channel_flag_and_manual_permissions_are_there(self):
        self.run_bot()
        args = (self.root / "args").read_text(encoding="utf-8").splitlines()
        self.assertIn("--channels", args)
        self.assertEqual(args[args.index("--permission-mode") + 1], "manual")
        self.assertNotIn(TOKEN, " ".join(args))                           # the token never appears on the command line


if __name__ == "__main__":
    unittest.main()
