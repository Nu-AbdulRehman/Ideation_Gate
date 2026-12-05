#!/usr/bin/env bash
# Load a kb snapshot into the migrated compose kb database (decision 0006).
# A kb that already holds cards is refused; --replace empties the snapshot tables and reloads.
# Usage: scripts/seed_snapshot.sh [file=data/snapshot/kb.dump] [--replace]
set -euo pipefail
cd "$(dirname "$0")/.."
IN="data/snapshot/kb.dump"; REPLACE=0
for a in "$@"; do case "$a" in --replace) REPLACE=1 ;; *) IN="$a" ;; esac; done
[ -f "$IN" ] || { echo "no snapshot at $IN (download the Release asset)" >&2; exit 2; }
TABLES="raw_items, scout_state, ingestion_runs, cards, card_sources, chunks, niches, niche_stats, gaps, kb_meta"
n=$(docker compose exec -T postgres psql -U ideagate -d kb -tAc "SELECT count(*) FROM cards")
if [ "$n" -gt 0 ] && [ "$REPLACE" = 0 ]; then
  echo "kb already holds $n cards; nothing changed. Pass --replace to wipe and reload." >&2; exit 1
fi
# One transaction: the wipe is undone if the restore fails.
docker compose exec -T postgres sh -c \
  "{ echo 'BEGIN; TRUNCATE $TABLES CASCADE;';
     if pg_restore --data-only --disable-triggers -f -; then echo 'COMMIT;';
     else touch /var/run/postgresql/restore.failed; echo 'ROLLBACK;'; fi; } | psql -U ideagate -d kb -q -v ON_ERROR_STOP=1
   s=\$?; [ -f /var/run/postgresql/restore.failed ] && s=4; rm -f /var/run/postgresql/restore.failed; exit \$s" < "$IN"
docker compose exec -T postgres psql -U ideagate -d kb -tc "SELECT source, count(*) FROM cards GROUP BY 1"
