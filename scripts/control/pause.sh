#!/usr/bin/env bash
# /pause (spec 26): stop all autonomous work. Supplied by spec 27 as scripts/pause-all.sh; until then this says so.
target="$(dirname "$0")/../pause-all.sh"
[ -f "$target" ] || { echo "/pause is not available yet. It comes with spec 27. Nothing was paused."; exit 3; }
exec bash "$target"
