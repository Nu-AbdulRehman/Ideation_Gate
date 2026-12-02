#!/usr/bin/env bash
# Seed the cluster's kb database from a snapshot (decision 0006). Copies the dump into the
# Postgres pod first: piping 40 MB through `kubectl exec -i` hangs from Git Bash on Windows.
# Usage: scripts/seed_cluster.sh [dump=data/snapshot/kb.dump]
set -euo pipefail
cd "$(dirname "$0")/.."
DUMP="${1:-data/snapshot/kb.dump}"
NS=idea-validator
kubectl wait --for=condition=Ready pod/postgres-0 -n "$NS" --timeout=180s
kubectl rollout status deploy/kb -n "$NS" --timeout=300s   # kb's initContainer creates the schema
MSYS_NO_PATHCONV=1 kubectl cp "$DUMP" "$NS/postgres-0:/var/run/postgresql/kb.dump"
MSYS_NO_PATHCONV=1 kubectl exec -n "$NS" postgres-0 -- sh -c \
  'psql -U ideagate -d kb -qc "DELETE FROM kb_meta" && pg_restore -U ideagate -d kb --data-only --disable-triggers --single-transaction /var/run/postgresql/kb.dump; s=$?; rm -f /var/run/postgresql/kb.dump; exit $s'
MSYS_NO_PATHCONV=1 kubectl exec -n "$NS" postgres-0 -- \
  psql -U ideagate -d kb -tc "SELECT source, count(*) FROM cards GROUP BY 1"
