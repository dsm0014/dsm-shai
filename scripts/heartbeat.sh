#!/usr/bin/env bash
# Tell an outside monitor that this PC is alive (spec 23). Run every minute by dsm-shai-heartbeat.timer. If the calls stop, the
# monitor messages the owner, even when the PC is off.
# Reads HEARTBEAT_URL from ~/.config/dsm-shai/heartbeat.env (mode 600; written by scripts/setup-heartbeat.sh). Without it: prints
# "heartbeat not configured" and exits 0. Exit 1 = the call failed. The URL works like a password, so it is never printed.
# State in ~/.local/state/dsm-shai: heartbeat-last-success (time).
set -uo pipefail
CONF="${HEARTBEAT_ENV_FILE:-$HOME/.config/dsm-shai/heartbeat.env}"
STATUS_DIR="${STATUS_DIR:-$HOME/.local/state/dsm-shai}"
url=""
[ ! -r "$CONF" ] || url="$(sed -n 's/^HEARTBEAT_URL=//p' "$CONF" | tail -1 | tr -d "\"'\r")"
[ -n "$url" ] || { echo "heartbeat not configured"; exit 0; }
mkdir -p "$STATUS_DIR"
http="$(printf 'url = "%s"\n' "$url" | curl -s -K - --max-time 15 --retry 2 --retry-connrefused -o /dev/null -w '%{http_code}')"
case "$http" in
  2??) date -Is > "$STATUS_DIR/heartbeat-last-success";;
  *) echo "heartbeat failed (HTTP $http)" >&2; exit 1;;
esac
