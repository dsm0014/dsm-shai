#!/bin/bash
# State of one Remote Control service (spec 24) as a single JSON line, for the phase 5 watchdog and for people.
# Fields: healthy, running, process_up, logged_in, login_type, login_expires_at, api_key_in_env, last_restart, error, restarts, installed, unit, repo.
#   logged_in is true only for a claude.ai plan login (an API key or a setup token cannot run Remote Control).
#   running means the current process printed "Ready" (it is serving the folder). process_up alone is not enough: after a hard kill,
#   claude.ai keeps the folder claimed for up to about 3 minutes, and each new process says so and exits until the claim lapses.
#   So alert only after several unhealthy minutes. running does not prove that a phone can connect.
#   last_restart is when the current process started (null when none); restarts counts automatic restarts since a start by hand.
# Exit 0 = healthy (running and logged in, no API key in the process), 1 = not healthy, 2 = cannot check. Prints no secret, no email.
# Usage: bash scripts/remote-control-status.sh [repo]      (default dsm-shai)
set -uo pipefail
repo="${1:-dsm-shai}"
unit="claude-remote-control@$repo.service"
CLAUDE="${CLAUDE_BIN:-$HOME/.local/bin/claude}"
SYSTEMCTL="${SYSTEMCTL:-systemctl --user}"
JOURNALCTL="${JOURNALCTL:-journalctl --user}"
PROC="${PROC_ROOT:-/proc}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

show=$($SYSTEMCTL show "$unit" -p LoadState -p ActiveState -p SubState -p MainPID -p InvocationID -p NRestarts -p ExecMainStartTimestamp --timestamp=unix 2>/dev/null) \
  || { echo "{\"healthy\": false, \"error\": \"systemctl failed\", \"unit\": \"$unit\"}"; exit 2; }
inv=$(sed -n 's/^InvocationID=//p' <<<"$show")
journal=""
[ -n "$inv" ] && journal=$($JOURNALCTL "_SYSTEMD_INVOCATION_ID=$inv" -o cat --no-pager 2>/dev/null | grep -E '(^|\] )(Ready|Error: .*)$' | tail -5)
# Same rules as the unit: the answer must be about the stored plan login, not about a key in the caller's environment.
auth=$(env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN -u CLAUDE_CODE_OAUTH_TOKEN timeout 30 "$CLAUDE" auth status 2>/dev/null)

SHOW="$show" JOURNAL="$journal" AUTH="$auth" UNIT="$unit" REPO="$repo" PROC="$PROC" python3 -I - <<'PY'
import json, os, sys
from datetime import datetime, timezone
props = dict(l.split("=", 1) for l in os.environ["SHOW"].splitlines() if "=" in l)
up = props.get("ActiveState") == "active" and props.get("SubState") == "running"
lines = os.environ["JOURNAL"].splitlines()
running = up and bool(lines) and lines[-1].endswith("Ready")
error = next((l.split("Error: ", 1)[1] for l in reversed(lines) if "Error: " in l), None) if not running else None
try:
    auth = json.loads(os.environ["AUTH"])
except ValueError:
    auth = {}
logged_in = bool(auth.get("loggedIn")) and auth.get("authMethod") == "claude.ai" and bool(auth.get("subscriptionType"))
start = props.get("ExecMainStartTimestamp", "").lstrip("@")
last = datetime.fromtimestamp(int(start), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if up and start.isdigit() else None
key = None
if up:
    try:
        with open(f"{os.environ['PROC']}/{props['MainPID']}/environ", "rb") as f:
            names = {e.split(b"=", 1)[0] for e in f.read().split(b"\0")}
        key = bool(names & {b"ANTHROPIC_API_KEY", b"ANTHROPIC_AUTH_TOKEN", b"CLAUDE_CODE_OAUTH_TOKEN"})
    except OSError:
        pass
restarts = props.get("NRestarts", "")
healthy = running and logged_in and key is False
print(json.dumps({
    "healthy": healthy, "running": running, "process_up": up, "logged_in": logged_in, "login_type": auth.get("subscriptionType"),
    "login_expires_at": auth.get("loginExpiresAt"), "api_key_in_env": key, "last_restart": last, "error": error,
    "restarts": int(restarts) if restarts.isdigit() else None, "installed": props.get("LoadState") == "loaded",
    "unit": os.environ["UNIT"], "repo": os.environ["REPO"]}))
sys.exit(0 if healthy else 1)
PY
