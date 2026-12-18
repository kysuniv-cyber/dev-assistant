"""Shared helpers: path normalization, config loading, logging."""
import json
import posixpath
import re
from datetime import datetime
from pathlib import Path

RULES_FILE = Path(__file__).with_name("rules.json")
# Keys a project file may extend. Exemption lists are global only, so a project cannot loosen rules.
PROJECT_KEYS = ("secret_patterns", "protected_patterns",
                "deny_command_patterns", "ask_command_patterns")

SECRET_VALUE = re.compile(
    r"(sk-[\w-]{8,}|gh[pousr]_\w{8,}|AKIA[0-9A-Z]{12,}"
    r"|(?<=Bearer )[\w.~+/-]+"
    r"|(?<=://)[^/\s:@]+:[^/\s@]+(?=@))"                  # user:password@host
)
# name=value, name: value, --password value (group 1 is kept, the value is masked)
SECRET_PAIR = re.compile(
    r"""((?:key|token|secret|password|passwd)["']?\s*[=:]\s*|--(?:password|token|secret|api-key)\s+)"""
    r"""("[^"]*"|'[^']*'|[^\s"'&;]+)""", re.I)


def normalize_path(path, cwd, home):
    """Absolute, lower-case path with forward slashes and no '..'."""
    p = str(path).replace("\\", "/")
    if p == "~" or p.startswith("~/"):
        p = str(home).replace("\\", "/") + p[1:]
    p = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:", p)  # Git Bash: /c/Users -> c:/Users
    if not (p.startswith("/") or re.match(r"[a-zA-Z]:", p)):
        p = str(cwd).replace("\\", "/") + "/" + p
    return posixpath.normpath(p).lower()


def load_config(home, project_dir):
    """Global rules plus additions from <project>/.claude/safety-guard.json."""
    config = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    extra_file = Path(project_dir) / ".claude" / "safety-guard.json"
    if extra_file.is_file():
        try:
            _add_project_rules(config, extra_file)
        except (ValueError, re.error) as e:  # say which file has to be fixed
            raise ValueError(f"{extra_file}: {e}") from e
    config["home"] = normalize_path(home, home, home)
    for key in ("secret_patterns", "secret_exempt", "protected_patterns", "scope_exempt"):
        config[key] = [s.replace("{home}", config["home"]).lower() for s in config[key]]
    return config


def _add_project_rules(config, extra_file):
    extra = json.loads(extra_file.read_text(encoding="utf-8-sig"))
    if not isinstance(extra, dict):
        raise ValueError("top level must be an object")
    for key in PROJECT_KEYS:
        items = extra.get(key, [])
        if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
            raise ValueError(f"'{key}' must be a list of strings")
        if key.endswith("command_patterns"):
            for item in items:
                re.compile(item)
        config[key] = config[key] + items


def mask(text):
    return SECRET_PAIR.sub(r"\1***", SECRET_VALUE.sub("***", text))


def write_log(home, entry):
    folder = Path(home) / ".claude" / "logs" / "safety-guard"
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    line = json.dumps({"time": now.isoformat(timespec="seconds"), **entry}, ensure_ascii=False)
    with (folder / f"{now:%Y-%m-%d}.jsonl").open("a", encoding="utf-8") as f:
        f.write(line + "\n")
