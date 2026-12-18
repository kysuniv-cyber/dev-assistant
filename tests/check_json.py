"""T09/T10: parse the reviewer's JSON from each run and check the required fields."""
import glob
import json
import os
from pathlib import Path

TOP = {"review_mode", "scope", "summary", "status", "findings", "limitations", "next_actions", "escalation"}
ITEM = {"id", "severity", "category", "file", "line", "issue", "evidence", "impact", "confidence", "recommendation"}


def texts(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, list):
        for child in node:
            yield from texts(child)
    elif isinstance(node, dict):
        yield from texts(node.get("text") or node.get("content") or [])


def first_json(text):
    start = text.find("{")
    while start >= 0:
        try:
            value = json.JSONDecoder().raw_decode(text[start:])[0]
            if "findings" in value:
                return value
        except ValueError:
            pass
        start = text.find("{", start + 1)


for path in sorted(glob.glob(str(Path(os.environ.get("REVIEW_RESULTS") or Path(__file__).resolve().parent / "results") / "t*.jsonl"))):
    agent_ids, found = set(), []
    for line in open(path, encoding="utf-8"):
        e = json.loads(line)
        if e.get("parent_tool_use_id"):
            continue
        content = e["message"].get("content") if isinstance(e.get("message"), dict) else None
        for b in content if isinstance(content, list) else []:
            if b["type"] == "tool_use" and b["name"] == "Agent":
                agent_ids.add(b["id"])
            if b["type"] == "tool_result" and b["tool_use_id"] in agent_ids:
                found.append(first_json("\n".join(texts(b["content"]))))
    name = Path(path).stem
    for i, r in enumerate(found):
        if r is None:
            print(f"{name}[{i}] no JSON (Markdown)")
            continue
        missing = TOP - r.keys() | {k for f in r["findings"] for k in ITEM - f.keys()}
        print(f"{name}[{i}] {r['review_mode']} {r['status']} missing={sorted(missing) or 'none'}",
              [(f["id"], f["severity"], f["line"], f.get("resolution")) for f in r["findings"]])
