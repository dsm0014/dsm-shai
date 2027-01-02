#!/bin/bash
# Repo maintainer wrapper (spec 16). Usage: run.sh [--plan] [--repo owner/name] | --preflight | revert <owner/name> <pr>
# Scripts are mounted read-only at /opt/jobs/repo-maintainer; state under /opt/data/maintainer.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
export MAINT_STATE="${MAINT_STATE:-/opt/data/maintainer}"
mkdir -p "$MAINT_STATE" 2>/dev/null
PY="${PYTHON:-python3}"
# A new pod is refused for its first seconds, until the firewall rules (deploy/network) know its address. Without this wait, three of
# four repositories failed with "Connection reset by peer" (2027-01-02). Any HTTP answer of the proxy counts, an error page too.
# After the last try the pass runs anyway and reports what is wrong.
if [ -n "${HTTPS_PROXY:-}" ]; then
  for _ in $(seq "${MAINT_PROXY_TRIES:-30}"); do
    curl -s -m 5 -o /dev/null --noproxy '*' "$HTTPS_PROXY" && break
    sleep "${MAINT_PROXY_SLEEP:-2}"
  done
fi
timeout "${MAINT_WALL_SECONDS:-7200}" "$PY" -I "$HERE/maintain.py" "$@" 2>&1 | "$PY" -I -c "
import sys; sys.path.insert(0,'$HERE'); import lib
for l in sys.stdin: sys.stdout.write(lib.redact(l))"
exit "${PIPESTATUS[0]}"
