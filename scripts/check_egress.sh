#!/usr/bin/env bash
# Static half of CLAUDE.md §1.7 (the NetworkPolicy is the enforcing half): no Python module
# outside M5 (services/tools) and the scouts, which only *name* the URLs they ask M5 to
# fetch, may contain an external http(s) host.
set -euo pipefail
cd "$(dirname "$0")/.."

hits=$(grep -rnE 'https?://[A-Za-z0-9.-]+\.(com|io|org|net|dev|ai|co)\b' \
  --include='*.py' libs services jobs 2>/dev/null \
  | grep -vE '^(services/tools/|services/scouts/)' \
  | grep -vE '/tests?/' || true)

if [ -n "$hits" ]; then
  echo "External hosts outside M5 (route them through POST /fetch or /llm):"
  echo "$hits"
  exit 1
fi
echo "egress check: ok"
