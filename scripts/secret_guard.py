"""PreToolUse hook: keep secret file contents away from the code-reviewer agent.

Plugin agents cannot declare their own hooks, so this runs for every Read and Grep
and acts only when the caller is this plugin's reviewer.
"""
import json
import os
import re
import sys
from fnmatch import fnmatchcase

AGENT_TYPE = "dev-assistant:code-reviewer"

SECRET_PATTERNS = (
    ".env", ".env.*", ".credentials.json", "credentials*.json", ".claude.json",
    "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
    ".npmrc", ".netrc", ".pypirc",
)
EXEMPT_PATTERNS = ("*.example", "*.sample", "*.template")
# Extensions a directory-wide Grep may target. An allow list, so that "*.json" or
# "*.local" (which would match credentials.json or .env.local) stay blocked.
SAFE_EXTENSIONS = frozenset(
    "py js jsx ts tsx mjs cjs java kt go rs c h cpp hpp cs rb php swift scala "
    "sh ps1 sql html css scss vue svelte md txt yml yaml toml ini cfg xml gradle".split()
)
SAFE_GLOB = re.compile(r"(?:[\w.-]+/|\*\*/)*\*\.(?:(\w+)|\{(\w+(?:,\w+)*)\})")

GREP_HELP = (
    "폴더 검색은 비밀 파일 내용이 나올 수 있어 차단합니다. "
    "path에 파일 하나를 지정하거나 glob에 소스 확장자를 지정하세요(예: *.py, *.{ts,tsx})."
)


def resolve(raw, cwd):
    """Absolute path of a tool argument, accepting ~ and Git Bash /c/ forms."""
    path = os.path.expanduser(raw)
    if os.name == "nt":
        path = re.sub(r"^[/\\]([a-zA-Z])(?=[/\\]|$)", r"\1:", path)
    return os.path.normpath(os.path.join(cwd, path))


def is_secret(path):
    name = os.path.basename(path.rstrip("/\\")).lower()
    name = name.split(":")[0].rstrip(". ")  # Windows opens "x::$DATA" and "x." as x
    if any(fnmatchcase(name, p) for p in EXEMPT_PATTERNS):
        return False
    return any(fnmatchcase(name, p) for p in SECRET_PATTERNS)


def is_safe_glob(glob):
    match = SAFE_GLOB.fullmatch(glob or "")
    if not match:
        return False
    extensions = (match.group(1) or match.group(2)).lower().split(",")
    return all(e in SAFE_EXTENSIONS for e in extensions)


def check(data):
    """Return the reason to deny this tool call, or None to allow it."""
    if data.get("agent_type") != AGENT_TYPE:
        return None
    tool = data["tool_name"]
    args = data["tool_input"]
    if tool not in ("Read", "Grep"):
        return None
    cwd = data["cwd"]
    raw = args["file_path"] if tool == "Read" else args.get("path") or cwd
    path = resolve(raw, cwd)
    real = os.path.realpath(path)  # follow links to the file that is really opened
    if is_secret(path) or is_secret(real):
        return f"비밀 파일 접근 차단: {os.path.basename(path)}"
    if tool == "Grep" and not os.path.isfile(real) and not is_safe_glob(args.get("glob")):
        return GREP_HELP
    return None


def main():
    reason = check(json.load(sys.stdin))
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"code-reviewer secret guard: {reason}",
        }}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # fail closed
        print(f"secret guard error, call blocked: {type(e).__name__}", file=sys.stderr)
        sys.exit(2)
