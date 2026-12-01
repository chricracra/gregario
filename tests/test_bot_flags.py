"""Tests of the bot's start flags (scripts/lib-env.sh) and of the context measurement tool (scripts/measure-context.py).
No real claude, no network. Run them with:  python3 -m unittest discover -s tests -v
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


class TestBotFlags(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))

    def tearDown(self):
        self.tmp.cleanup()

    def flags(self, env_text=None):
        if env_text is not None:
            (self.root / ".env").write_text(env_text, encoding="utf-8")
        script = 'source scripts/lib-env.sh; build_bot_flags || exit 3; printf "%s\\n" "${BOT_FLAGS[@]}"; echo "AUTOMEM=${CLAUDE_CODE_DISABLE_AUTO_MEMORY:-}"'
        env = dict(os.environ, GREGARIO_PATH_EXACT="1")
        for var in ("CLAUDE_CODE_DISABLE_AUTO_MEMORY",):
            env.pop(var, None)
        result = subprocess.run(["bash", "-c", script], cwd=self.root, env=env, capture_output=True, text=True, timeout=30)
        return result.returncode, result.stdout.splitlines(), result.stderr

    def test_defaults(self):
        rc, lines, _ = self.flags()
        self.assertEqual(rc, 0)
        self.assertEqual(lines[lines.index("--permission-mode") + 1], "manual")
        self.assertEqual(lines[lines.index("--effort") + 1], "medium")
        self.assertEqual(lines[lines.index("--model") + 1], "sonnet")
        self.assertEqual(lines[lines.index("--setting-sources") + 1], "project,local")
        settings = json.loads(lines[lines.index("--settings") + 1])
        self.assertTrue(settings["disableBundledSkills"])
        self.assertEqual(set(settings["hooks"]), {"UserPromptSubmit", "Stop"})
        for event, action in (("UserPromptSubmit", "prompt"), ("Stop", "stop")):
            hook = settings["hooks"][event][0]["hooks"][0]
            self.assertEqual(hook["command"], "${CLAUDE_PROJECT_DIR}/scripts/gregario.sh")
            self.assertEqual(hook["args"], ["activity", action])
        self.assertIn("AUTOMEM=1", lines)                       # no automatic memory: it would bypass the Allow button

    def test_unneeded_tools_are_denied_but_the_useful_ones_stay(self):
        _, lines, _ = self.flags()
        denied = set(lines[lines.index("--disallowedTools") + 1].split(","))
        for needed in ("Bash", "Read", "Edit", "Write", "Task", "Skill", "ToolSearch", "WebSearch", "WebFetch", "Glob", "Grep"):
            self.assertNotIn(needed, denied)
        for unneeded in ("CronCreate", "SendMessage", "PushNotification", "RemoteTrigger", "NotebookEdit"):
            self.assertIn(unneeded, denied)

    def test_never_skips_permissions(self):
        for env_text in ("", "GREGARIO_SETTINGS_SOURCES=all\n", "GREGARIO_MODEL=haiku\nGREGARIO_EFFORT=high\n"):
            with self.subTest(env=env_text):
                _, lines, _ = self.flags(env_text)
                text = " ".join(lines)
                self.assertNotIn("dangerously", text)
                self.assertNotIn("bypass", text)
                self.assertNotIn("auto ", text + " ")
                self.assertEqual(lines[lines.index("--permission-mode") + 1], "manual")

    def test_overrides_from_env(self):
        _, lines, _ = self.flags("GREGARIO_MODEL=haiku\nGREGARIO_EFFORT=high\nGREGARIO_SETTINGS_SOURCES=project\n")
        self.assertEqual(lines[lines.index("--model") + 1], "haiku")
        self.assertEqual(lines[lines.index("--effort") + 1], "high")
        self.assertEqual(lines[lines.index("--setting-sources") + 1], "project")

    def test_all_gives_back_the_old_behavior(self):
        _, lines, _ = self.flags("GREGARIO_SETTINGS_SOURCES=all\n")
        self.assertNotIn("--setting-sources", lines)
        settings = json.loads(lines[lines.index("--settings") + 1])
        self.assertNotIn("disableBundledSkills", settings)           # the hooks stay: the reset needs them
        self.assertIn("hooks", settings)

    def test_invalid_values_are_refused(self):
        for env_text, message in (("GREGARIO_EFFORT=enormous\n", "Invalid GREGARIO_EFFORT"), ("GREGARIO_MODEL=x; rm -rf /\n", "Invalid GREGARIO_MODEL"),
                                  ("GREGARIO_SETTINGS_SOURCES=home\n", "Invalid GREGARIO_SETTINGS_SOURCES")):
            with self.subTest(env=env_text):
                rc, _, err = self.flags(env_text)
                self.assertEqual(rc, 3)
                self.assertIn(message, err)


class TestOnboardingNote(unittest.TestCase):
    """ensure_local_dirs writes the first-start note only while there is nothing to remember it by."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))

    def tearDown(self):
        self.tmp.cleanup()

    def ensure(self):
        subprocess.run(["bash", "-c", "source scripts/lib-env.sh; ROOT=%s ensure_local_dirs" % self.root], cwd=self.root,
                       env=dict(os.environ, GREGARIO_PATH_EXACT="1"), capture_output=True, text=True, timeout=30, check=True)
        return self.root / ".local" / "onboarding.md"

    def test_first_start_writes_the_note(self):
        note = self.ensure()
        text = note.read_text(encoding="utf-8")
        self.assertIn("First start", text)
        self.assertIn("3 or 4 short questions", text)
        self.assertIn("scripts/gregario.sh agent onboarding done", text)
        self.assertIn("gregario-agents", text)

    def test_not_again_once_done(self):
        (self.root / ".local" / "state").mkdir(parents=True)
        (self.root / ".local" / "state" / "onboarding-done").write_text("x", encoding="utf-8")
        self.assertFalse(self.ensure().exists())

    def test_not_when_the_owner_already_has_a_subagent(self):
        (self.root / ".claude" / "agents").mkdir(parents=True)
        (self.root / ".claude" / "agents" / "u-research.md").write_text("x", encoding="utf-8")
        self.assertFalse(self.ensure().exists())

    def test_an_existing_note_is_left_alone(self):
        note = self.ensure()
        note.write_text("my edit\n", encoding="utf-8")
        self.assertEqual(self.ensure().read_text(encoding="utf-8"), "my edit\n")


