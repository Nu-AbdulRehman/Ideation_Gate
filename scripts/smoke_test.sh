#!/usr/bin/env bash
# Post-deploy smoke test (G§8.2): every Deployment ready, every service's /health and
# /ready, then a user goes register -> login -> profile through the Ingress. Exits non-zero
# on the first failure, so Jenkins stops and nothing is promoted.
# Usage: scripts/smoke_test.sh [base_url=http://localhost:8080]
# TODO(Member 2, M3): add "POST /validate on a replayed idea reaches DONE" once M3 exists.
set -euo pipefail
NS=idea-validator
BASE="${1:-http://localhost:8080}"
fail() { echo "SMOKE FAIL: $*" >&2; exit 1; }

for d in $(kubectl get deploy -n "$NS" -o jsonpath='{range .items[?(@.spec.replicas>0)]}{.metadata.name}{"\n"}{end}'); do
  kubectl rollout status "deploy/$d" -n "$NS" --timeout=120s >/dev/null || fail "$d not rolled out"
  port=$(kubectl get deploy "$d" -n "$NS" -o jsonpath='{.spec.template.spec.containers[0].ports[0].containerPort}')
  case "$port" in 8000|8080) ;; *) echo "ok  $d rolled out (no HTTP probe)"; continue;; esac
  for path in health ready; do
    kubectl exec -n "$NS" "deploy/$d" -- sh -c "wget -qO- http://127.0.0.1:$port/$path >/dev/null 2>&1 || python -c \"import urllib.request as u; u.urlopen('http://127.0.0.1:$port/$path', timeout=5)\"" \
      >/dev/null 2>&1 || fail "$d /$path"
  done
  echo "ok  $d /health /ready"
done

jar="$(mktemp)"; trap 'rm -f "$jar"' EXIT
email="smoke-$(date +%s)@example.org"; pw="smoke-$(date +%s)-pass"
code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/auth/register" \
  -H 'content-type: application/json' -d "{\"email\":\"$email\",\"password\":\"$pw\"}")
[ "$code" = 201 ] || fail "register answered $code"
code=$(curl -s -o /dev/null -w '%{http_code}' -c "$jar" -X POST "$BASE/api/auth/login" \
  -H 'content-type: application/json' -d "{\"email\":\"$email\",\"password\":\"$pw\"}")
[ "$code" = 200 ] || fail "login answered $code"
code=$(curl -s -o /dev/null -w '%{http_code}' -b "$jar" -X PUT "$BASE/api/profile" \
  -H 'content-type: application/json' -d '{"skills":["python"],"hours_per_week":10,"weeks_available":12,"team_size":2,"compute":"laptop","goal":"portfolio","interests":["education"]}')
[ "$code" = 200 ] || fail "profile PUT answered $code"
echo "ok  register -> login -> profile through the Ingress"
