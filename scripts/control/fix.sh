#!/usr/bin/env bash
# /fix (spec 26): run the repair steps now. Supplied by spec 27 as scripts/heal.sh; until then this says so.
target="$(dirname "$0")/../heal.sh"
[ -f "$target" ] || { echo "/fix is not available yet. The repair list comes with spec 27. Nothing was done."; exit 3; }
exec bash "$target" --now
