from __future__ import annotations

from psycopg import errors

from gateway.repositories.db import Pool, Row


class UserRepository:
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def create(self, email: str, pw_hash: str) -> str | None:
        """Return the new user id, or None if the email is taken."""
        async with self.pool.connection() as conn:
            try:
                cur = await conn.execute(
                    "INSERT INTO users (email, pw_hash) VALUES (%s, %s) RETURNING id::text",
                    (email, pw_hash),
                )
            except errors.UniqueViolation:
                return None
            row = await cur.fetchone()
            return str(row["id"]) if row else None

    async def by_email(self, email: str) -> Row | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT id::text AS id, pw_hash FROM users WHERE email = %s", (email,)
            )
            return await cur.fetchone()
