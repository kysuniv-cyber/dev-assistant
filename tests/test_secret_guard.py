"""Run the hook as Claude Code does: JSON on stdin, verdict on stdout."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent.parent / "scripts" / "secret_guard.py"
AGENT = "dev-assistant:code-reviewer"


class SecretGuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in (".env", ".env.example", "app.py", "config.json"):
            (self.root / name).write_text("DUMMY=1\n", encoding="utf-8")

    def run_guard(self, payload):
        return subprocess.run([sys.executable, "-X", "utf8", str(GUARD)],
                              input=payload, capture_output=True, encoding="utf-8")

    def denied(self, tool, agent=AGENT, **args):
        result = self.run_guard(json.dumps(
            {"tool_name": tool, "tool_input": args, "cwd": str(self.root),
             "agent_type": agent}))
        self.assertEqual(result.returncode, 0, result.stderr)
        if not result.stdout:
            return False
        output = json.loads(result.stdout)["hookSpecificOutput"]
        return output["permissionDecision"] == "deny"

    def test_read_secret(self):
        for name in (".env", ".ENV", ".env.local", ".env::$DATA", ".env.",
                     "server.pem", "credentials.json", "sub/id_rsa"):
            with self.subTest(name=name):
                self.assertTrue(self.denied("Read", file_path=str(self.root / name)))

    def test_read_normal(self):
        for name in ("app.py", "config.json", ".env.example"):
            with self.subTest(name=name):
                self.assertFalse(self.denied("Read", file_path=str(self.root / name)))

    def test_grep_file(self):
        self.assertTrue(self.denied("Grep", pattern="x", path=str(self.root / ".env")))
        self.assertFalse(self.denied("Grep", pattern="x", path=str(self.root / "app.py")))

    def test_grep_directory(self):
        for glob in (None, "*", ".env*", "*.json", "*.local", "*.env",
                     "*.{py,json}", "*.py .env", "*.py,.env", "!*.py"):
            args = {"pattern": "x", "path": str(self.root)}
            if glob:
                args["glob"] = glob
            with self.subTest(glob=glob):
                self.assertTrue(self.denied("Grep", **args))
        for glob in ("*.py", "**/*.py", "src/**/*.{ts,tsx}"):
            with self.subTest(glob=glob):
                self.assertFalse(self.denied("Grep", pattern="x", glob=glob))

    def test_glob_lists_names_only(self):
        self.assertFalse(self.denied("Glob", pattern="**/.env*"))

    def test_bad_input_blocks(self):
        for payload in ("not json",
                        json.dumps({"agent_type": AGENT, "tool_name": "Read", "tool_input": {}})):
            with self.subTest(payload=payload):
                self.assertEqual(self.run_guard(payload).returncode, 2)

    def test_other_callers_are_not_restricted(self):
        for agent in (None, "code-reviewer", "general-purpose"):
            with self.subTest(agent=agent):
                self.assertFalse(self.denied("Read", agent, file_path=str(self.root / ".env")))
                self.assertFalse(self.denied("Grep", agent, pattern="x"))

    def test_link_to_secret(self):
        link = self.root / "notes.txt"
        try:
            os.symlink(self.root / ".env", link)
        except OSError:
            self.skipTest("symlink creation is not permitted")
        self.assertTrue(self.denied("Read", file_path=str(link)))


if __name__ == "__main__":
    unittest.main()
