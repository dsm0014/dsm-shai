#!/bin/bash
# Build the hermes-next image (deploy/hermes-next/image, spec 26) and load it into k3s containerd. There is no registry: hermes-next.yaml
# uses imagePullPolicy Never with this local tag. Run it BEFORE merging a change of the tag. The live image (dsm-shai/hermes) is not touched.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="$(sed -n 's/^ *image: \(dsm-shai\/hermes-next:[^ ]*\).*/\1/p' deploy/hermes-next/hermes-next.yaml | sort -u)"
[ -n "$TAG" ] && [ "$(wc -l <<<"$TAG")" = 1 ] || { echo "expected exactly one dsm-shai/hermes-next tag in hermes-next.yaml, got: $TAG" >&2; exit 1; }
docker build -t "$TAG" deploy/hermes-next/image
docker save "$TAG" | sudo k3s ctr images import -
echo "loaded $TAG"
