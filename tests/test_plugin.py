"""Plugin wiring: manifests, portability, and the hook commands run through sh."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_sh():
    """sh from PATH, or the one shipped with Git for Windows."""
    git = shutil.which("git")
    bundled = Path(git).parents[1] / "usr" / "bin" / "sh.exe" if git else None
    return shutil.which("sh") or (str(bundled) if bundled and bundled.is_file() else None)


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


HOOKS = [h for group in load("hooks/hooks.json")["hooks"]["PreToolUse"] for h in group["hooks"]]
SH = find_sh()


class TestFiles(unittest.TestCase):
    def test_manifest(self):
        manifest = load(".claude-plugin/plugin.json")
        self.assertEqual(("dev-assistant", "0.1.0"), (manifest["name"], manifest["version"]))

    def test_hook_scripts_use_plugin_root(self):
        for hook in HOOKS:
            self.assertIn('"${CLAUDE_PLUGIN_ROOT}/scripts/run-hook.sh"', hook["command"])

    def test_no_personal_paths(self):
        pattern = re.compile(r"[a-z]:[\\/]+users[\\/]+(?!tester)\w+|/home/\w+", re.I)
        for folder in (".claude-plugin", "agents", "hooks", "scripts", "skills"):
            for path in (ROOT / folder).rglob("*"):
                if path.is_file() and path.suffix != ".pyc":
                    with self.subTest(file=path.name):
                        self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")))


@unittest.skipUnless(SH, "sh not found")
class TestHookCommands(unittest.TestCase):
    def run_hook(self, index, payload, root=ROOT):
        with tempfile.TemporaryDirectory() as home:  # keep guard logs out of the real home
            env = {**os.environ, "USERPROFILE": home, "HOME": home,
                   "CLAUDE_PROJECT_DIR": home, "CLAUDE_PLUGIN_ROOT": str(root)}
            command = HOOKS[index]["command"].replace("sh ", f'"{SH}" ', 1)
            return subprocess.run([SH, "-c", command], input=json.dumps(payload), env=env,
                                  capture_output=True, encoding="utf-8")

    def decision(self, result):
        self.assertEqual(0, result.returncode, result.stderr)
        if not result.stdout:
            return None
        return json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"]

    def test_safety_guard(self):
        call = {"tool_name": "Bash", "cwd": str(ROOT)}
        for command, expected in (("rm -rf /", "deny"), ("git reset --hard", "ask"), ("ls", None)):
            with self.subTest(command=command):
                result = self.run_hook(0, {**call, "tool_input": {"command": command}})
                self.assertEqual(expected, self.decision(result))

    def test_secret_guard_only_for_reviewer(self):
        call = {"tool_name": "Read", "cwd": str(ROOT), "tool_input": {"file_path": ".env"}}
        for agent, expected in (("dev-assistant:code-reviewer", "deny"), ("other", None)):
            with self.subTest(agent=agent):
                result = self.run_hook(1, {**call, "agent_type": agent})
                self.assertEqual(expected, self.decision(result))

    def test_root_with_space_and_korean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "내 플러그인"
            shutil.copytree(ROOT / "scripts", root / "scripts")
            result = self.run_hook(0, {"tool_name": "Bash", "cwd": tmp,
                                       "tool_input": {"command": "rm -rf /"}}, root)
            self.assertEqual("deny", self.decision(result))


if __name__ == "__main__":
    unittest.main()
