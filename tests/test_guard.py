"""Skeleton tests. These do not depend on the logic in rules.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(ROOT))
import common
import guard
import rules

HOME = "c:/users/tester"


class TestCommon(unittest.TestCase):
    def test_normalize(self):
        cases = {
            "C:\\Users\\Tester\\a.py": "c:/users/tester/a.py",
            "/c/Users/tester": "c:/users/tester",
            "~/.ssh/id_rsa": HOME + "/.ssh/id_rsa",
            "sub/../a.py": "c:/proj/a.py",
        }
        for given, expected in cases.items():
            self.assertEqual(expected, common.normalize_path(given, "c:/proj", HOME))

    def test_project_config_only_adds(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".claude").mkdir()
            (Path(tmp) / ".claude" / "safety-guard.json").write_text(
                json.dumps({"secret_patterns": ["*.key"], "secret_exempt": ["*"]}))
            config = common.load_config(HOME, tmp)
        self.assertIn("*.key", config["secret_patterns"])
        self.assertIn(".env", config["secret_patterns"])
        self.assertNotIn("*", config["secret_exempt"])

    def test_mask(self):
        masked = common.mask("API_KEY=abc123 curl -H 'Authorization: Bearer xyz.789'")
        self.assertNotIn("abc123", masked)
        self.assertNotIn("xyz.789", masked)


class TestGuard(unittest.TestCase):
    def test_deny_wins(self):
        data = {"tool_name": "Write", "cwd": "c:/proj", "tool_input": {"file_path": "a"}}
        config = common.load_config(HOME, "c:/proj")
        with mock.patch.object(rules, "check_file", return_value=rules.ask("a")), \
             mock.patch.object(rules, "check_scope", return_value=rules.deny("d")):
            self.assertEqual("deny", guard.evaluate(data, config, "c:/proj")[0])

    def run_guard(self, stdin):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "USERPROFILE": tmp, "CLAUDE_PROJECT_DIR": tmp}
            return subprocess.run(
                [sys.executable, "-X", "utf8", str(ROOT / "guard.py")],
                input=stdin, env=env, capture_output=True, text=True, encoding="utf-8")

    def test_bad_input_blocks(self):
        self.assertEqual(2, self.run_guard("not json").returncode)

    def test_normal_call_is_silent(self):
        result = self.run_guard(json.dumps(
            {"tool_name": "Bash", "cwd": "c:/proj", "tool_input": {"command": "ls"}}))
        self.assertEqual((0, ""), (result.returncode, result.stdout))


if __name__ == "__main__":
    unittest.main()
