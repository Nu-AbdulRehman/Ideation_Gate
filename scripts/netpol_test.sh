#!/usr/bin/env bash
# NetworkPolicy check (G§9.3, CLAUDE.md §1.7): a non-M5 pod must NOT reach the internet,
# the M5 tools pod must. Exits non-zero if either expectation fails. Screenshot its output.
set -uo pipefail
NS=idea-validator
URL="${1:-https://example.com}"
probe() { kubectl exec -n "$NS" "deploy/$1" -- python -c \
  "import httpx,sys; httpx.get('$URL', timeout=5); print('reached')" >/dev/null 2>&1; }
fail=0
for d in kb gateway scouts agentops analyst verdict critic scorer validators orchestrator agents; do
  ready=$(kubectl get deploy -n "$NS" "$d" -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
  [ "${ready:-0}" -gt 0 ] || { echo "skip  $d (no ready pod)"; continue; }
  if probe "$d"; then echo "FAIL  $d reached $URL"; fail=1; else echo "ok    $d blocked"; fi
done
if probe tools; then echo "ok    tools reached $URL"; else echo "FAIL  tools blocked"; fail=1; fi
# Ollama host rule (demo overlay): only llm-client="true" pods open ollama:11434.
# Needs something listening on the host's port 11434 (Ollama, or any HTTP server).
if kubectl get svc -n "$NS" ollama >/dev/null 2>&1; then
  # sleep: kube-router adds a new pod to the policy a few seconds after it starts; probing
  # at once lets the unlabelled pod through (measured on k3d) and fakes a FAIL.
  hit() { kubectl run "np-$1" -n "$NS" --rm -i --restart=Never --quiet --image=busybox:1.36.1 \
    --labels="llm-client=$2" -- sh -c 'sleep 15; wget -q -T 5 -O /dev/null http://ollama:11434/' >/dev/null 2>&1; }
  if hit llm true; then echo "ok    llm-client reached ollama"; else echo "FAIL  llm-client blocked from ollama"; fail=1; fi
  if hit other false; then echo "FAIL  unlabelled pod reached ollama"; fail=1; else echo "ok    unlabelled pod blocked from ollama"; fi
fi
exit $fail
