"""The only module in scouts that talks to the `kb` database."""

from __future__ import annotations

import json
from typing import Any

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from scouts.sources.base import RawItem


class RawItemRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool

    async def ping(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1")

    async def upsert(self, items: list[RawItem]) -> int:
        """Insert new items; an existing (source, external_id) is left alone (idempotent)."""
        added = 0
        async with self.pool.connection() as conn, conn.cursor() as cur:
            for it in items:
                await cur.execute(
                    "INSERT INTO raw_items (source, external_id, kind, url, payload) "
                    "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (source, external_id) DO NOTHING",
                    (it.source, it.external_id, it.kind, it.url, Jsonb(it.payload)),
                )
                added += cur.rowcount
        return added

    async def get_cursor(self, scout: str) -> dict[str, Any]:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT cursor FROM scout_state WHERE scout = %s", (scout,))).fetchone()
        return dict(row[0]) if row else {}

    async def set_cursor(self, scout: str, cursor: dict[str, Any]) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO scout_state (scout, cursor) VALUES (%s, %s) ON CONFLICT (scout) "
                "DO UPDATE SET cursor = EXCLUDED.cursor, updated_at = now()",
                (scout, json.dumps(cursor)),
            )

    async def start_run(self, run_id: str, source: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ingestion_runs (run_id, kind, source) VALUES (%s, 'scout', %s)",
                (run_id, source),
            )

    async def finish_run(self, run_id: str, added: int, error: str | None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "UPDATE ingestion_runs SET added = %s, errors = %s, error = %s, "
                "finished_at = now() WHERE run_id = %s",
                (added, 1 if error else 0, error, run_id),
            )
