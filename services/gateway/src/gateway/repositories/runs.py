from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from gateway.repositories.db import Pool, Row


class RunRepository:
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def create(self, run_id: str, user_id: str, kind: str, state: str, *,
                     idea_id: str | None = None, version: int | None = None,
                     profile_version: int | None = None, result: Any = None,
                     cache_hit: bool = False) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO runs (id, user_id, kind, idea_id, version, state,
                                     profile_version, result, cache_hit, finished_at)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                           CASE WHEN %s IN ('DONE', 'FAILED') THEN now() END)""",
                (run_id, user_id, kind, idea_id, version, state, profile_version,
                 Jsonb(result) if result is not None else None, cache_hit, state),
            )

    async def set_state(self, run_id: str, state: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """UPDATE runs SET state = %s,
                   finished_at = CASE WHEN %s IN ('DONE', 'FAILED') THEN now() END
                   WHERE id = %s""",
                (state, state, run_id),
            )

    async def get(self, run_id: str) -> Row | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT id, user_id::text AS user_id, kind, idea_id, version, state, spent,
                          profile_version, result, pending_question, pending_approval,
                          cache_hit, created_at, finished_at
                   FROM runs WHERE id = %s""",
                (run_id,),
            )
            return await cur.fetchone()

    async def delete(self, run_id: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM runs WHERE id = %s", (run_id,))
