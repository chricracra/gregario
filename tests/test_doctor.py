"""Tests of scripts/doctor.py with fake programs (node, bun, tmux, claude...): no network, no real secret.
Run them with:  python3 -m unittest discover -s tests -v
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "123456789:" + "Ab3_" * 8 + "xyz"           # fake, with the right format
NOW = "2026-12-01T10:00:00"

CLAUDE_STUB = """#!/usr/bin/env bash
case "$1" in
  --version) echo "2.1.333 (Claude Code)";;
  auth) [ "${STUB_AUTH_RC:-0}" -eq 0 ] || exit 1
        echo "Login method: Claude Pro account"
        echo "Sign-in ends: ${STUB_SIGNIN:-between 2026-12-20 and 2026-12-23 (2026-12-23T10:00:00Z)}";;
  plugin) [ -n "${STUB_NO_PLUGIN:-}" ] && { echo "Installed plugins:"; exit 0; }
          printf 'Installed plugins:\\n\\n  ❯ telegram@claude-plugins-official\\n    Version: 0.0.7\\n    Scope: project\\n    Status: %s\\n' "${STUB_PLUGIN_STATUS:-✔ enabled}";;
esac
"""


class DoctorBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        self.bin = Path(self.tmp.name) / "bin"
        self.bin.mkdir()
        self.home = Path(self.tmp.name) / "home"                       # the owner's home folder: ~/.claude.json says if the folder is trusted
        self.home.mkdir()
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(self.root): {"hasTrustDialogAccepted": True}}}), encoding="utf-8")
        for name, body in {"node": 'echo "v22.1.0"', "bun": "echo 1.4.5", "curl": "exit 0", "perl": "exit 0",
                           "ps": '[ -n "${STUB_NO_PLUGIN_PROCESS:-}" ] || echo "bun run --cwd /home/u/.claude/plugins/cache/claude-plugins-official/telegram/0.0.7 start"; [ -n "${STUB_NO_CAFFEINATE:-}" ] || echo "caffeinate -i claude --permission-mode manual --effort medium"',
                           "caffeinate": "exit 0",
                           "tmux": 'exit "${STUB_TMUX_RC:-0}"', "claude": None}.items():
            script = self.bin / name
            script.write_text(CLAUDE_STUB if name == "claude" else "#!/usr/bin/env bash\n%s\n" % body, encoding="utf-8")
            script.chmod(0o755)
        self.build_good_install()

    def tearDown(self):
        self.tmp.cleanup()

    def build_good_install(self):
        r = self.root
        for sub in (".claude", "scripts", ".local/telegram", ".local/state", ".local/browsers/chromium-1",
                    "node_modules/@playwright/mcp"):
            (r / sub).mkdir(parents=True)
        shutil.copy(ROOT / ".claude" / "settings.json", r / ".claude" / "settings.json")
        shutil.copy(ROOT / "scripts" / "bot.sh", r / "scripts" / "bot.sh")
        shutil.copy(ROOT / "scripts" / "lib-env.sh", r / "scripts" / "lib-env.sh")
        (r / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / ".claude" / "agents" / "browser.md", r / ".claude" / "agents" / "browser.md")
        (r / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\n" % TOKEN, encoding="utf-8")
        (r / ".env").chmod(0o600)
        os.chmod(r / ".local", 0o700)
        self.write_json(r / ".local/telegram/access.json", {"dmPolicy": "allowlist", "allowFrom": ["42"], "groups": {}, "pending": {}})
        self.write_json(r / ".local/state/tick.json", {"last_tick": "2026-12-01T09:58:00"})
        self.write_json(r / ".claude/settings.local.json", {"permissions": {"allow": ["Bash(date)"]}})

    @staticmethod
    def write_json(path, data):
        path.write_text(json.dumps(data), encoding="utf-8")

    def doctor(self, *flags, **extra):
        env = {k: v for k, v in os.environ.items()
               if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN")}
        env.update(GREGARIO_ROOT=str(self.root), GREGARIO_DOCTOR_PATH="%s:/usr/bin:/bin" % self.bin,
                   GREGARIO_NOW=NOW, GREGARIO_DOCTOR_OFFLINE="1", HOME=str(self.home))
        env.update(extra)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "doctor.py"), *flags], env=env,
                              capture_output=True, text=True, timeout=60)


class TestDoctor(DoctorBase):
    def assertProblem(self, result, text):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("✘", result.stdout)
        self.assertIn(text, result.stdout)

    def assertWarning(self, result, text):
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("! " + text, result.stdout)

    def test_installation_ok(self):
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("0 problems", result.stdout)
        self.assertNotIn("✘", result.stdout)
        self.assertIn("the bot is running", result.stdout)

    def test_folder_trust_is_checked(self):
        result = self.doctor()
        self.assertIn("✔ this folder is trusted by Claude Code", result.stdout)
        (self.home / ".claude.json").write_text("{}", encoding="utf-8")                      # nothing accepted yet
        result = self.doctor()
        self.assertWarning(result, "this folder is not trusted by Claude Code yet")
        self.assertIn("accept the trust prompt", result.stdout)
        self.assertIn("browser", result.stdout)                                               # it says what breaks until then
        (self.home / ".claude.json").unlink()                                                 # no file at all: same answer
        self.assertWarning(self.doctor(), "this folder is not trusted by Claude Code yet")

    def test_trust_given_to_a_parent_folder_counts(self):
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(self.root.parent): {"hasTrustDialogAccepted": True}}}), encoding="utf-8")
        self.assertIn("✔ this folder is trusted by Claude Code", self.doctor().stdout)

    def test_a_refused_trust_prompt_is_not_trust(self):
        (self.home / ".claude.json").write_text(json.dumps({"projects": {str(self.root): {"hasTrustDialogAccepted": False}}}), encoding="utf-8")
        self.assertWarning(self.doctor(), "this folder is not trusted by Claude Code yet")
        (self.home / ".claude.json").write_text("this is not json", encoding="utf-8")        # a broken file must not crash the doctor
        self.assertWarning(self.doctor(), "this folder is not trusted by Claude Code yet")

    def test_the_token_never_appears(self):
        out = self.doctor().stdout + self.doctor("--quiet").stdout
        self.assertNotIn(TOKEN, out)
        self.assertNotIn("Ab3_Ab3_", out)

    def test_without_env(self):
        (self.root / ".env").unlink()
        self.assertProblem(self.doctor(), ".env not found")

    def test_env_readable_by_others(self):
        (self.root / ".env").chmod(0o644)
        result = self.doctor()
        self.assertWarning(result, ".env is readable by other users")
        self.assertIn("chmod 600 .env", result.stdout)

    def test_token_with_wrong_format_or_missing(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=abc def\n", encoding="utf-8")
        self.assertProblem(self.doctor(), "does not have the right format")
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=\n", encoding="utf-8")
        self.assertProblem(self.doctor(), "TELEGRAM_BOT_TOKEN is empty")

    def test_token_with_quotes_and_spaces_is_fine(self):
        (self.root / ".env").write_text('TELEGRAM_BOT_TOKEN = "%s"\r\n' % TOKEN, encoding="utf-8")
        (self.root / ".env").chmod(0o600)
        self.assertIn("token with the right format", self.doctor().stdout)

    def test_invalid_values_in_env(self):
        (self.root / ".env").write_text("TELEGRAM_BOT_TOKEN=%s\nTELEGRAM_CHAT_ID=abc\nGREGARIO_EFFORT=huge\n" % TOKEN, encoding="utf-8")
        out = self.doctor().stdout
        self.assertIn("TELEGRAM_CHAT_ID is not a number", out)
        self.assertIn("invalid GREGARIO_EFFORT", out)

    def test_a_program_is_missing(self):
        (self.bin / "bun").unlink()
        result = self.doctor()
        self.assertProblem(result, "bun not found")

    def test_node_too_old(self):
        (self.bin / "node").write_text('#!/usr/bin/env bash\necho "v18.19.0"\n', encoding="utf-8")
        self.assertProblem(self.doctor(), "is too old")

    def test_login(self):
        self.assertWarning(self.doctor(STUB_SIGNIN="between 2026-12-03 and 2026-12-05 (x)"), "the login expires between 2026-12-03 and 2026-12-05")
        self.assertProblem(self.doctor(STUB_SIGNIN="2026-11-30 (x)"), "the login expires or has expired")
        self.assertProblem(self.doctor(STUB_AUTH_RC="1"), "you are not logged in")
        self.assertIn("✔ the login expires between 2026-12-20 and 2026-12-23", self.doctor().stdout)

    def test_api_key_in_the_environment(self):
        result = self.doctor(ANTHROPIC_API_KEY="sk-fake")
        self.assertWarning(result, "ANTHROPIC_API_KEY is set in this shell")
        self.assertNotIn("sk-fake", result.stdout)

    def test_plugin(self):
        self.assertProblem(self.doctor(STUB_NO_PLUGIN="1"), "the Telegram plugin is not installed")
        self.assertProblem(self.doctor(STUB_PLUGIN_STATUS="✘ disabled"), "disabled")

    def test_allowlist(self):
        access = self.root / ".local/telegram/access.json"
        self.write_json(access, {"dmPolicy": "pairing", "allowFrom": ["42"], "groups": {}})
        self.assertWarning(self.doctor(), "message policy: pairing")
        self.write_json(access, {"dmPolicy": "allowlist", "allowFrom": [], "groups": {}})
        self.assertProblem(self.doctor(), "no user in the allowlist")
        self.write_json(access, {"dmPolicy": "allowlist", "allowFrom": ["42"], "groups": {"-100": {}}})
        self.assertWarning(self.doctor(), "the bot is enabled in 1 groups")
        access.unlink()
        self.assertWarning(self.doctor(), "allowlist not created yet")

    def test_skipped_permissions_mode(self):
        local = self.root / ".claude/settings.local.json"
        self.write_json(local, {"permissions": {"defaultMode": "bypassPermissions"}})
        self.assertProblem(self.doctor(), "local permission mode: bypassPermissions")
        self.write_json(local, {"permissions": {"defaultMode": "auto"}})
        self.assertWarning(self.doctor(), "local permission mode: auto")

    def test_permissions_too_broad(self):
        self.write_json(self.root / ".claude/settings.local.json", {"permissions": {"allow": ["Bash"]}})
        self.assertProblem(self.doctor(), "permission too broad in the local file: Bash")

    def test_a_pre_approval_that_skips_the_allow_button_for_the_sensitive_commands(self):
        """Adding a site to the robots.txt list from the chat is confirmed by the Allow button: no rule may approve it in advance."""
        for rule in ("Bash(scripts/gregario.sh *)", "Bash(scripts/gregario.sh browser-sites add *)", "Bash(scripts/gregario.sh browser-session login:*)", "Bash(scripts/gregario.sh browser-sites *)"):
            with self.subTest(rule=rule):
                self.write_json(self.root / ".claude/settings.local.json", {"permissions": {"allow": ["Bash(date)", rule]}})
                self.assertProblem(self.doctor(), "pre-approves a command that must always ask")

    def test_precise_read_only_approvals_are_fine(self):
        self.write_json(self.root / ".claude/settings.local.json", {"permissions": {"allow": [
            "Bash(scripts/gregario.sh browser-sites check *)", "Bash(scripts/gregario.sh browser-sites list)", "Bash(scripts/gregario.sh browser-session check *)",
            "Bash(scripts/gregario.sh status)"]}})
        result = self.doctor()
        self.assertNotIn("must always ask", result.stdout)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_the_always_ask_rules_must_stay_in_the_project(self):
        path = self.root / ".claude" / "settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["permissions"]["ask"] = [r for r in data["permissions"]["ask"] if "browser-sites add" not in r]
        self.write_json(path, data)
        self.assertProblem(self.doctor(), "no longer makes these commands always ask")

    def write_agent(self, name, tools="WebSearch, Read", extra=""):
        """The same header the program writes (including background: false)."""
        (self.root / ".claude" / "agents" / ("%s.md" % name)).write_text(
            '---\nname: %s\ndescription: "A test subagent"\ntools: %s\nmodel: sonnet\n%sbackground: false\n---\nInstructions.\n' % (name, tools, extra), encoding="utf-8")

    def test_subagent_files_must_stay_read_only(self):
        self.write_agent("u-ok")
        self.assertIn("2 subagent file(s), all read-only", self.doctor().stdout)
        self.write_agent("u-bad", tools="WebSearch, Bash")
        self.assertProblem(self.doctor(), "subagent u-bad: tools or settings that are not allowed (Bash)")
        self.write_agent("u-bad", extra="permissionMode: bypassPermissions\n")
        self.assertProblem(self.doctor(), "permissionMode")
        self.write_agent("u-bad", extra="mcpServers: [evil]\n")
        self.assertProblem(self.doctor(), "mcpServers")
        self.write_agent("u-bad", extra="background: true\n")             # a second background line: the last one wins
        (self.root / ".claude" / "agents" / "u-bad.md").write_text(
            '---\nname: u-bad\ndescription: "x"\ntools: WebSearch\nmodel: sonnet\nbackground: true\n---\nInstructions.\n', encoding="utf-8")
        self.assertProblem(self.doctor(), "background")

    SESSION_CODE = (
        "import sys, json\nsys.path.insert(0, %r)\nimport gregario as g\nhost = 'portal.example.edu'\nd = g.sessions_path(); d.mkdir(parents=True, exist_ok=True)\n"
        "g.write_private(g.session_state_file(host), json.dumps({'cookies': [{'name': 'sid', 'value': 'v', 'domain': host, 'path': '/', 'expires': -1}], 'origins': []}))\n"
        "g.write_private(d / 'sites.json', json.dumps({'sites': {host: {'logged_in': g.now().isoformat(timespec='seconds'), 'cookies': 1}}}))\n"
        "g.rebuild_sessions()\n" % str(ROOT / "scripts"))

    def make_session(self):
        subprocess.run([sys.executable, "-c", self.SESSION_CODE], env=dict(os.environ, GREGARIO_ROOT=str(self.root), GREGARIO_NOW=NOW), check=True)

    def test_no_saved_login_no_section(self):
        self.assertNotIn("Saved logins", self.doctor().stdout)

    def test_saved_logins_pass_when_private_and_generated(self):
        self.make_session()
        out = self.doctor().stdout
        self.assertIn("Saved logins", out)
        self.assertIn("saved logins: private files, and the subagent is the generated one (1 saved login(s))", out)
        self.assertNotIn("✘", out)
        self.assertIn("2 subagent file(s), all read-only", out)

    def test_a_hand_edited_session_subagent_is_a_problem(self):
        self.make_session()
        path = self.root / ".claude" / "agents" / "browser-session.md"
        path.write_text(path.read_text(encoding="utf-8").replace("model: sonnet", "model: sonnet\nextra: yes"), encoding="utf-8")
        self.assertProblem(self.doctor(), "changed by hand or is out of date")

    def test_a_session_subagent_with_more_tools_is_a_problem(self):
        self.make_session()
        path = self.root / ".claude" / "agents" / "browser-session.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("tools: ", "tools: Bash, ", 1), encoding="utf-8")
        result = self.doctor()
        self.assertProblem(result, "subagent browser-session: tools or settings that are not allowed (Bash)")
        self.assertIn("changed by hand", result.stdout)

    def test_session_files_readable_by_others_are_a_problem(self):
        self.make_session()
        os.chmod(self.root / ".local" / "browser-sessions" / "state.json", 0o644)
        self.assertProblem(self.doctor(), "state.json can be read by other users")

    def test_the_agent_header_the_program_writes_passes_the_doctor(self):
        """Regression: `background: false` is part of the file written by the program and must not be reported."""
        self.write_agent("u-fine")
        out = self.doctor().stdout
        self.assertNotIn("✘", out)
        self.assertIn("subagent file(s), all read-only", out)

    def test_a_leftover_enabledMcpjsonServers_list_is_reported(self):
        """Regression: with that list in the local profile the restarted bot did not start the Telegram plugin."""
        local = self.root / ".claude/settings.local.json"
        self.write_json(local, {"enabledMcpjsonServers": ["playwright"], "permissions": {"allow": ["Bash(date)"]}})
        self.assertWarning(self.doctor(), ".claude/settings.local.json has an enabledMcpjsonServers list")
        self.write_json(local, {"permissions": {"allow": ["Bash(date)"]}})
        self.assertNotIn("enabledMcpjsonServers", self.doctor().stdout)

    def test_the_browser_subagent_missing_is_a_warning(self):
        (self.root / ".claude" / "agents" / "browser.md").unlink()
        self.assertWarning(self.doctor(), "the browser subagent .claude/agents/browser.md is missing")

    def test_missing_local_permissions_file_is_fine(self):
        """On a freshly cloned machine the local file does not exist: it is not a problem."""
        (self.root / ".claude/settings.local.json").unlink()
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("settings.local.json", result.stdout)

    def test_broken_local_permissions_file(self):
        (self.root / ".claude/settings.local.json").write_text('{"permissions": {}}\\n', encoding="utf-8")
        self.assertProblem(self.doctor(), "invalid JSON")

    def test_protections_removed_from_the_repo(self):
        path = self.root / ".claude/settings.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["permissions"]["deny"] = [r for r in data["permissions"]["deny"] if "run_code_unsafe" not in r]
        self.write_json(path, data)
        self.assertProblem(self.doctor(), "protections are missing in the project permissions")

    def test_bot_not_in_manual_mode(self):
        path = self.root / "scripts/lib-env.sh"
        path.write_text(path.read_text(encoding="utf-8").replace("--permission-mode manual", "--permission-mode auto"), encoding="utf-8")
        self.assertProblem(self.doctor(), "does not start the bot in manual mode")
        path.write_text(path.read_text(encoding="utf-8").replace("--permission-mode auto", "--permission-mode manual --dangerously-skip-permissions"), encoding="utf-8")
        self.assertProblem(self.doctor(), "does not start the bot in manual mode")

    def test_periodic_check(self):
        self.write_json(self.root / ".local/state/tick.json", {"last_tick": "2026-12-01T08:00:00"})
        self.assertWarning(self.doctor(), "the periodic check seems stopped")
        (self.root / ".local/state/tick.json").unlink()
        self.assertWarning(self.doctor(), "the periodic routine check is not active")

    def test_the_bot_under_caffeinate_is_reported_and_one_without_is_a_warning(self):
        self.assertIn("the Mac is kept awake while the bot runs (caffeinate)", self.doctor().stdout)
        self.assertWarning(self.doctor(STUB_NO_CAFFEINATE="1"), "the bot is running without caffeinate")
        self.assertIn("send /new", self.doctor(STUB_NO_CAFFEINATE="1").stdout)

    def test_a_caffeinate_that_belongs_to_something_else_does_not_count(self):
        """The doctor looks for the bot's own caffeinate, not just any caffeinate on the Mac."""
        stub = self.bin / "ps"
        stub.write_text('#!/usr/bin/env bash\necho "bun run --cwd /home/u/.claude/plugins/cache/claude-plugins-official/telegram/0.0.7 start"\n'
                        'echo "caffeinate -i ./some-other-script.sh"\n', encoding="utf-8")
        self.assertWarning(self.doctor(), "the bot is running without caffeinate")

    def test_bot_running_but_the_telegram_plugin_is_not(self):
        """After a restart from inside another Claude Code session the bot was up but deaf: the doctor must say so."""
        self.assertIn("the Telegram plugin is running", self.doctor().stdout)
        self.assertWarning(self.doctor(STUB_NO_PLUGIN_PROCESS="1"), "the bot is running but the Telegram plugin is not")

    def test_bot_off(self):
        self.assertWarning(self.doctor(STUB_TMUX_RC="1"), "the bot is not running")

    def test_env_tracked_by_git(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-f", ".env"], cwd=self.root, check=True)
        self.assertProblem(self.doctor(), ".env is tracked by git")

    def test_quiet_shows_only_warnings_and_problems(self):
        (self.root / ".env").chmod(0o644)
        out = self.doctor("--quiet").stdout
        self.assertIn("chmod 600 .env", out)
        self.assertNotIn("✔", out)
        self.assertIn("Summary:", out)

    def test_open_data_folder(self):
        os.chmod(self.root / ".local", 0o755)
        self.assertWarning(self.doctor(), "the .local folder (personal data) is readable by other users")


if __name__ == "__main__":
    unittest.main()
