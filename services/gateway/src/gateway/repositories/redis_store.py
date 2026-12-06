"""Redis access for the gateway: verdict cache, rate-limit windows, run event streams.
Redis holds cache entries only, each with a TTL (D§4 M2)."""

from __future__ import annotations

import json
import math
import time
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import TimeoutError as RedisTimeout

StreamEntry = tuple[str, dict[str, str]]


class RedisStore:
    def __init__(self, redis: Redis) -> None:
        self.r = redis
        self.clock = time.time  # replaceable in tests

    async def ping(self) -> None:
        await self.r.ping()

    async def get_json(self, key: str) -> Any:
        raw = await self.r.get(key)
        return json.loads(raw) if raw else None

    async def put_json(self, key: str, value: Any, ttl: int) -> None:
        await self.r.set(key, json.dumps(value, sort_keys=True), ex=ttl)

    async def exists(self, key: str) -> bool:
        return bool(await self.r.exists(key))

    async def delete_matching(self, pattern: str) -> int:
        keys = [k async for k in self.r.scan_iter(match=pattern, count=200)]
        return int(await self.r.delete(*keys)) if keys else 0

    async def hit(self, scope: str, limit: int, window_s: int = 60) -> float:
        """Count one request in a fixed window; 0 if allowed, else seconds to wait.
        ponytail: fixed window allows 2×limit at an edge; sliding log if that matters."""
        now = self.clock()
        idx = math.floor(now / window_s)
        key = f"rl:{scope}:{idx}"
        n = await self.r.incr(key)
        if n == 1:
            await self.r.expire(key, window_s + 1)
        return 0.0 if n <= limit else (idx + 1) * window_s - now

    async def read_stream(self, key: str, last_id: str, block_ms: int) -> list[StreamEntry]:
        try:
            res: Any = await self.r.xread({key: last_id}, count=100, block=block_ms)
        except RedisTimeout:
            # The block ended with nothing new: redis-py can time the socket read out at the
            # same moment the server's empty reply is due (measured on k3d, redis-py 8.2). That
            # is "no events yet", not an outage; ending the SSE stream here made the UI replay
            # every step after any quiet step longer than the block.
            return []
        out: list[StreamEntry] = []
        for _stream, entries in res or []:
            for eid, fields in entries:
                out.append((_s(eid), {_s(k): _s(v) for k, v in fields.items()}))
        return out


def _s(v: Any) -> str:
    return v.decode() if isinstance(v, bytes) else str(v)
