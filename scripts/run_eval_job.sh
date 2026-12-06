#!/usr/bin/env bash
# Run the evaluation harness Job (G§7) at one image tag, print its summary, exit with its code.
# Usage: scripts/run_eval_job.sh <TAG> [REGISTRY_PREFIX]
set -euo pipefail
cd "$(dirname "$0")/.."
TAG="${1:?TAG (commit SHA) required}"; REG="${2:-}"; NS=idea-validator
case "$TAG" in latest|unset|"") echo "refusing tag '$TAG' (G§4.4)" >&2; exit 2;; esac
job="evaluation-$TAG"
sed -e "s#evaluation-TAG#$job#" -e "s#image: ideagate/evaluation:unset#image: ${REG}evaluation:${TAG}#" \
  k8s/jobs/evaluation.yaml | kubectl apply -f -
# Wait for either outcome; the Job's deadline bounds this.
until kubectl get job "$job" -n "$NS" -o jsonpath='{.status.conditions[*].type}' | grep -qE 'Complete|Failed'; do
  sleep 15
done
kubectl logs -n "$NS" "job/$job" --tail=200
[ "$(kubectl get job "$job" -n "$NS" -o jsonpath='{.status.succeeded}')" = 1 ]
