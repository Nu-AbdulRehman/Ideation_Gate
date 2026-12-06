"""Everything M3 reads and writes outside its own memory: the `runs` row the gateway created,
`run_steps`, the verdict tables, per-version context, and the run's event stream
(M3 design §3, §5). Nothing else in this service touches Postgres or Redis."""

from __future__ import annotations

import json
from typing import Any, Protocol

from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis

TERMINAL = ("DONE", "FAILED", "STOPPED_BUDGET")
STREAM_MAXLEN = 2000
STREAM_TTL_S = 3600


class Store(Protocol):
    async def ping(self) -> None: ...
    async def run(self, run_id: str) -> dict[str, Any] | None: ...
    async def update_run(self, run_id: str, **fields: Any) -> None: ...
    async def step(self, run_id: str, step_id: int, state: str, agent: str | None,
                   status: str) -> None: ...
    async def idea_text(self, idea_id: str, version: int) -> str | None: ...
    async def structured(self, idea_id: str, version: int) -> dict[str, Any] | None: ...
    async def set_structured(self, idea_id: str, version: int, doc: dict[str, Any]) -> None: ...
    async def save_verdict(self, idea_id: str, version: int, run_id: str,
                           verdict: dict[str, Any]) -> int: ...
    async def emit(self, run_id: str, event: str, data: dict[str, Any]) -> None: ...
    async def fail_in_flight(self, reason: str) -> list[str]: ...
    async def create_generated(self, user_id: str, idea_id: str, run_id: str, title: str,
                               text: str, profile_version: int | None) -> None: ...


