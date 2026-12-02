#!/usr/bin/env bash
# NetworkPolicy check (G§9.3, CLAUDE.md §1.7): a non-M5 pod must NOT reach the internet,
# the M5 tools pod must. Exits non-zero if either expectation fails. Screenshot its output.
set -uo pipefail
NS=idea-validator
URL="${1:-https://example.com}"
probe() { kubectl exec -n "$NS" "deploy/$1" -- python -c \
  "import httpx,sys; httpx.get('$URL', timeout=5); print('reached')" >/dev/null 2>&1; }
fail=0
for d in kb gateway scouts agentops analyst; do
  ready=$(kubectl get deploy -n "$NS" "$d" -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
  [ "${ready:-0}" -gt 0 ] || { echo "skip  $d (no ready pod)"; continue; }
  if probe "$d"; then echo "FAIL  $d reached $URL"; fail=1; else echo "ok    $d blocked"; fi
done
if probe tools; then echo "ok    tools reached $URL"; else echo "FAIL  tools blocked"; fail=1; fi
exit $fail
