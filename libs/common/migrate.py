"""Plain-SQL migrations (decision record 0004): files `NNNN_name.sql` applied once, in order,
in one transaction, under an advisory lock so two migrate Jobs can't race."""

from __future__ import annotations

from pathlib import Path

import psycopg

LOCK_ID = 4032


def apply(dsn: str, folder: Path) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
        for f in sorted(folder.glob("*.sql")):
            if f.name in done:
                continue
            conn.execute(f.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (f.name,))
            applied.append(f.name)
    return applied  # the `with` block commits on success and rolls back on error