STREAM_STUB = r'''#!/usr/bin/env bash
# fake claude for the measurement tool: STUB_MODE=ok | flaky (the connector is missing on every other run)
state="$STUB_STATE"; n=$(( $(cat "$state" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$state"
if [ "$1" = "-p" ] && [ "$2" = "/context" ]; then
  printf '| System prompt | 2.7k | 0.3%% |\n| Memory files | 3k | 0.3%% |\n| Skills | 345 | 0.0%% |\n| Free space | 900k | 90%% |\n'; exit 0
fi
status=connected; total=18000
if [ "${STUB_MODE:-ok}" = "flaky" ] && [ $((n % 2)) -eq 0 ]; then status=failed; total=15000; fi
echo '{"type":"system","subtype":"init","model":"fake-model","tools":["a","b"],"skills":["s"],"agents":["x"],"mcp_servers":[{"name":"playwright","status":"connected"},{"name":"claude.ai Notion","status":"'$status'"}]}'
echo '{"type":"result","total_cost_usd":0.01,"usage":{"input_tokens":2,"cache_creation_input_tokens":'$((total-2000))',"cache_read_input_tokens":1998,"output_tokens":4}}'
'''


class TestMeasure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stub = Path(self.tmp.name) / "claude"
        self.stub.write_text(STREAM_STUB, encoding="utf-8")
        self.stub.chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def measure(self, mode, *extra):
        env = dict(os.environ, CLAUDE_BIN=str(self.stub), STUB_STATE=str(Path(self.tmp.name) / "n"), STUB_MODE=mode)
        result = subprocess.run([sys.executable, str(ROOT / "scripts" / "measure-context.py"), "--json", *extra, "--", "--effort", "low"],
                                env=env, capture_output=True, text=True, timeout=60)
        return json.loads(result.stdout)

    def test_median_of_valid_runs(self):
        data = self.measure("ok", "--runs", "3")
        self.assertEqual(data["median"], 18000)
        self.assertEqual(data["valid_runs"], 3)
        self.assertEqual(data["discarded"], [])
        self.assertEqual(data["connected_servers"], ["claude.ai Notion", "playwright"])
        self.assertTrue(any("Memory files" in row for row in data["context_rows"]))
        self.assertFalse(any("Free space" in row for row in data["context_rows"]))

    def test_runs_without_a_connector_are_discarded_and_retried(self):
        data = self.measure("flaky", "--runs", "2", "--no-report")
        self.assertEqual(data["median"], 18000)                 # the 15000 runs (connector missing) do not count
        self.assertEqual(data["valid_runs"], 2)
        self.assertIn(15000, data["discarded"])


if __name__ == "__main__":
    unittest.main()
