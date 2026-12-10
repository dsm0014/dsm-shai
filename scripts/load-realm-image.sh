#!/usr/bin/env bash
# Load a locally built realm image into k3s so the digest-pinned reference in deploy/realm/realm.yaml resolves.
# Usage: scripts/load-realm-image.sh TAG          e.g. scripts/load-realm-image.sh 0.2.0     (build first: docker build -t dsm-shai/realm:TAG .)
# A plain `docker save | ctr images import` registers only docker.io/dsm-shai/realm:TAG; the kubelet asks for
# docker.io/dsm-shai/realm@sha256:..., which then fails with ImagePullBackOff. So the tar's index.json gets a second entry (see
# scripts/realm_image_tar.py). Only `sudo /usr/local/bin/k3s ctr images import -` and `... images ls` are passwordless.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:-}"
[[ "$TAG" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]] || { echo "usage: $0 TAG   (e.g. 0.2.0)" >&2; exit 2; }
REPO="dsm-shai/realm"
K3S=/usr/local/bin/k3s
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

timeout 300 docker save -o "$work/in.tar" "$REPO:$TAG"
digest="$(python3 -I scripts/realm_image_tar.py "$work/in.tar" "$work/out.tar" "$REPO:$TAG")"
sudo "$K3S" ctr images import - < "$work/out.tar"

listing="$(sudo "$K3S" ctr images ls)"
for name in "docker.io/$REPO:$TAG" "docker.io/$REPO@$digest"; do
  grep -qF -- "$name" <<<"$listing" || { echo "missing in containerd: $name" >&2; exit 1; }
done
echo "loaded docker.io/$REPO:$TAG and docker.io/$REPO@$digest"
echo "paste into deploy/realm/realm.yaml:"
echo "          image: $REPO:$TAG@$digest"
