#!/usr/bin/env bash
# Card-data snapshot (G§5): the kb tables, embeddings included, as one pg_dump file, so a
# fresh cluster is seeded in seconds instead of re-embedding for an hour (decision 0006).
# Usage: scripts/export_snapshot.sh [out-file]   (needs the compose Postgres running)
# Upload the file as a GitHub Release asset; never commit it.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-data/snapshot/kb.dump}"
mkdir -p "$(dirname "$OUT")"
docker compose exec -T postgres pg_dump -U ideagate -d kb --format=custom --data-only \
  -t raw_items -t scout_state -t ingestion_runs -t cards -t card_sources -t chunks \
  -t niches -t niche_stats -t gaps -t kb_meta > "$OUT"
ls -lh "$OUT"
