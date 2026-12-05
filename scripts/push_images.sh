#!/usr/bin/env bash
# Push every image built by scripts/build_images.sh to a registry, tagged <prefix><name>:<TAG>
# (the commit, never `latest`, G§4.4). Needs `docker login` first (Jenkins does it from the
# `ghcr-token` credential). Usage: scripts/push_images.sh <TAG> <REGISTRY_PREFIX>
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:?usage: push_images.sh <TAG> <REGISTRY_PREFIX e.g. ghcr.io/owner/>}"
REG="${2:?registry prefix required}"
case "$TAG" in latest|unset|"") echo "refusing tag '$TAG' (G§4.4)" >&2; exit 2;; esac
for df in services/*/Dockerfile jobs/*/Dockerfile; do
  [ -f "$df" ] || continue
  name="$(basename "$(dirname "$df")")"
  docker image inspect "$name:$TAG" >/dev/null 2>&1 || { echo "no local image $name:$TAG; run build_images.sh" >&2; exit 1; }
  docker tag "$name:$TAG" "${REG}${name}:${TAG}"
  docker push "${REG}${name}:${TAG}"
done
echo "pushed $TAG to $REG"
