#!/bin/sh
# usage: run-hook.sh guard|secret_guard  (hook JSON on stdin)
dir=$(dirname "$0")
for p in python3 python py; do
  "$p" -c "" >/dev/null 2>&1 && exec "$p" -X utf8 "$dir/$1.py"
done
# No Python: the safety guard blocks everything, the secret guard only the reviewer.
if [ "$1" = guard ] || grep -q "dev-assistant:code-reviewer"; then
  echo "dev-assistant $1: Python 3 not found" >&2
  exit 2
fi
