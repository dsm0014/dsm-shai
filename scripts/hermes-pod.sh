#!/usr/bin/env bash
# Print the Hermes pod as pod/<name>, for kubectl exec and logs.
# Why not `deploy/hermes`: the repo-maintainer CronJob pods carry the same app.kubernetes.io/name=hermes label (the mesh and egress policies
# need it), so the Deployment's selector matches them too and kubectl can pick one while a pass runs (about 6 minutes in every 15).
# `-c hermes` then fails with "container hermes is not valid for pod repo-maintainer-...". The Hermes pod is the one without a component label.
# Usage: scripts/hermes-pod.sh        (KUBECTL=kubectl by default)
set -u
KUBECTL="${KUBECTL:-kubectl}"
pod=$($KUBECTL -n hermes get pod -l 'app.kubernetes.io/name=hermes,!app.kubernetes.io/component' --field-selector=status.phase=Running -o name 2>/dev/null | head -1)
[ -n "$pod" ] || { echo "no running Hermes pod in namespace hermes" >&2; exit 1; }
echo "$pod"
