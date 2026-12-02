"""The only module in analyst's API path that talks to Postgres (reads M7 and M6 tables)."""

from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


def vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


class AnalystRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool

    async def _all(self, sql: str, args: list[Any]) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(sql, args)
            return await cur.fetchall()

    async def ping(self) -> None:
        await self._all("SELECT 1 FROM niches LIMIT 1", [])

    async def niches(self, profile_vec: list[float] | None, limit: int) -> list[dict[str, Any]]:
        if profile_vec is None:
            return await self._all(
                "SELECT id, name, size, trend_label, trend_slope, top_terms, NULL::float AS fit "
                "FROM niches ORDER BY size DESC, id LIMIT %s", [limit])
        return await self._all(
            "SELECT id, name, size, trend_label, trend_slope, top_terms, "
            "1 - (centroid <=> %s::vector) AS fit FROM niches "
            "ORDER BY centroid <=> %s::vector, id LIMIT %s",
            [vec(profile_vec), vec(profile_vec), limit])

    async def niche(self, niche_id: int) -> dict[str, Any] | None:
        rows = await self._all(
            "SELECT id, name, size, trend_label, trend_slope, top_terms FROM niches "
            "WHERE id = %s", [niche_id])
        return rows[0] if rows else None

    async def series(self, niche_id: int) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT month, launches, mentions FROM niche_stats WHERE niche_id = %s "
            "ORDER BY month", [niche_id])

    async def gaps(self, niche_id: int | None, limit: int) -> list[dict[str, Any]]:
        return await self._all(
            "SELECT id, niche_id, title, evidence_ids, n_sources, n_platforms, strength "
            "FROM gaps WHERE (%s::int IS NULL OR niche_id = %s) "
            "ORDER BY strength DESC, id LIMIT %s", [niche_id, niche_id, limit])

    async def evidence_cards(self, ids: list[str]) -> list[dict[str, Any]]:
        """Existing chunk ids among `ids`, with their card and every platform the card has."""
        return await self._all(
            "SELECT c.chunk_id, c.card_id, array_remove(array_agg(DISTINCT s.platform) || "
            "array_agg(DISTINCT k.source), NULL) AS platforms FROM chunks c "
            "JOIN cards k ON k.id = c.card_id LEFT JOIN card_sources s ON s.card_id = c.card_id "
            "WHERE c.chunk_id = ANY(%s) GROUP BY c.chunk_id, c.card_id", [ids])

    async def nearest_niche(self, v: list[float]) -> dict[str, Any] | None:
        rows = await self._all(
            "SELECT id, name, trend_label, trend_slope FROM niches "
            "ORDER BY centroid <=> %s::vector, id LIMIT 1", [vec(v)])
        return rows[0] if rows else None

    async def nearest_products(self, v: list[float], n: int) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            await conn.execute("SET hnsw.ef_search = 100; SET hnsw.iterative_scan = relaxed_order")
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(
                "SELECT id AS card_id, name, customer, 1 - (embedding <=> %s::vector) AS cosine "
                "FROM cards WHERE is_product AND embedding IS NOT NULL "
                "ORDER BY embedding <=> %s::vector, id LIMIT %s", [vec(v), vec(v), n])
            return await cur.fetchall()
