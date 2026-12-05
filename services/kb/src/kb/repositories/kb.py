"""The only module in kb that talks to Postgres. Read-only: M6i writes cards and chunks."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from contracts import SearchFilters


def vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def _where(f: SearchFilters) -> tuple[str, list[Any]]:
    sql, args = ["TRUE"], []
    if f.source:
        sql.append("c.source = ANY(%s)")
        args.append(list(f.source))
    if f.niche:
        sql.append("c.niche_id = ANY(%s)")
        args.append(list(f.niche))
    if f.date_from:
        sql.append("c.published_at >= %s")
        args.append(f.date_from)
    if f.date_to:
        sql.append("c.published_at <= %s")
        args.append(f.date_to)
    if f.kind and len(set(f.kind)) == 1:
        sql.append("c.is_complaint = %s")
        args.append(f.kind[0] == "complaint")
    return " AND ".join(sql), args


# With WHERE filters an HNSW scan can stop before it finds k matching rows; pgvector 0.8's
# iterative scan keeps going until it has enough (filters must not silently shrink results).
SET_HNSW = "SET hnsw.ef_search = 100; SET hnsw.iterative_scan = relaxed_order"

ROW = ("SELECT c.chunk_id, c.card_id, c.text, c.source, k.url FROM chunks c "
       "JOIN cards k ON k.id = c.card_id")


class KbRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool

    async def ping(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1 FROM chunks LIMIT 1")

    async def index_ver(self) -> int:
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT value FROM kb_meta WHERE key = 'index_ver'")).fetchone()
        return int(row[0]) if row else 0

    async def vector_top(self, q: list[float], f: SearchFilters, n: int) -> list[dict[str, Any]]:
        where, args = _where(f)
        async with self.pool.connection() as conn:
            await conn.execute(SET_HNSW)
            cur = conn.cursor(row_factory=dict_row)
            # Inner query keeps the HNSW index scan (ORDER BY the distance alone). relaxed_order
            # returns it only roughly sorted, so the outer query sorts strictly, with chunk_id
            # breaking ties: the same query always gives the same ranking.
            await cur.execute(
                "WITH r AS MATERIALIZED (SELECT c.chunk_id, c.card_id, c.text, c.source, k.url, "
                "c.embedding <=> %s::vector AS d FROM chunks c JOIN cards k ON k.id = c.card_id "
                f"WHERE {where} ORDER BY c.embedding <=> %s::vector LIMIT %s) "
                "SELECT chunk_id, card_id, text, source, url FROM r ORDER BY d, chunk_id",
                [vec(q), *args, vec(q), n])
            return await cur.fetchall()

    async def keyword_top(self, query: str, f: SearchFilters, n: int) -> list[dict[str, Any]]:
        """OR of the query's words: a natural-language query rarely has every word in one
        chunk, and ts_rank_cd still ranks chunks with more of them higher."""
        words = re.findall(r"[A-Za-z0-9+#]+", query)
        if not words:
            return []
        query = " or ".join(words)
        where, args = _where(f)
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(
                f"{ROW}, websearch_to_tsquery('english', %s) q WHERE c.tsv @@ q AND {where} "
                "ORDER BY ts_rank_cd(c.tsv, q) DESC, c.chunk_id LIMIT %s", [query, *args, n])
            return await cur.fetchall()

    async def chunks(self, ids: list[str]) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(f"{ROW} WHERE c.chunk_id = ANY(%s)", [ids])
            return await cur.fetchall()

    async def card(self, card_id: str) -> dict[str, Any] | None:
        async with self.pool.connection() as conn:
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(
                "SELECT id, name, summary, problem, customer, niche_tags, stage, funding_usd, "
                "source, url, published_at, fetched_at, text, is_product, is_complaint, niche_id, "
                "(SELECT coalesce(array_agg(DISTINCT platform), '{}') FROM card_sources s "
                " WHERE s.card_id = cards.id) AS platforms FROM cards WHERE id = %s", [card_id])
            return await cur.fetchone()

    async def similar(self, q: list[float], k: int, products_only: bool) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            await conn.execute(SET_HNSW)
            cur = conn.cursor(row_factory=dict_row)
            await cur.execute(
                "SELECT id AS card_id, name, url, source, customer, is_product, "
                "1 - (embedding <=> %s::vector) AS cosine FROM cards "
                "WHERE embedding IS NOT NULL AND (%s = false OR is_product) "
                "ORDER BY embedding <=> %s::vector LIMIT %s",
                [vec(q), products_only, vec(q), k])
            return await cur.fetchall()

    async def stats(self, today: date) -> dict[str, Any]:
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT source, count(*), "
                "percentile_cont(0.5) WITHIN GROUP (ORDER BY %s - published_at), "
                "percentile_cont(0.9) WITHIN GROUP (ORDER BY %s - published_at) "
                "FROM cards GROUP BY source", [today, today])).fetchall()
            niches = await (await conn.execute(
                "SELECT niche_id, count(*) FROM cards WHERE niche_id IS NOT NULL "
                "GROUP BY niche_id")).fetchall()
        return {
            "sources": {s: {"count": n, "age_p50_days": float(p50 or 0),
                            "age_p90_days": float(p90 or 0)} for s, n, p50, p90 in rows},
            "niches": {str(i): n for i, n in niches},
        }
