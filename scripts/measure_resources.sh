#!/usr/bin/env bash
# Requests and limits come from measurements, never guesses (G§9.1, CLAUDE.md §1.16).
# Samples `kubectl top pods` N times (while you drive load, e.g. smoke runs) and prints the
# peak CPU and memory per container, plus suggested values: request ≈ peak; memory limit
# ≈ 2x peak (OOM-kill margin), CPU limit ≈ 4x (CPU over the limit is throttled, not killed).
# Usage: scripts/measure_resources.sh [samples=12] [interval_s=10]   (paste into docs/report/resources.md)
set -euo pipefail
NS=idea-validator
N="${1:-12}"; EVERY="${2:-10}"
tmp="$(mktemp)"
for _ in $(seq "$N"); do
  kubectl top pods -n "$NS" --containers --no-headers >> "$tmp" || true
  sleep "$EVERY"
done
echo "| pod/container | peak CPU (m) | peak memory (Mi) | request | limit |"
echo "|---|---|---|---|---|"
awk '{
  key = $1 "/" $2; cpu = $3; mem = $4
  sub(/m$/, "", cpu); if (mem ~ /Gi$/) { sub(/Gi$/, "", mem); mem *= 1024 } else sub(/Mi$/, "", mem)
  if (cpu + 0 > c[key]) c[key] = cpu + 0
  if (mem + 0 > m[key]) m[key] = mem + 0
} END {
  for (k in c) {
    rc = (c[k] < 10 ? 10 : c[k]); rm = (m[k] < 32 ? 32 : m[k])
    printf "| %s | %d | %d | %dm / %dMi | %dm / %dMi |\n", k, c[k], m[k], rc, rm, rc * 4, rm * 2
  }
}' "$tmp" | sort
rm -f "$tmp"
