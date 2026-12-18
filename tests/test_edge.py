"""False positives, awkward spellings, path normalization and error handling."""
import json
import tempfile
import unittest
from pathlib import Path

from test_guard import TestGuard  # also puts the package folder on sys.path
from test_rules import CONFIG, HOME, PROJECT, Base
import common
import guard
import rules


class TestFalsePositives(Base):
    def test_allow(self):
        self.assertVerdicts(None, [
            'git commit -m "docs: explain rm -rf / and diskpart"',
            'echo "a; rm -rf ~"',
            "git commit -m 'fix format D: handling'",
            'grep -rn ".env" src', 'rg "\\.env" .', 'grep -e .env README.md',
            'Select-String -Pattern ".env" -Path app.py',
            "git clean -n -f", "git clean -nfd", "git log --format=%H",
            "git checkout -f main", "Remove-Item -Force a.txt", "rm -f a.txt",
            "npm run format", "ls /c/Users/tester", "echo hi > out.txt",
            "python app.py 2>&1 | tee run.log", "cat README.md > /dev/null", "",
        ], lambda c: rules.check_command(c, CONFIG))


class TestEvasiveSpellings(Base):
    def check(self, expected, *commands):
        self.assertVerdicts(expected, commands, lambda c: rules.check_command(c, CONFIG))

    def test_deny(self):
        self.check("deny",
                   "sudo rm -rf /", "rm -rf /*", "rm -rf ~/*", 'rm -rf "$HOME"',
                   "rm -rf ${HOME}/", "rm -rf /c/Users", "rm --recursive --force /",
                   "ls\nrm -rf ~", "ls;rm -rf ~", "(rm -rf ~)", "true & rm -rf ~",
                   'bash -c "rm -rf ~"', 'powershell -Command "Remove-Item -Recurse C:\\"',
                   "cmd /c rd /s /q C:\\", "rm -r -fo C:\\",
                   "Remove-Item -Rec -Force $env:USERPROFILE",
                   "rd /s /q %USERPROFILE%", "FORMAT d:", "/usr/bin/rm -rf /",
                   "cat < .env", "cat .env*", "Get-Content -Path .env",
                   "cat app.py, .env", "grep KEY .env",
                   "Select-String -Path .env -Pattern KEY",
                   "cat C:\\Users\\tester\\proj\\.env")

    def test_ask(self):
        self.check("ask",
                   "git -C repo push --force", "git push origin +main", "git push -uf origin x",
                   "echo {} > ~/.claude/settings.json", "rm -rf ~/.claude/hooks",
                   "echo x > .claude/settings.local.json", "rm .git/index.lock",
                   "cp .env.example .env", "sed -i s/a/b/ .env",
                   "find . -name '*.pyc' -delete",
                   "cat <<EOF > .env\nit's\nEOF")

    def test_broken_quotes_still_checked(self):
        self.check("deny", "echo it's && rm -rf ~")

    def test_project_patterns(self):
        config = dict(CONFIG, deny_command_patterns=[r"drop\s+table"],
                      ask_command_patterns=[r"pip uninstall"])
        self.assertEqual("deny", rules.check_command("sqlite3 a.db 'DROP TABLE t'", config)[0])
        self.assertEqual("ask", rules.check_command("pip uninstall -y x", config)[0])


class TestPaths(unittest.TestCase):
    def evaluate(self, tool, tool_input, **extra):
        data = {"tool_name": tool, "tool_input": tool_input, "cwd": PROJECT, **extra}
        verdict = guard.evaluate(data, CONFIG, PROJECT)
        return verdict[0] if verdict else None

    def test_file_tools(self):
        cases = [
            (None, "Write", {"file_path": "C:\\Users\\Tester\\Desktop\\PROJ\\a.py"}),
            (None, "Edit", {"file_path": PROJECT + "/한글 폴더/a.py"}),
            ("ask", "Edit", {"file_path": PROJECT + "/../other/a.py"}),
            ("ask", "NotebookEdit", {"notebook_path": "c:/tmp/a.ipynb"}),
            ("deny", "Read", {"file_path": "C:\\Users\\Tester\\Desktop\\proj\\.ENV"}),
            ("deny", "Grep", {"pattern": "KEY", "path": PROJECT + "/.env"}),
            ("deny", "Grep", {"pattern": "KEY", "glob": ".env*"}),
            (None, "Grep", {"pattern": ".env"}),
        ]
        for expected, tool, tool_input in cases:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assertEqual(expected, self.evaluate(tool, tool_input))

    def test_scratchpad_is_exempt(self):
        self.assertIsNone(self.evaluate("Write", {"file_path": "C:\\Temp\\s\\x\\a.txt"},
                                        scratchpad_dir="C:\\Temp\\s\\x"))


class TestErrors(unittest.TestCase):
    run_guard = TestGuard.run_guard

    def test_missing_command_blocks(self):
        result = self.run_guard(json.dumps({"tool_name": "Bash", "cwd": "c:/p", "tool_input": {}}))
        self.assertEqual(2, result.returncode)

    def test_deny_output_keeps_korean(self):
        result = self.run_guard(json.dumps(
            {"tool_name": "Read", "cwd": "c:/p", "tool_input": {"file_path": ".env"}}))
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])
        self.assertIn("비밀 파일", output["permissionDecisionReason"])

    def test_bad_project_config_names_the_file(self):
        for content in ('{"deny_command_patterns": ["("]}', '{"secret_patterns": [1]}',
                        '{"secret_patterns": "x"}', "[]", "{broken"):
            with self.subTest(content=content), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / ".claude").mkdir()
                (Path(tmp) / ".claude" / "safety-guard.json").write_text(content)
                with self.assertRaisesRegex(ValueError, "safety-guard.json"):
                    common.load_config(HOME, tmp)

    def test_mask_quoted_values(self):
        for text in ('PASSWORD="hunter2"', "token='hunter2'", "api_key: hunter2",
                     "git clone https://user:hunter2@host/x.git", "--password hunter2"):
            with self.subTest(text=text):
                self.assertNotIn("hunter2", common.mask(text))


if __name__ == "__main__":
    unittest.main()
