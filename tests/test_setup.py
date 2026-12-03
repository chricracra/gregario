"""Tests of scripts/setup.sh: only the dry run and the options, never real installations.
The script runs in a temporary copy of the project. Run them with:  python3 -m unittest discover -s tests -v
"""
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # works with "unittest discover -s tests" and with "-m unittest tests.test_setup"
from helpers import have_ensurepip, make_jail, run_in_terminal, write_stub  # noqa: E402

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
        for name in ("scripts/setup.sh", "scripts/install-runtimes.sh", "deploy/setup-oracle.sh", "deploy/chromium-libs-hint.sh"):
            with self.subTest(script=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                code = "\n".join(l for l in text.splitlines() if not l.strip().startswith("#") and "echo" not in l and "die " not in l)
                self.assertNotIn("sudo ", code)           # sudo only appears in the messages that tell the owner what to run


CLAUDE_STUB = """case "$1" in
  auth) if [ -f "$HOME/.claude-logged-in" ]; then echo "Login method: Claude Pro account"; exit 0; fi; echo "Not logged in" >&2; exit 1 ;;
  *) exit 0 ;;
esac"""
LINUX_PROGRAMS = ("git", "curl", "unzip", "tmux", "xz", "perl", "apt-get")
SKIPS = ("--skip-browser", "--skip-plugin", "--skip-voice")
JAIL_NUMBER = itertools.count(1)


class SetupPlatformBase(unittest.TestCase):
    """setup.sh as it would run on another system: GREGARIO_OS says which, and the PATH is a folder with only the programs the test wants."""
    os_name = "Linux"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.root = self.base / "root"
        self.root.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        for name in ("scripts", "deploy"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / ".env.example", self.root / ".env.example")

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, fakes, stubs=None, **extra):
        jail = make_jail(self.base, fakes=fakes, stubs=stubs, name="jail-%d" % next(JAIL_NUMBER))
        env = dict(os.environ)
        env.pop("GREGARIO_ROOT", None)
        env.update(PATH=str(jail), GREGARIO_PATH_EXACT="1", GREGARIO_OS=self.os_name, HOME=str(self.home))
        env.update(extra)
        return env

    def run_setup(self, *args, fakes=(), stubs=None, **extra):
        return subprocess.run([str(self.root / "scripts" / "setup.sh"), *args], cwd=self.root, env=self.env(fakes, stubs, **extra),
                              capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


@unittest.skipUnless(have_ensurepip(), "this python has no ensurepip: the Linux check would also ask for python3-venv")
class TestSetupLinux(SetupPlatformBase):
    def without(self, *names):
        return tuple(p for p in LINUX_PROGRAMS if p not in names)

    def trusted_and_logged_in(self, trusted=True, logged_in=True, trust_path=None):
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(trust_path or self.root): {"hasTrustDialogAccepted": trusted}}}), encoding="utf-8")
        if logged_in:
            (self.home / ".claude-logged-in").write_text("", encoding="utf-8")

    def test_missing_system_programs_print_one_sudo_block(self):
        result = self.run_setup("--yes", fakes=self.without("unzip", "xz"))
        out = result.stdout
        self.assertEqual(result.returncode, 1, out + result.stderr)
        self.assertIn("Missing system programs: unzip xz", out)
        self.assertIn("sudo apt-get update && sudo apt-get install -y git curl unzip tmux python3 python3-venv xz-utils ca-certificates perl", out)
        self.assertIn("never uses sudo", out)
        self.assertIn("Still missing: unzip xz", out)
        self.assertFalse((self.root / ".env").exists(), "it stops before changing anything")

    def test_dry_run_goes_on_after_the_sudo_block(self):
        result = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=self.without("unzip"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Missing system programs: unzip", result.stdout)
        self.assertIn("Next steps", result.stdout)

    def test_not_debian_says_so(self):
        result = self.run_setup("--yes", fakes=self.without("unzip", "apt-get"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("This is not Debian or Ubuntu", result.stdout)
        self.assertNotIn("sudo apt-get update", result.stdout)

    def test_dry_run_offers_node_bun_and_claude_code(self):
        result = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=LINUX_PROGRAMS)
        out = result.stdout
        self.assertEqual(result.returncode, 0, out + result.stderr)
        self.assertIn("[dry run] would run: %s/scripts/install-runtimes.sh" % self.root, out)
        self.assertIn("curl -fsSL https://claude.ai/install.sh | bash", out)
        self.assertIn("[dry run] after the installation I would check the login and the folder trust", out)
        self.assertFalse((self.home / ".local").exists(), "a dry run installs nothing")
        self.assertFalse((self.root / ".env").exists())

    def test_claude_code_installer_runs_and_its_result_is_used(self):
        installer = ("cat <<'EOS'\nmkdir -p \"$HOME/.local/bin\"\nprintf '#!/bin/sh\\nexit 1\\n' > \"$HOME/.local/bin/claude\"\n"
                     "chmod +x \"$HOME/.local/bin/claude\"\nEOS")
        result = self.run_setup("--yes", *SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"curl": installer})
        out = result.stdout
        self.assertEqual(result.returncode, 0, out + result.stderr)
        self.assertTrue((self.home / ".local" / "bin" / "claude").exists(), "the installer's output must have been run")
        self.assertIn("You are not logged in to Claude Code yet", out)
        self.assertIn("This folder is not trusted by Claude Code yet", out)
        self.assertIn("Do it yourself: run  claude  in %s" % self.root, out)       # no terminal here: it only says what to do
        self.assertTrue((self.root / ".env").exists())

    def test_no_installer_without_a_yes(self):
        result = self.run_setup(*SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun"))       # no --yes and no terminal: nothing is run
        self.assertEqual(result.returncode, 1)
        self.assertIn("Claude Code is still missing", result.stdout)
        self.assertFalse((self.home / ".local").exists())

    def test_login_and_trust_are_checked(self):
        fakes = LINUX_PROGRAMS + ("node", "bun")
        self.trusted_and_logged_in()
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=fakes, stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("ok: you are logged in to Claude Code", out)
        self.assertIn("ok: this folder is trusted by Claude Code", out)
        self.assertNotIn("would run: claude", out)

    def test_trust_given_to_a_parent_folder_counts(self):
        self.trusted_and_logged_in(trust_path=self.base)
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("ok: this folder is trusted by Claude Code", out)

    def test_not_trusted_and_not_logged_in(self):
        self.trusted_and_logged_in(trusted=False, logged_in=False)
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("You are not logged in to Claude Code yet", out)
        self.assertIn("This folder is not trusted by Claude Code yet", out)
        self.assertIn("[dry run] would run: claude", out)

    def fake_browser(self, playwright_output):
        (self.root / "node_modules" / "@playwright" / "mcp").mkdir(parents=True)
        (self.root / ".local" / "browsers" / "chromium-1").mkdir(parents=True)
        (self.root / "node_modules" / ".bin").mkdir(parents=True)
        write_stub(self.root / "node_modules" / ".bin" / "playwright", playwright_output)

    def test_missing_chromium_libraries_say_how_many_and_the_command(self):
        self.fake_browser('printf "Missing system dependencies (3):\\n  a\\n  b\\n  c\\n"; exit 1')
        out = self.run_setup("--dry-run", "--yes", "--skip-plugin", "--skip-voice", fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("3 system libraries are missing for Chromium", out)
        self.assertIn('sudo env "PATH=$PATH" ./node_modules/.bin/playwright install-deps chromium', out)

    def test_chromium_libraries_present(self):
        self.fake_browser('echo "All system dependencies are installed."')
        out = self.run_setup("--dry-run", "--yes", "--skip-plugin", "--skip-voice", fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("ok: all the system libraries Chromium needs are installed", out)

    def test_libraries_are_checked_after_the_browser_exists(self):
        out = self.run_setup("--dry-run", "--yes", "--skip-plugin", "--skip-voice", fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("would run: %s/scripts/install-browser.sh" % self.root, out)
        self.assertIn("once the browser is installed, I check the system libraries", out)

    def finish_run(self, extra_fakes=(), stubs=None):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:ABCdefGhI-jkl_MNO\n", encoding="utf-8")
        self.trusted_and_logged_in()
        stubs = dict({"claude": CLAUDE_STUB}, **(stubs or {}))
        return self.run_setup("--dry-run", "--yes", *SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun") + tuple(extra_fakes), stubs=stubs).stdout

    def test_step_8_offers_routines_menu_and_first_start(self):
        out = self.finish_run(extra_fakes=("crontab",))
        self.assertIn("[dry run] would run: %s/deploy/install-cron.sh" % self.root, out)
        self.assertIn("[dry run] would run: %s/scripts/set-telegram-commands.sh" % self.root, out)
        self.assertIn("[dry run] I would offer to start the bot now (scripts/bot.sh)", out)

    def test_dry_run_says_that_yes_does_not_answer_for_you(self):
        out = self.finish_run(extra_fakes=("crontab",))
        self.assertIn("[dry run] I would ask you (even with --yes): Install the automatic routines", out)
        self.assertIn("[dry run] I would ask you (even with --yes): Put the command menu", out)

    CRONTAB_STUB = ('echo "$*" >> "$HOME/crontab.calls"\n'
                    'if [ "$1" = "-l" ]; then cat "$HOME/crontab.written" 2>/dev/null; exit 0; fi\n'
                    'if [ "$1" = "-" ]; then cat > "$HOME/crontab.written"; fi')

    def test_yes_never_installs_the_routines_or_the_menu(self):
        """--yes answers the installation questions, not the ones about what keeps acting by itself: without a person to answer, they are skipped."""
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:ABCdefGhI-jkl_MNO\n", encoding="utf-8")
        self.trusted_and_logged_in()
        result = self.run_setup("--yes", *SKIPS, fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB, "crontab": self.CRONTAB_STUB})
        out = result.stdout
        self.assertEqual(result.returncode, 0, out + result.stderr)
        self.assertIn("skipped: deploy/install-cron.sh", out)
        self.assertIn("skipped: scripts/set-telegram-commands.sh", out)
        self.assertIn("skipped: the first start is  scripts/bot.sh", out)
        calls = (self.home / "crontab.calls")
        self.assertFalse((self.home / "crontab.written").exists(), "nothing was written to the crontab")
        self.assertNotIn("-", calls.read_text(encoding="utf-8").split() if calls.exists() else [])

    def test_a_person_who_answers_yes_gets_the_routines(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:ABCdefGhI-jkl_MNO\n", encoding="utf-8")
        self.trusted_and_logged_in()
        jail = make_jail(self.base, fakes=LINUX_PROGRAMS + ("node", "bun"), stubs={"claude": CLAUDE_STUB, "crontab": self.CRONTAB_STUB}, name="jail-routines")
        env = dict(os.environ, PATH=str(jail), GREGARIO_PATH_EXACT="1", GREGARIO_OS="Linux", HOME=str(self.home))
        env.pop("GREGARIO_ROOT", None)
        code, out = run_in_terminal([str(self.root / "scripts" / "setup.sh"), "--yes", *SKIPS], self.root, env, [
            ("you can remove them later)? [y/N] ", "y\n"),
            ("on Telegram? [y/N] ", "n\n"),
        ])
        self.assertEqual(code, 0, out)
        written = (self.home / "crontab.written").read_text(encoding="utf-8")
        self.assertIn("# gregario-tick", written)
        self.assertIn("# gregario-morning", written)
        self.assertIn("skipped: scripts/set-telegram-commands.sh", out)

    def test_step_8_knows_what_is_already_done(self):
        (self.root / ".local" / "telegram").mkdir(parents=True)
        (self.root / ".local" / "telegram" / "access.json").write_text('{"allowFrom": ["1"]}', encoding="utf-8")
        out = self.finish_run(stubs={"crontab": 'echo "*/5 * * * * something # gregario-tick"'})
        self.assertIn("ok: the automatic routines are already installed", out)
        self.assertIn("ok: the bot is already paired with a Telegram account", out)
        self.assertNotIn("I would offer to start the bot", out)

    def test_step_8_without_crontab(self):
        out = self.finish_run()
        self.assertIn("crontab is missing: install it yourself (sudo apt-get install -y cron)", out)

    def test_the_pause_waits_for_the_sudo_command_and_goes_on(self):
        """In a real terminal the script waits while the owner runs the sudo command in another window, then checks again."""
        fakes = self.without("unzip") + ("node", "bun", "crontab")
        jail = make_jail(self.base, fakes=fakes, stubs={"claude": CLAUDE_STUB}, name="jail-terminal")
        self.trusted_and_logged_in()
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:ABCdefGhI-jkl_MNO\n", encoding="utf-8")
        (self.root / ".local" / "telegram").mkdir(parents=True)
        (self.root / ".local" / "telegram" / "access.json").write_text('{"allowFrom": ["1"]}', encoding="utf-8")
        env = dict(os.environ, PATH=str(jail), GREGARIO_PATH_EXACT="1", GREGARIO_OS="Linux", HOME=str(self.home))
        env.pop("GREGARIO_ROOT", None)

        def owner_runs_sudo():
            write_stub(jail / "unzip")                 # what "sudo apt-get install ... unzip" does, in another window
            return "\n"

        code, out = run_in_terminal([str(self.root / "scripts" / "setup.sh"), *SKIPS], self.root, env, [
            ("Press Enter when it is done", owner_runs_sudo),
            ("[y/N] ", "n\n"),                          # every other question: no
            ("press Enter to skip): ", "\n"),
        ])
        self.assertEqual(code, 0, out)
        self.assertIn("Missing system programs: unzip", out)
        self.assertIn("ok: now the system programs are there", out)
        self.assertIn("Next steps", out)

    def test_the_pause_can_be_skipped(self):
        jail = make_jail(self.base, fakes=self.without("unzip") + ("node", "bun"), stubs={"claude": CLAUDE_STUB}, name="jail-skip")
        env = dict(os.environ, PATH=str(jail), GREGARIO_PATH_EXACT="1", GREGARIO_OS="Linux", HOME=str(self.home))
        env.pop("GREGARIO_ROOT", None)
        code, out = run_in_terminal([str(self.root / "scripts" / "setup.sh"), *SKIPS], self.root, env, [("Press Enter when it is done", "n\n")])
        self.assertEqual(code, 1, out)
        self.assertIn("Still missing: unzip", out)


class TestSetupMac(SetupPlatformBase):
    os_name = "Darwin"
    MAC_PROGRAMS = ("node", "bun", "tmux", "curl", "perl", "git")

    def test_dry_run_offers_launchd_and_the_menu(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=123456:ABCdefGhI-jkl_MNO\n", encoding="utf-8")
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(self.root): {"hasTrustDialogAccepted": True}}}), encoding="utf-8")
        (self.home / ".claude-logged-in").write_text("", encoding="utf-8")
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=self.MAC_PROGRAMS, stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("[dry run] would run: %s/scripts/install-launchd.sh install" % self.root, out)
        self.assertIn("[dry run] would run: %s/scripts/install-launchd.sh install tick" % self.root, out)
        self.assertIn("[dry run] would run: %s/scripts/set-telegram-commands.sh" % self.root, out)
        self.assertIn("[dry run] I would offer to start the bot now", out)

    def test_launchd_already_installed(self):
        agents = self.home / "Library" / "LaunchAgents"
        agents.mkdir(parents=True)
        (agents / "com.gregario.tick.plist").write_text("<plist/>", encoding="utf-8")
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=self.MAC_PROGRAMS, stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("ok: the automatic routines are already installed", out)

    def test_dry_run_installs_claude_code_when_missing(self):
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=self.MAC_PROGRAMS).stdout
        self.assertIn("curl -fsSL https://claude.ai/install.sh | bash", out)

    def test_brew_is_offered_for_missing_programs(self):
        out = self.run_setup("--dry-run", "--yes", *SKIPS, fakes=("tmux", "curl", "perl", "git", "brew"), stubs={"claude": CLAUDE_STUB}).stdout
        self.assertIn("[dry run] would run: brew install node bun tmux gitleaks", out)


class TestSetupOtherSystems(SetupPlatformBase):
    os_name = "FreeBSD"

    def test_unsupported_system(self):
        result = self.run_setup("--yes", fakes=("git", "curl"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unsupported system: FreeBSD", result.stdout)


if __name__ == "__main__":
    unittest.main()
