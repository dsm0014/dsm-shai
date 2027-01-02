#!/bin/bash
# Spec 24: connect Claude Code on this PC to the shared memory, for this repository only. Run it from the main checkout after the
# claude-gate Secret is in the cluster; it is safe to run again. It prints no credential.
set -euo pipefail
cd "$(dirname "$0")/.."
conf="$HOME/.config/dsm-shai/claude-memory.json"
mkdir -p "$(dirname "$conf")"
umask 077
tmp="$(mktemp "$conf.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
kubectl -n openviking get secret claude-gate -o json | python3 -I -c '
import base64, json, sys
key = base64.b64decode(json.load(sys.stdin)["data"]["gate-key"]).decode()
json.dump({"url": "http://10.43.0.193:8080", "api_key": key, "plugin": {"workspacePeer": False}}, sys.stdout)' > "$tmp"
mv "$tmp" "$conf"
# The marketplace file pins the plugin to one reviewed commit. A directory marketplace is not updated automatically.
claude plugin marketplace add "$PWD/deploy/claude-code/marketplace" < /dev/null
claude plugin install openviking-memory@dsm-shai --scope project < /dev/null
code="$(curl -s -m 10 -o /dev/null -w '%{http_code}' http://10.43.0.193:8080/healthz || true)"
echo "credential file written; relay answered $code (200 is good)"
