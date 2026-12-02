"""Redis is the only storage the tools service uses: response cache, robots cache,
rate-limit windows and per-run counters, all with a TTL (D§4 M2: Redis holds cache only)."""

from __future__ import annotations

import json
import math
import time
from typing import Any

from redis.asyncio import Redis


class Store:
    def __init__(self, redis: Redis) -> None:
        self.r = redis
        self.clock = time.time  # replaceable in tests

    async def ping(self) -> None:
        await self.r.ping()

    # --- response cache: fetch:{key} ---
    async def get_cached(self, key: str) -> dict[str, Any] | None:
        raw = await self.r.get(f"fetch:{key}")
        return json.loads(raw) if raw else None

    async def put_cached(self, key: str, value: dict[str, Any], ttl: int) -> None:
        await self.r.set(f"fetch:{key}", json.dumps(value), ex=ttl)

    # --- robots.txt cache: robots:{host} ---
    async def get_robots(self, host: str) -> str | None:
        raw = await self.r.get(f"robots:{host}")
        return raw.decode() if isinstance(raw, bytes) else raw

    async def put_robots(self, host: str, body: str, ttl: int) -> None:
        await self.r.set(f"robots:{host}", body, ex=ttl)

    # --- rate limit: rl:{scope}:{window} ---
    async def take(self, scope: str, rate: float, burst: int) -> float:
        """Fixed window of `burst` requests per burst/rate seconds (sustained rate = `rate`).
        Returns 0 if allowed now, else seconds until the next window opens.
        ponytail: fixed window allows 2×burst at a window edge; GCRA in Lua if that matters."""
        window = burst / rate
        now = self.clock()
        idx = math.floor(now / window)
        key = f"rl:{scope}:{idx}"
        n = await self.r.incr(key)
        if n == 1:
            await self.r.expire(key, math.ceil(window) + 1)
        if n <= burst:
            return 0.0
        return (idx + 1) * window - now

    # --- per-run budget counters: budget:{run_id}:{kind} ---
    async def count_run(self, run_id: str, kind: str) -> int:
        key = f"budget:{run_id}:{kind}"
        n = int(await self.r.incr(key))
        if n == 1:
            await self.r.expire(key, 86400)
        return n
