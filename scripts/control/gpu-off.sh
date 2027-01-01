#!/usr/bin/env bash
# /gpu off (spec 26). The work is done by scripts/gpu.sh (spec 25); until that exists this says so.
target="$(dirname "$0")/../gpu.sh"
[ -f "$target" ] || { echo "/gpu off is not available yet. It comes with spec 25. Nothing was changed."; exit 3; }
exec bash "$target" off
