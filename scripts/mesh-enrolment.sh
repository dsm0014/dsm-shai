#!/bin/bash
# Find ambient-mesh pods that ztunnel did not enrol (the "Restart recovery" gap in deploy/istio/README.md): their traffic is plaintext and
# STRICT mTLS rejects it. scripts/healing/mesh.py asks ztunnel itself which pods it serves. Until 2027-01-01 this script searched ztunnel's
# log, which rotates, and so reported healthy pods as not enrolled.
# Default: report only. --apply deletes the flagged pods so their controllers recreate them (PVCs are kept). Only a person runs --apply.
# Usage: bash scripts/mesh-enrolment.sh [--apply]      Exit 0 = checked, 2 = could not check, 3 = no ztunnel.
set -euo pipefail
KUBECTL=${KUBECTL:-kubectl}
out=$(python3 -I "$(dirname "$0")/healing/mesh.py") || { rc=$?; echo "$out"; exit "$rc"; }
echo "$out"
[ "${1:-}" = "--apply" ] || exit 0
sed -n 's/^NOT ENROLLED: \([^ /]*\)\/\([^ ]*\) .*controller \(.*\))$/\1 \2 \3/p' <<<"$out" | while read -r ns pod owner; do
  if [ "$owner" = none ]; then echo "  skipped $ns/$pod (no controller would recreate it)"; continue; fi
  $KUBECTL -n "$ns" delete pod "$pod" --wait=false
  echo "  deleted $ns/$pod"
done
