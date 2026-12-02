"""Tests of deploy/chromium-libs-hint.sh and scripts/test-browser.sh, with a fake "claude": no network, no real browser.
Run them with:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUB = """#!/usr/bin/env bash
[ -n "${STUB_ERR:-}" ] && printf '%s\\n' "$STUB_ERR" >&2
[ -n "${STUB_OUT:-}" ] && printf '%s\\n' "$STUB_OUT"
exit "${STUB_EXIT:-0}"
"""


class TestChromiumLibsHint(unittest.TestCase):
    def hint(self, text, root="/some/folder"):
        return subprocess.run([str(ROOT / "deploy" / "chromium-libs-hint.sh"), root], input=text, capture_output=True, text=True, timeout=30)

    def test_missing_libraries_say_how_many_and_the_exact_command(self):
        names = "".join("  lib-%d\n" % i for i in range(50))
        result = self.hint("Missing system dependencies (50):\n" + names)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("50 system libraries are missing", result.stdout)
        # the old version printed only the last 4 package names, and never the command
        self.assertNotIn("lib-49", result.stdout)
        self.assertIn('sudo env "PATH=$PATH" ./node_modules/.bin/playwright install-deps chromium', result.stdout)
        self.assertIn("/some/folder", result.stdout)
        self.assertIn("install-deps --dry-run chromium", result.stdout)

    def test_everything_installed(self):
        result = self.hint("All system dependencies are installed.\n")
        self.assertEqual(result.returncode, 0)
        self.assertIn("ok: all the system libraries", result.stdout)
        self.assertNotIn("sudo", result.stdout)

    def test_unreadable_output_is_not_taken_for_success(self):
        for text in ("", "something unexpected\n", "Error: playwright crashed\n"):
            with self.subTest(text=text):
                result = self.hint(text)
                self.assertEqual(result.returncode, 0)
                self.assertIn("Could not tell", result.stdout)
                self.assertNotIn("ok: all", result.stdout)

    def test_big_output_is_read_reliably(self):
        # `command | grep -q` under pipefail failed at random on big inputs: here the text is captured first
        names = "".join("  some-library-package-%d\n" % i for i in range(20000))
        for _ in range(3):
            result = self.hint("Missing system dependencies (20000):\n" + names)
            self.assertIn("20000 system libraries are missing", result.stdout)

    def test_it_is_executable_and_installs_nothing(self):
        path = ROOT / "deploy" / "chromium-libs-hint.sh"
        self.assertTrue(os.access(path, os.X_OK))
        text = path.read_text(encoding="utf-8")
        for dangerous in ("apt-get", "apt install", "dpkg"):
            self.assertNotIn(dangerous, text)                              # it only prints the command, it never installs anything


class TestBrowserTestScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "tests").mkdir()
        shutil.copy(ROOT / "tests" / "browser.prompt.md", self.root / "tests")
        (self.root / "node_modules" / "@playwright" / "mcp").mkdir(parents=True)
        (self.root / ".local" / "browsers").mkdir(parents=True)
        self.stub = self.root / "fake-claude.sh"
        self.stub.write_text(STUB, encoding="utf-8")
        self.stub.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def run_test_browser(self, **extra):
        env = dict(os.environ, CLAUDE_BIN=str(self.stub), GREGARIO_PATH_EXACT="1")
        for var in ("STUB_OUT", "STUB_ERR", "STUB_EXIT", "GREGARIO_ROOT"):
            env.pop(var, None)
        env.update(extra)
        return subprocess.run([str(self.root / "scripts" / "test-browser.sh")], cwd=self.root, env=env, capture_output=True, text=True, timeout=60)

    def test_success(self):
        result = self.run_test_browser(STUB_OUT='- **Title:** "Example Domain" (https://example.com/)')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Example Domain", result.stdout)
        self.assertIn("Browser test OK.", result.stdout)

    def test_failure_with_exit_code_zero_is_still_a_failure(self):
        # seen on a real install: the tool was "Not available", claude answered and exited with 0
        result = self.run_test_browser(STUB_OUT="I could not run the test: browser_navigate returned Not available.")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("The browser test FAILED", result.stderr)
        self.assertNotIn("Browser test OK.", result.stdout)

    def test_untrusted_folder_gets_a_clear_hint(self):
        err = "Ignoring 1 permissions.allow entry from .claude/settings.json: this workspace has not been trusted."
        result = self.run_test_browser(STUB_OUT="Not available", STUB_ERR=err)
        self.assertEqual(result.returncode, 1)
        self.assertIn("does not trust this folder", result.stderr)
        self.assertIn("accept the folder trust prompt", result.stderr)

    def test_no_trust_hint_when_the_log_line_is_from_an_older_run(self):
        log = self.root / ".local" / "logs" / "test-browser.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("this workspace has not been trusted (an older run)\n", encoding="utf-8")
        result = self.run_test_browser(STUB_OUT="Not available", STUB_ERR="some other problem")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("trust", result.stderr)

    def test_claude_error_code_is_reported(self):
        result = self.run_test_browser(STUB_EXIT="3", STUB_OUT="")
        self.assertEqual(result.returncode, 1)
        self.assertIn("exit code 3", result.stderr)

    def test_missing_pieces_are_reported_before_running(self):
        shutil.rmtree(self.root / ".local" / "browsers")
        result = self.run_test_browser(STUB_OUT="Example Domain")
        self.assertEqual(result.returncode, 1)
        self.assertIn("The browser is missing", result.stderr)


if __name__ == "__main__":
    unittest.main()
