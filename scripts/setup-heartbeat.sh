#!/usr/bin/env bash
# Owner script (spec 23): store the address of the outside heartbeat monitor and send the first call. Run it in a terminal.
# First create a check at a monitoring service (for example healthchecks.io, free): expect a call every minute, with a grace time of
# 10 minutes, and let it notify you by something other than this PC. Then copy the check's ping URL.
# Usage: scripts/setup-heartbeat.sh     (run again to replace the URL)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="${HEARTBEAT_ENV_FILE:-$HOME/.config/dsm-shai/heartbeat.env}"
umask 077
echo "Paste the ping URL (nothing is shown while you paste), then press Enter."
IFS= read -rs url; echo
url="$(tr -d '[:space:]' <<<"$url")"
[[ "$url" =~ ^${HEARTBEAT_SCHEME:-https}://[A-Za-z0-9./:_~%?=\&-]+$ ]] || { echo "ERROR: that is not an https:// address" >&2; exit 1; }
mkdir -p "$(dirname "$CONF")"
tmp="$(mktemp "$CONF.XXXXXX")"
printf 'HEARTBEAT_URL=%s\n' "$url" > "$tmp"
if ! HEARTBEAT_ENV_FILE="$tmp" bash "$HERE/heartbeat.sh"; then
  rm -f -- "$tmp"; echo "ERROR: the monitor did not accept the call. Nothing was changed." >&2; exit 1
fi
mv -f "$tmp" "$CONF"
echo "Wrote $CONF and sent the first call. The monitor should now show the check as up."
systemctl --user is-active --quiet dsm-shai-heartbeat.timer 2>/dev/null \
  || echo "The timer is not running yet: see scripts/systemd/README.md, Heartbeat."
