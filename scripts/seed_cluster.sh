#!/usr/bin/env bash
# Seed the cluster's kb database from a snapshot (decision 0006). Copies the dump into the
# Postgres pod first: piping 40 MB through `kubectl exec -i` hangs from Git Bash on Windows.
# A kb that already holds cards is refused (a data-only restore would hit duplicate keys);
# --replace empties the snapshot tables first and reloads them.
# Usage: scripts/seed_cluster.sh [dump=data/snapshot/kb.dump] [--replace]
set -euo pipefail
cd "$(dirname "$0")/.."
DUMP="data/snapshot/kb.dump"; REPLACE=0
for a in "$@"; do case "$a" in --replace) REPLACE=1 ;; *) DUMP="$a" ;; esac; done
[ -f "$DUMP" ] || { echo "no snapshot at $DUMP (download the Release asset)" >&2; exit 2; }
NS=idea-validator
TABLES="raw_items, scout_state, ingestion_runs, cards, card_sources, chunks, niches, niche_stats, gaps, kb_meta"
sql() { MSYS_NO_PATHCONV=1 kubectl exec -n "$NS" postgres-0 -- psql -U ideagate -d kb -tAc "$1"; }
kubectl wait --for=condition=Ready pod/postgres-0 -n "$NS" --timeout=180s
kubectl rollout status deploy/kb -n "$NS" --timeout=300s   # kb's initContainer creates the schema
n=$(sql "SELECT count(*) FROM cards")
if [ "$n" -gt 0 ] && [ "$REPLACE" = 0 ]; then
  echo "kb already holds $n cards; nothing changed. Pass --replace to wipe and reload." >&2; exit 1
fi
# kubectl cp reads "C:/..." as pod:path, so copy from inside the dump's folder.
(cd "$(dirname "$DUMP")" && MSYS_NO_PATHCONV=1 kubectl cp "$(basename "$DUMP")" "$NS/postgres-0:/var/run/postgresql/kb.dump")
# One transaction: the wipe is undone if the restore fails.
MSYS_NO_PATHCONV=1 kubectl exec -n "$NS" postgres-0 -- sh -c \
  "{ echo 'BEGIN; TRUNCATE $TABLES CASCADE;';
     if pg_restore --data-only --disable-triggers -f - /var/run/postgresql/kb.dump; then echo 'COMMIT;';
     else touch /var/run/postgresql/restore.failed; echo 'ROLLBACK;'; fi; } | psql -U ideagate -d kb -q -v ON_ERROR_STOP=1
   s=\$?; rm -f /var/run/postgresql/kb.dump
   [ -f /var/run/postgresql/restore.failed ] && s=4; rm -f /var/run/postgresql/restore.failed; exit \$s"
sql "SELECT source, count(*) FROM cards GROUP BY 1"
