"""Tests of scripts/prepublish-check.sh on temporary repositories (no network, no gitleaks, no nested tests).
Run them with:  python3 -m unittest discover -s tests -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERSON = "Jane Doe"                                  # fake "global" identity
PERSON_MAIL = "jane.doe@private-mail.test"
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
        self.write("README.md", "# Test\n\n## Warnings\nExperimental software.\n\n## Responsible use and terms\nRead the terms.\n\n## License\nMIT\n")
        for name in ("LICENSE", "SECURITY.md", "CONTRIBUTING.md", "THIRD_PARTY.md"):
            self.write(name, "content of %s\n" % name)
        self.write(".env.example", "# example\nTOKEN=\n")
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
        """Saves everything git does not ignore; `force` adds ignored files by hand (to simulate a mistake)."""
        for path in force:
            self.git("add", "-f", path, env=env)
        self.git("add", "-A", ".", env=env)                      # scripts/ and .local/ are in the test repository's .gitignore
        self.git("commit", "-q", "--allow-empty", "-m", message, env=env)

    def check(self, *flags):
        return subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--skip-tests", "--skip-gitleaks", *flags],
                              cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=120)


class TestPrepublish(PrepublishBase):
    def assertFails(self, result, text):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("✘", result.stdout)
        self.assertIn(text, result.stdout)
        self.assertNotIn(PERSON, result.stdout)                  # the personal value is never printed
        self.assertNotIn(PERSON_MAIL, result.stdout)

    def test_clean_repository(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 problems", result.stdout)
        self.assertNotIn("✘", result.stdout)
        self.assertIn("checked", result.stdout)
        self.assertIn("name in git (global)", result.stdout)

    def test_tracked_env(self):
        self.write(".env", "TOKEN=secret\n")
        self.commit("mistake", force=[".env"])
        self.assertFails(self.check(), "tracked by git: .env")

    def test_tracked_local_data(self):
        self.write(".local/data.txt", "x\n")
        self.write(".claude/settings.local.json", "{}\n")
        self.commit("mistake", force=[".local/data.txt"])
        out = self.check().stdout
        self.assertIn("tracked by git: .local/data.txt", out)
        self.assertIn("tracked by git: .claude/settings.local.json", out)

    def test_tracked_session_subagent(self):
        self.write(".claude/agents/browser-session.md", "generated for one person\n")
        self.commit("mistake", force=[".claude/agents/browser-session.md"])
        self.assertFails(self.check(), "tracked by git: .claude/agents/browser-session.md")

    def test_real_name_in_a_file(self):
        self.write("docs.md", "Written by %s for friends\n" % PERSON)
        self.commit("adds docs")
        result = self.check()
        self.assertFails(result, "name in git (global): found in 1 files")
        self.assertIn("in 1 history commits", result.stdout)

    def test_data_only_in_the_history(self):
        self.write("docs.md", "Written by %s\n" % PERSON)
        self.commit("adds")
        (self.repo / "docs.md").unlink()
        self.commit("removes")
        result = self.check()
        self.assertFails(result, "found in 0 files, in 2 history commits")
        self.assertIn("git filter-repo", result.stdout)

    def test_personal_entry_of_the_user(self):
        (self.repo / ".local").mkdir(exist_ok=True)
        (self.repo / ".local" / "personal-patterns.txt").write_text("# my entries\ncity: Springfield\nSecretNeighborhood\n", encoding="utf-8")
        self.write("note.md", "I live in Springfield, in SecretNeighborhood, for years\n")
        self.commit("note")
        result = self.check()
        self.assertFails(result, "your entry (city): found in 1 files")
        self.assertNotIn("Springfield", result.stdout)
        self.assertNotIn("SecretNeighborhood", result.stdout)
        self.assertIn("your entry n.2", result.stdout)

    def test_entry_with_special_characters_and_word_boundaries(self):
        (self.repo / ".local").mkdir(exist_ok=True)
        (self.repo / ".local" / "personal-patterns.txt").write_text("name: pino\n", encoding="utf-8")
        self.write("a.md", "the pinocchio project is public\n")      # "pino" inside another word is NOT a match
        self.commit("a")
        self.assertEqual(self.check().returncode, 0)
        self.write("b.md", "write me: pino.\n")                          # whole word: it is a match
        self.commit("b")
        self.assertFails(self.check(), "your entry (name): found in 1 files")

    def test_personal_data_in_a_commit_message(self):
        self.commit("Adds the notes of %s" % PERSON)
        result = self.check()
        self.assertFails(result, "found in 0 files, in 0 history commits and in 1 commit messages")
        self.assertIn("git filter-repo", result.stdout)

    def test_author_with_non_anonymous_email(self):
        env = dict(self.env, GIT_AUTHOR_EMAIL="vera@my-home.test", GIT_COMMITTER_EMAIL="vera@my-home.test")
        self.write("x.txt", "x\n")
        self.commit("with a real email", env=env)
        self.assertFails(self.check(), "non-anonymous email addresses among the commit authors")

    def test_real_name_as_author(self):
        env = dict(self.env, GIT_AUTHOR_NAME=PERSON, GIT_COMMITTER_NAME=PERSON)
        self.write("x.txt", "x\n")
        self.commit("with a real name", env=env)
        self.assertFails(self.check(), "appears as the author")

    def test_missing_required_files(self):
        self.git("rm", "-q", "SECURITY.md", "CONTRIBUTING.md")
        self.commit("removes")
        out = self.check().stdout
        self.assertIn("✘ missing SECURITY.md", out)
        self.assertIn("✘ missing CONTRIBUTING.md", out)

    def test_env_example_with_values(self):
        self.write(".env.example", "TOKEN=123456\n")
        self.commit("value")
        self.assertFails(self.check(), ".env.example contains values")

    def test_token_with_telegram_format(self):
        self.write("note.md", "token: %s\n" % ("123456789" + ":" + "A" * 35))
        self.commit("mistake")
        self.assertFails(self.check(), "format of a Telegram token")

    def test_warnings_that_do_not_block(self):
        self.write("contacts.md", "write to someone@real-company.org\npath /Users/mario/projects/x\n")
        (self.repo / "big.bin").write_bytes(b"0" * (1024 * 1024 + 10))
        self.commit("warnings")
        (self.repo / "local.txt").write_text("not saved", encoding="utf-8")        # unsaved change
        self.git("add", "local.txt")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("! email addresses in the files", result.stdout)
        self.assertIn("! personal paths in the files", result.stdout)
        self.assertIn("! files above 1 MB", result.stdout)
        self.assertIn("! there are unsaved changes", result.stdout)

    def test_readme_without_the_terms_section(self):
        self.write("README.md", "# Test\n\n## Warnings\nExperimental software.\n")
        self.commit("removes the section")
        self.assertFails(self.check(), "no \"Responsible use and terms\" section")

    def test_ci_actions_not_pinned(self):
        self.write(".github/workflows/ci.yml", "jobs:\n  t:\n    steps:\n      - uses: actions/checkout@%s\n      - uses: other/action@v3\n" % PIN)
        self.commit("not pinned")
        self.assertIn("! the CI has actions not pinned", self.check().stdout)

    def test_big_readme_is_always_recognised(self):
        # `git show README | grep -q` under pipefail failed at random for a README bigger than the pipe buffer:
        # the keywords are at the top and the rest of the file is still being written when grep exits
        filler = "A long paragraph of text that only fills the file up.\n" * 5000          # about 270 KB
        self.write("README.md", "# Test\n\n## Warnings\nExperimental software.\n\n## Responsible use and terms\nRead the terms.\n\n" + filler)
        self.commit("big readme")
        for _ in range(4):                                # the old code failed on the first try; each run takes a few seconds
            out = self.check().stdout
            self.assertIn("✔ the README has the warnings", out)
            self.assertIn("✔ the README has the responsible use and terms section", out)
            self.assertNotIn("✘", out)

    def run_with_tests(self, run_sh):
        """Runs the check WITH the tests step, using a fake tests/run.sh; the temporary folder is also TMPDIR."""
        tests_dir = self.repo / "tests"
        tests_dir.mkdir(exist_ok=True)
        script = tests_dir / "run.sh"
        script.write_text(run_sh, encoding="utf-8")
        script.chmod(0o755)
        env = dict(self.env, TMPDIR=self.tmp.name)
        return subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--skip-gitleaks"],
                              cwd=self.repo, env=env, capture_output=True, text=True, timeout=120)

    def leftover_logs(self):
        return list(Path(self.tmp.name).glob("gregario-tests.*"))

    def test_failing_tests_leave_their_output(self):
        result = self.run_with_tests("#!/usr/bin/env bash\necho 'FAIL: test_something (tests.test_x)'\necho 'AssertionError: 1 != 2'\nexit 1\n")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("✘ the tests do not pass", result.stdout)
        self.assertIn("FAIL: test_something", result.stdout)                  # the cause is shown, not hidden
        logs = self.leftover_logs()
        self.assertEqual(len(logs), 1)                                          # and the full output is kept
        self.assertIn("AssertionError: 1 != 2", logs[0].read_text(encoding="utf-8"))
        self.assertIn(str(logs[0]), result.stdout)

    def test_passing_tests_leave_nothing_behind(self):
        result = self.run_with_tests("#!/usr/bin/env bash\necho fine\nexit 0\n")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("✔ syntax, shellcheck and tests pass", result.stdout)
        self.assertEqual(self.leftover_logs(), [])

    def test_unknown_option_and_help(self):
        bad = subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--what"], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        good = subprocess.run([str(self.repo / "scripts" / "prepublish-check.sh"), "--help"], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(good.returncode, 0)
        self.assertIn("never prints the value", good.stdout)

    def test_final_manual_reminder(self):
        out = self.check().stdout
        self.assertIn("Anthropic's", out)
        self.assertIn("two-step verification", out)
        self.assertIn("--visibility public", out)


if __name__ == "__main__":
    unittest.main()