class PgStore:
    def __init__(self, dsn: str, redis_url: str) -> None:
        self.pool: AsyncConnectionPool[AsyncConnection[DictRow]] = AsyncConnectionPool(
            dsn, connection_class=AsyncConnection[DictRow], min_size=1, max_size=8, open=False,
            timeout=5.0, kwargs={"row_factory": dict_row, "autocommit": True})
        self.redis: Redis = Redis.from_url(redis_url)

    async def open(self) -> None:
        await self.pool.open()

    async def close(self) -> None:
        await self.pool.close()
        await self.redis.aclose()

    async def ping(self) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("SELECT 1")
        await self.redis.ping()

    async def run(self, run_id: str) -> dict[str, Any] | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id, user_id::text AS user_id, kind, idea_id, version, state, spent "
                "FROM runs WHERE id = %s", (run_id,))
            return await cur.fetchone()

    async def update_run(self, run_id: str, **fields: Any) -> None:
        """state, spent, result, pending_question, pending_approval. A key given as None
        clears the column; `finished_at` is set on a terminal state."""
        allowed = {"state", "spent", "result", "pending_question", "pending_approval"}
        if not fields or set(fields) - allowed:
            raise ValueError(f"cannot update {sorted(set(fields) - allowed)}")
        sets, args = [], []
        for k, v in fields.items():
            sets.append(f"{k} = %s")
            args.append(Jsonb(v) if k != "state" and v is not None else v)
        if fields.get("state") in TERMINAL:
            sets.append("finished_at = now()")
        args.append(run_id)
        async with self.pool.connection() as conn:
            # A finished run stays finished: a late write from an old task can't reopen it.
            await conn.execute(
                f"UPDATE runs SET {', '.join(sets)} WHERE id = %s "
                f"AND state NOT IN ('DONE', 'FAILED', 'STOPPED_BUDGET')", args)

    async def step(self, run_id: str, step_id: int, state: str, agent: str | None,
                   status: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO run_steps (run_id, step_id, state, agent, status)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (run_id, step_id)
                   DO UPDATE SET status = EXCLUDED.status,
                                 ended_at = CASE WHEN EXCLUDED.status = 'running'
                                                 THEN NULL ELSE now() END""",
                (run_id, step_id, state, agent, status))

    async def idea_text(self, idea_id: str, version: int) -> str | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT text FROM idea_versions WHERE idea_id = %s AND version = %s",
                (idea_id, version))
            row = await cur.fetchone()
            return None if row is None else str(row["text"])

    async def structured(self, idea_id: str, version: int) -> dict[str, Any] | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT structured FROM idea_versions WHERE idea_id = %s AND version = %s",
                (idea_id, version))
            row = await cur.fetchone()
            doc = None if row is None else row["structured"]
            return doc if isinstance(doc, dict) else None

    async def set_structured(self, idea_id: str, version: int, doc: dict[str, Any]) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "UPDATE idea_versions SET structured = %s WHERE idea_id = %s AND version = %s",
                (Jsonb(doc), idea_id, version))

    async def save_verdict(self, idea_id: str, version: int, run_id: str,
                           verdict: dict[str, Any]) -> int:
        async with self.pool.connection() as conn, conn.transaction():
            cur = await conn.execute(
                """INSERT INTO verdicts (idea_id, version, run_id, verdict, stability, score,
                       confidence, gates, weights, thresholds, weakest_dimension,
                       what_would_make_go, sensitivity, versions)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (idea_id, version, run_id, verdict["verdict"], verdict.get("stability"),
                 verdict.get("score"), verdict["confidence"], Jsonb(verdict["gates"]),
                 Jsonb(verdict["weights"]), Jsonb(verdict["thresholds"]),
                 verdict.get("weakest_dimension"), Jsonb(verdict.get("what_would_make_go", [])),
                 Jsonb(verdict.get("sensitivity", {})), Jsonb(verdict["versions"])))
            row = await cur.fetchone()
            assert row is not None
            vid = int(row["id"])
            for s in verdict["scores"]:
                await conn.execute(
                    """INSERT INTO dimension_scores (verdict_id, dimension, score, confidence,
                           evidence_ids, features, reason, rubric_version, model)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (vid, s["dimension"], s["score"], s["confidence"], s["evidence_ids"],
                     Jsonb(s.get("features") or {}), s.get("reason", ""), s["rubric_version"],
                     s["model"]))
            return vid

    async def emit(self, run_id: str, event: str, data: dict[str, Any]) -> None:
        key = f"run:{run_id}:events"
        await self.redis.xadd(key, {"event": event, "data": json.dumps(data, default=str)},
                              maxlen=STREAM_MAXLEN, approximate=True)
        await self.redis.expire(key, STREAM_TTL_S)

    async def create_generated(self, user_id: str, idea_id: str, run_id: str, title: str,
                               text: str, profile_version: int | None) -> None:
        """A Discover survivor becomes an idea of the user's (source 'generated', version 1) with
        its own Validate run row, so it shows up in History like any other (U3)."""
        async with self.pool.connection() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO ideas (id, user_id, title, source) VALUES (%s, %s, %s, 'generated')",
                (idea_id, user_id, title[:80]))
            await conn.execute(
                "INSERT INTO idea_versions (idea_id, version, text) VALUES (%s, 1, %s)",
                (idea_id, text))
            await conn.execute(
                "INSERT INTO runs (id, user_id, kind, idea_id, version, state, profile_version) "
                "VALUES (%s, %s, 'validate', %s, 1, 'PENDING', %s)",
                (run_id, user_id, idea_id, profile_version))

    async def fail_in_flight(self, reason: str) -> list[str]:
        """After a restart no task is running: runs still moving are marked FAILED, honestly
        (they can't be resumed: their context lived in the old process)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """UPDATE runs SET state = 'FAILED', finished_at = now(),
                          pending_question = NULL, pending_approval = NULL,
                          result = %s
                   WHERE kind IN ('validate', 'challenge', 'whatif', 'discover')
                     AND state NOT IN ('DONE', 'FAILED', 'STOPPED_BUDGET')
                   RETURNING id""", (Jsonb({"error": reason}),))
            ids = [r["id"] for r in await cur.fetchall()]
        for run_id in ids:  # an open event stream must end, or the user's page waits forever
            await self.emit(run_id, "error", {"state": "FAILED", "message": reason})
        return ids
