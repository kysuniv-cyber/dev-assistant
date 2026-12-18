import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import common
import rules

HOME = "c:/users/tester"
PROJECT = HOME + "/desktop/proj"
CONFIG = common.load_config(HOME, PROJECT)


class Base(unittest.TestCase):
    def assertVerdicts(self, expected, cases, func):
        for case in cases:
            with self.subTest(case=case):
                verdict = func(case)
                self.assertEqual(expected, verdict[0] if verdict else None)


class TestCommand(Base):
    """step 1-2a"""

    def check(self, expected, *commands):
        self.assertVerdicts(expected, commands, lambda c: rules.check_command(c, CONFIG))

    def test_deny_wipe(self):
        self.check("deny",
                   "rm -rf /", "rm -rf ~", "rm -fr ~/", "rm -r -f $HOME",
                   "rm -rf /c/", "rm -rf C:/Users/tester",
                   "Remove-Item -Recurse -Force C:\\",
                   "Remove-Item C:\\Users\\tester -Recurse",
                   "cd /tmp && rm -rf ~")

    def test_deny_disk_and_git(self):
        self.check("deny", "format D: /q", "diskpart", "Format-Volume -DriveLetter D",
                   "rm -rf .git", "Remove-Item -Recurse -Force .git")

    def test_deny_print_secret(self):
        self.check("deny", "cat .env", "type .env", "Get-Content .env",
                   "cat ~/.claude/.credentials.json")

    def test_ask(self):
        self.check("ask",
                   "git push --force", "git push -f origin main",
                   "git push --force-with-lease", "git reset --hard HEAD~1",
                   "git clean -fd", "rm -rf build", "rm -rf ~/desktop/proj/dist",
                   "Remove-Item -Recurse dist", "echo A=1 >> .env", "rm .env")

    def test_allow(self):
        self.check(None,
                   "ls -la", "git status", "git push origin main", "git reset HEAD a.py",
                   "cat .env.example", "rm a.txt", "ruff format .",
                   "python format_data.py", "grep -n format notes.txt")


class TestFile(Base):
    """step 1-2b"""

    def check(self, action, expected, *paths):
        self.assertVerdicts(expected, paths, lambda p: rules.check_file(action, p, CONFIG))

    def test_secret(self):
        secrets = (PROJECT + "/.env", PROJECT + "/.env.local",
                   HOME + "/.claude/.credentials.json", PROJECT + "/key.pem",
                   HOME + "/.ssh/id_rsa")
        self.check("read", "deny", *secrets)
        self.check("write", "ask", *secrets)

    def test_secret_examples(self):
        for action in ("read", "write"):
            self.check(action, None, PROJECT + "/.env.example", PROJECT + "/.env.sample")

    def test_protected_write(self):
        paths = (HOME + "/.claude/settings.json", HOME + "/.claude/claude.md",
                 HOME + "/.claude/hooks/safety-guard/rules.py",
                 PROJECT + "/.claude/settings.local.json",
                 PROJECT + "/.claude/safety-guard.json", PROJECT + "/.git/config")
        self.check("write", "ask", *paths)
        self.check("read", None, *paths)

    def test_allow(self):
        for action in ("read", "write"):
            self.check(action, None, PROJECT + "/app.py", PROJECT + "/.gitignore",
                       PROJECT + "/environment.py", PROJECT + "/.github/ci.yml")


class TestScope(Base):
    """step 1-2c"""

    def check(self, expected, *paths):
        exempt = CONFIG["scope_exempt"]
        self.assertVerdicts(expected, paths, lambda p: rules.check_scope(p, PROJECT, exempt))

    def test_inside(self):
        self.check(None, PROJECT + "/a.py", PROJECT + "/sub/b.py")

    def test_outside(self):
        self.check("ask", HOME + "/desktop/other/a.py", HOME + "/desktop/proj2/a.py",
                   "c:/windows/system32/drivers/etc/hosts")

    def test_exempt(self):
        self.check(None, HOME + "/.claude/plans/p.md",
                   HOME + "/.claude/projects/x/memory/m.md")


if __name__ == "__main__":
    unittest.main()
