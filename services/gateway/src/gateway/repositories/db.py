"""The only place the gateway touches Postgres connections (CLAUDE.md §3 layering)."""

from __future__ import annotations

from typing import Any

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

Row = dict[str, Any]
Pool = AsyncConnectionPool[AsyncConnection[DictRow]]


def make_pool(dsn: str) -> Pool:
    return AsyncConnectionPool(
        dsn, connection_class=AsyncConnection[DictRow], min_size=1, max_size=10, open=False,
        timeout=5.0, kwargs={"row_factory": dict_row, "autocommit": True},
    )


async def ping(pool: Pool) -> None:
    async with pool.connection() as conn:
        await conn.execute("SELECT 1")
