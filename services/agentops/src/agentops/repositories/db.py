"""SQL against the `app` database: traces_index (owned here) and verdicts (read only, M2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from psycopg_pool import AsyncConnectionPool

FINAL_STATES = {"DONE": "done", "FAILED": "failed", "STOPPED_BUDGET": "stopped_budget"}

UPSERT = """
INSERT INTO traces_index AS t (run_id, n_steps, cost_usd, latency_ms, tokens_in, tokens_out,
                               fallbacks, cache_hits, errors, status, first_ts, last_ts)
VALUES (%(run_id)s, %(n)s, %(cost)s, %(latency)s, %(tin)s, %(tout)s,
        %(fallbacks)s, %(cache_hits)s, %(errors)s, COALESCE(%(status)s, 'running'),
        %(first)s, %(last)s)
ON CONFLICT (run_id) DO UPDATE SET
    n_steps = t.n_steps + EXCLUDED.n_steps,
    cost_usd = t.cost_usd + EXCLUDED.cost_usd,
    latency_ms = t.latency_ms + EXCLUDED.latency_ms,
    tokens_in = t.tokens_in + EXCLUDED.tokens_in,
    tokens_out = t.tokens_out + EXCLUDED.tokens_out,
    fallbacks = t.fallbacks + EXCLUDED.fallbacks,
    cache_hits = t.cache_hits + EXCLUDED.cache_hits,
    errors = t.errors + EXCLUDED.errors,
    status = COALESCE(%(status)s, t.status),
    first_ts = LEAST(t.first_ts, EXCLUDED.first_ts),
    last_ts = GREATEST(t.last_ts, EXCLUDED.last_ts)
"""


def aggregate(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per-run sums for one batch. A decision record whose output names a final state
    (DONE, FAILED, STOPPED_BUDGET) sets the run's status."""
    runs: dict[str, dict[str, Any]] = {}
    for r in records:
        ts = datetime.fromisoformat(r["ts"])
        a = runs.setdefault(r["run_id"], {
            "run_id": r["run_id"], "n": 0, "cost": 0.0, "latency": 0.0, "tin": 0, "tout": 0,
            "fallbacks": 0, "cache_hits": 0, "errors": 0, "status": None,
            "first": ts, "last": ts,
        })
        a["n"] += 1
        a["cost"] += r.get("cost_usd") or 0
        a["latency"] += r.get("latency_ms") or 0
        a["tin"] += r.get("tokens_in") or 0
        a["tout"] += r.get("tokens_out") or 0
        a["fallbacks"] += bool(r.get("fallback"))
        a["cache_hits"] += bool(r.get("cache_hit"))
        a["errors"] += r.get("error") is not None
        a["first"] = min(a["first"], ts)
        a["last"] = max(a["last"], ts)
        out = r.get("output")
        if r.get("kind") == "decision" and isinstance(out, dict):
            state = FINAL_STATES.get(str(out.get("state", "")))
            if state:
                a["status"] = state
    return list(runs.values())


class Db:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self.pool = pool

    async def ping(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1")

    async def upsert_index(self, records: list[dict[str, Any]]) -> None:
        rows = aggregate(records)
        async with self.pool.connection() as conn:
            for row in rows:
                await conn.execute(UPSERT, row)

    async def _status_sql(self, conn: Any) -> tuple[str, str]:
        """A run's status: M2's `runs.state` when the gateway's table is there (M3 records the
        end state there, not in a trace), else what the traces said."""
        cur = await conn.execute("SELECT to_regclass('runs') IS NOT NULL")
        row = await cur.fetchone()
        if row and row[0]:
            return ("FROM traces_index t LEFT JOIN runs r ON r.id = t.run_id",
                    "COALESCE(lower(r.state), t.status)")
        return ("FROM traces_index t", "t.status")

    async def runs_by_status(self) -> dict[str, int]:
        async with self.pool.connection() as conn:
            src, status = await self._status_sql(conn)
            cur = await conn.execute(f"SELECT {status}, count(*) {src} GROUP BY 1")
            return {s: int(n) for s, n in await cur.fetchall()}

    async def mean_cost_done(self) -> tuple[float | None, int]:
        async with self.pool.connection() as conn:
            src, status = await self._status_sql(conn)
            cur = await conn.execute(
                f"SELECT avg(t.cost_usd), count(*) {src} WHERE {status} = 'done'")
            row = await cur.fetchone()
        avg, n = row if row else (None, 0)
        return (float(avg) if avg is not None else None), int(n)

    async def recent_verdicts(self, limit: int = 100) -> list[str]:
        """Newest first. `verdicts` is M2's table; absent until the gateway migrates."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT to_regclass('verdicts') IS NOT NULL")
            row = await cur.fetchone()
            if not row or not row[0]:
                return []
            cur = await conn.execute(
                "SELECT verdict FROM verdicts ORDER BY created_at DESC LIMIT %s", (limit,))
            return [str(v) for (v,) in await cur.fetchall()]
