#!/usr/bin/env bash
# Render an overlay and apply it with every image pinned to one tag (a commit SHA).
# Usage: scripts/deploy.sh <dev|demo> <TAG> [REGISTRY_PREFIX]
#   REGISTRY_PREFIX e.g. ghcr.io/nu-abdulrehman/ (empty = images loaded into k3d locally)
set -euo pipefail
cd "$(dirname "$0")/.."
OVERLAY="${1:?usage: deploy.sh <dev|demo> <TAG> [REGISTRY_PREFIX]}"
TAG="${2:?TAG (commit SHA) required}"
REG="${3:-}"
case "$TAG" in latest|unset|"") echo "refusing tag '$TAG': deploy a commit SHA (G§4.4)" >&2; exit 2;; esac
# A fresh k3d cluster installs Traefik's CRDs a minute after it starts; the Ingress
# Middleware fails to apply before that.
for _ in $(seq 90); do kubectl get crd middlewares.traefik.io >/dev/null 2>&1 && break; sleep 2; done
kubectl kustomize --load-restrictor LoadRestrictionsNone "k8s/overlays/$OVERLAY" \
  | sed -E "s#image: ideagate/([a-z0-9-]+):unset#image: ${REG}\1:${TAG}#" \
  | kubectl apply -f -
for d in $(kubectl get deploy -n idea-validator -o name); do
  kubectl rollout status "$d" -n idea-validator --timeout=300s
done
