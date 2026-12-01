#!/usr/bin/env bash
# Load a kb snapshot into an empty, migrated kb database (compose).
# Usage: scripts/seed_snapshot.sh [file]
set -euo pipefail
cd "$(dirname "$0")/.."
IN="${1:-data/snapshot/kb.dump}"
docker compose exec -T postgres psql -U ideagate -d kb -qc "DELETE FROM kb_meta"
docker compose exec -T postgres pg_restore -U ideagate -d kb --data-only --disable-triggers \
  --single-transaction < "$IN"
docker compose exec -T postgres psql -U ideagate -d kb -tc "SELECT source, count(*) FROM cards GROUP BY 1"
