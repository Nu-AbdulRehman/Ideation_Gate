from __future__ import annotations

from gateway.repositories.db import Pool, Row

_COLS = "user_id::text AS user_id, version, skills, hours_per_week, weeks_available, " \
        "team_size, compute, goal, interests"


class ProfileRepository:
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    async def get(self, user_id: str) -> Row | None:
        async with self.pool.connection() as conn:
            cur = await conn.execute(f"SELECT {_COLS} FROM profiles WHERE user_id = %s",
                                     (user_id,))
            return await cur.fetchone()

    async def upsert(self, p: Row) -> Row:
        """Insert at version 1 or bump the version by one, atomically (M2 design §3)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                f"""INSERT INTO profiles (user_id, version, skills, hours_per_week,
                        weeks_available, team_size, compute, goal, interests)
                    VALUES (%(user_id)s, 1, %(skills)s, %(hours_per_week)s,
                        %(weeks_available)s, %(team_size)s, %(compute)s, %(goal)s,
                        %(interests)s)
                    ON CONFLICT (user_id) DO UPDATE SET
                        version = profiles.version + 1, skills = EXCLUDED.skills,
                        hours_per_week = EXCLUDED.hours_per_week,
                        weeks_available = EXCLUDED.weeks_available,
                        team_size = EXCLUDED.team_size, compute = EXCLUDED.compute,
                        goal = EXCLUDED.goal, interests = EXCLUDED.interests,
                        updated_at = now()
                    RETURNING {_COLS}""",
                p,
            )
            row = await cur.fetchone()
            assert row is not None
            return row
