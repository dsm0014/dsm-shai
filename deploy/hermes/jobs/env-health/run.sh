#!/usr/bin/env bash
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export ENVHEALTH_STATE="${ENVHEALTH_STATE:-/opt/data/envhealth}"
mkdir -p "$ENVHEALTH_STATE" 2>/dev/null
PY="${PYTHON:-python3}"
timeout "${ENVHEALTH_WALL_SECONDS:-3600}" "$PY" -I "$HERE/envhealth.py" "$@" 2>&1 | "$PY" -I -c "
import sys, re
for l in sys.stdin: sys.stdout.write(re.sub(r'gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}', '[REDACTED]', l))"
exit "${PIPESTATUS[0]}"
