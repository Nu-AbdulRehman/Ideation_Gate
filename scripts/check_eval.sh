#!/usr/bin/env bash
# Nightly Jenkins stage (M14 design §4): run the four retrieval variants against the dev
# cluster's kb and fail if the chosen variant fell more than 0.02 below the committed full-kb
# measurement (eval/results/retrieval-2026-12-05-fullkb.json). The CI gate checks the frozen
# sample; this checks the live kb for drift (G§7). Needs kubectl access to the cluster.
# Usage: scripts/check_eval.sh
set -euo pipefail
cd "$(dirname "$0")/.."
NS=idea-validator
REF=eval/results/retrieval-2026-12-05-fullkb.json
kubectl rollout status deploy/kb -n "$NS" --timeout=120s >/dev/null
pf_log="$(mktemp)"; kubectl port-forward -n "$NS" svc/kb 18106:8000 >"$pf_log" 2>&1 &
pf=$!; trap 'kill $pf 2>/dev/null; rm -f "$pf_log"' EXIT
for _ in $(seq 30); do curl -fs localhost:18106/health >/dev/null 2>&1 && break; sleep 1; done
venv=.eval-venv
[ -d "$venv" ] || python3 -m venv "$venv"
"$venv/bin/pip" install -q -r eval/retrieval/requirements.txt httpx
"$venv/bin/python" eval/retrieval/run_eval.py --kb http://localhost:18106
latest="$(ls -t eval/results/retrieval-20*.json | grep -v fullkb | grep -v sample | head -1)"
"$venv/bin/python" - "$REF" "$latest" <<'PY'
import json, sys
ref = json.load(open(sys.argv[1]))["hybrid_rerank"]
now = json.load(open(sys.argv[2]))["hybrid_rerank"]
bad = {k: (ref[k], now[k]) for k in ref if now[k] < ref[k] - 0.02}
for k in ref:
    print(f"{k}: reference {ref[k]:.3f}  now {now[k]:.3f}")
if bad:
    print("EVAL FAIL: fell more than 0.02 below the reference:", bad)
    sys.exit(1)
print("eval ok: no drift")
PY
