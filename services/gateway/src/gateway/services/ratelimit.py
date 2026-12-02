"""Per-IP, per-user and run-start limits (M1 design §7). A Redis outage fails closed for
run starts (they cost money) and open for everything else (reads stay available)."""

from __future__ import annotations

import logging

from gateway.repositories.redis_store import RedisStore
from gateway.services.errors import ServiceError

log = logging.getLogger("gateway.ratelimit")
RUN_STARTS = {"/discover", "/validate"}
EXEMPT = {"/health", "/ready", "/metrics"}


class RateLimiter:
    def __init__(self, store: RedisStore, user_per_min: int, ip_per_min: int,
                 runs_per_min: int) -> None:
        self.store = store
        self.user_per_min = user_per_min
        self.ip_per_min = ip_per_min
        self.runs_per_min = runs_per_min

    async def check(self, method: str, path: str, ip: str, user_id: str | None) -> float:
        """Seconds the caller must wait (0 = allowed)."""
        if path in EXEMPT:
            return 0.0
        run_start = method == "POST" and path in RUN_STARTS
        scopes = [(f"ip:{ip}", self.ip_per_min)]
        if user_id:
            scopes.append((f"user:{user_id}", self.user_per_min))
        if run_start:
            scopes.append((f"runs:{user_id or ip}", self.runs_per_min))
        try:
            waits = [await self.store.hit(scope, limit) for scope, limit in scopes]
        except Exception as exc:
            if run_start:
                raise ServiceError(503, "rate_limit_unavailable",
                                   "can't start runs right now; try again shortly") from exc
            log.warning("rate limiter unavailable; allowing read")
            return 0.0
        return max(waits)
