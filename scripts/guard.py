"""PreToolUse entry point."""
import json
import os
import sys
from pathlib import Path

import common
import rules

WRITE_TOOLS = ("Edit", "Write", "NotebookEdit")


def evaluate(data, config, project_dir):
    """Return the strictest verdict for one tool call, or None."""
    tool = data["tool_name"]
    args = data.get("tool_input", {})
    cwd = data.get("cwd") or project_dir
    home = config["home"]

    def norm(path):
        return common.normalize_path(path, cwd, home)

    verdicts = []
    if tool in ("Bash", "PowerShell"):
        verdicts.append(rules.check_command(args["command"], config))
    elif tool == "Read":
        verdicts.append(rules.check_file("read", norm(args["file_path"]), config))
    elif tool == "Grep":
        base = norm(args.get("path") or cwd)
        verdicts.append(rules.check_file("read", base, config))
        if args.get("glob"):
            verdicts.append(rules.check_file("read", base + "/" + args["glob"].lower(), config))
    elif tool in WRITE_TOOLS:
        path = norm(args.get("file_path") or args["notebook_path"])
        exempt = list(config["scope_exempt"])
        if data.get("scratchpad_dir"):
            exempt.append(norm(data["scratchpad_dir"]) + "/*")
        verdicts.append(rules.check_file("write", path, config))
        verdicts.append(rules.check_scope(path, norm(project_dir), exempt))

    found = [v for v in verdicts if v]
    return next((v for v in found if v[0] == "deny"), found[0] if found else None)


def main():
    data = json.load(sys.stdin)
    home = Path.home()
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR") or data["cwd"]
    config = common.load_config(home, project_dir)
    verdict = evaluate(data, config, project_dir)
    if not verdict:
        return

    decision, reason = verdict
    args = data.get("tool_input", {})
    target = args.get("command") or args.get("file_path") or args.get("notebook_path") \
        or args.get("path") or ""
    try:
        common.write_log(home, {
            "decision": decision, "reason": reason, "tool": data["tool_name"],
            "target": common.mask(target)[:500], "cwd": data.get("cwd"),
        })
    except OSError as e:  # a logging problem must not change the verdict
        print(f"safety-guard: log failed: {e}", file=sys.stderr)

    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": f"Safety Guard: {reason}",
    }}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # fail closed
        print(f"safety-guard error, call blocked: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(2)
