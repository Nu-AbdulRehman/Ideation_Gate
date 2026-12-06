from __future__ import annotations

from typing import Any

from psycopg import errors
from psycopg.types.json import Jsonb

from gateway.repositories.db import Pool, Row


class IdeaRepository:
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def create(self, idea_id: str, user_id: str, title: str, text: str,
                     source: str = "own") -> None:
        async with self.pool.connection() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO ideas (id, user_id, title, source) VALUES (%s, %s, %s, %s)",
                (idea_id, user_id, title, source),
            )
            await conn.execute(
                "INSERT INTO idea_versions (idea_id, version, text) VALUES (%s, 1, %s)",
                (idea_id, text),
            )

    async def owner(self, idea_id: str) -> str | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT user_id::text AS u FROM ideas WHERE id = %s",
                                     (idea_id,))
            row = await cur.fetchone()
            return row["u"] if row else None

    async def version(self, idea_id: str, version: int | None = None) -> Row | None:
        """One version (the latest when `version` is None)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT idea_id, version, text FROM idea_versions
                   WHERE idea_id = %s AND (%s::int IS NULL OR version = %s)
                   ORDER BY version DESC LIMIT 1""",
                (idea_id, version, version),
            )
            return await cur.fetchone()

    async def add_version(self, idea_id: str, parent: int, change: dict[str, object]) -> int | None:
        """Version n+1 copied from `parent` with the change recorded; None on a race."""
        async with self.pool.connection() as conn:
            try:
                cur = await conn.execute(
                    """INSERT INTO idea_versions (idea_id, version, text, parent_version,
                                                  change_applied)
                       SELECT %s, (SELECT max(version) + 1 FROM idea_versions
                                   WHERE idea_id = %s), text, version, %s
                       FROM idea_versions WHERE idea_id = %s AND version = %s
                       RETURNING version""",
                    (idea_id, idea_id, Jsonb(change), idea_id, parent),
                )
            except errors.UniqueViolation:
                return None
            row = await cur.fetchone()
            return int(row["version"]) if row else None

    async def list_for_user(self, user_id: str, limit: int, offset: int) -> list[Row]:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT i.id, i.title, i.source, i.created_at,
                          v.version AS verdict_version, v.verdict, v.stability, v.score
                   FROM ideas i
                   LEFT JOIN LATERAL (
                       SELECT version, verdict, stability, score FROM verdicts
                       WHERE idea_id = i.id ORDER BY version DESC, created_at DESC LIMIT 1
                   ) v ON true
                   WHERE i.user_id = %s ORDER BY i.created_at DESC LIMIT %s OFFSET %s""",
                (user_id, limit, offset),
            )
            return await cur.fetchall()

    async def versions(self, idea_id: str) -> list[Row]:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT iv.version, iv.text, iv.parent_version, iv.change_applied,
                          iv.created_at, v.verdict, v.stability, v.score, v.confidence
                   FROM idea_versions iv
                   LEFT JOIN LATERAL (
                       SELECT verdict, stability, score, confidence FROM verdicts
                       WHERE idea_id = iv.idea_id AND version = iv.version
                       ORDER BY created_at DESC LIMIT 1
                   ) v ON true
                   WHERE iv.idea_id = %s ORDER BY iv.version""",
                (idea_id,),
            )
            return await cur.fetchall()

    async def card(self, idea_id: str, version: int) -> dict[str, Any] | None:
        """The saved verdict card of one version (M3 writes it into `structured`)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT structured FROM idea_versions WHERE idea_id = %s AND version = %s",
                (idea_id, version))
            row = await cur.fetchone()
        doc = None if row is None else row["structured"]
        if not isinstance(doc, dict) or "verdict" not in doc:
            return None
        # Not the verdict engine's input (profile and all): only what the screen shows.
        return {k: doc.get(k) for k in ("verdict", "evidence", "extras", "idea")}

    async def scores(self, idea_id: str, version: int) -> list[Row]:
        """Dimension scores of the latest verdict for one version."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                """SELECT d.dimension, d.score, d.confidence FROM dimension_scores d
                   WHERE d.verdict_id = (
                       SELECT id FROM verdicts WHERE idea_id = %s AND version = %s
                       ORDER BY created_at DESC LIMIT 1)
                   ORDER BY d.dimension""",
                (idea_id, version),
            )
            return await cur.fetchall()

    async def delete(self, idea_id: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM ideas WHERE id = %s", (idea_id,))

    async def delete_version(self, idea_id: str, version: int) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM idea_versions WHERE idea_id = %s AND version = %s",
                               (idea_id, version))
