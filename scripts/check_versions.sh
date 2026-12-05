#!/usr/bin/env bash
# The gateway's verdict cache key uses ENGINE_VERSION / WEIGHTS_VERSION from the `endpoints`
# ConfigMap. M11 stamps engine_version / weights_version from config/verdict.yaml on every
# verdict. If they drift, a rule change can serve cached old verdicts (CLAUDE.md §1.11).
set -euo pipefail
cd "$(dirname "$0")/.."
fail=0
for k in engine_version weights_version; do
  want=$(sed -n "s/^${k}: *//p" config/verdict.yaml)
  got=$(sed -n "s/^ *- ${k^^}=//p" k8s/base/kustomization.yaml)
  if [ -z "$want" ] || [ "$want" != "$got" ]; then
    echo "FAIL ${k}: config/verdict.yaml='${want}' but k8s endpoints ${k^^}='${got}'"; fail=1
  fi
done
[ $fail = 0 ] && echo "version check: ok"
exit $fail
