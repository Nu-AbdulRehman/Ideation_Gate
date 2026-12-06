"""Verdict cache with versioned keys (M2 design §4, CLAUDE.md §1.11).

The key carries the idea version, profile version, rubric set, weights and engine
versions, so a rule or profile change can never serve an old answer. Failed validations,
errored fallbacks and INSUFFICIENT_EVIDENCE caused by a source outage are never stored.
"""

from __future__ import annotations

from typing import Any

from gateway.repositories.redis_store import RedisStore

VERDICT_TTL_S = 7 * 86400


def verdict_key(idea_id: str, version: int, profile_ver: int, rubric_set: str,
                weights_ver: str, engine_ver: str) -> str:
    return f"verdict:{idea_id}:{version}:{profile_ver}:{rubric_set}:{weights_ver}:{engine_ver}"


def challenged_key(idea_id: str, version: int) -> str:
    return f"verdict-challenged:{idea_id}:{version}"


def cacheable(result: dict[str, Any]) -> bool:
    if not isinstance(result.get("verdict"), dict):
        return False
    if result.get("validation_failed") or result.get("fallback_errored"):
        return False
    return not (result["verdict"].get("verdict") == "INSUFFICIENT_EVIDENCE"
                and result.get("source_outage"))


class VerdictCache:
    def __init__(self, store: RedisStore, rubric_set: str, weights_ver: str,
                 engine_ver: str) -> None:
        self.store = store
        self.versions = (rubric_set, weights_ver, engine_ver)

    def key(self, idea_id: str, version: int, profile_ver: int) -> str:
        return verdict_key(idea_id, version, profile_ver, *self.versions)

    async def get(self, idea_id: str, version: int, profile_ver: int) -> dict[str, Any] | None:
        try:
            if await self.store.exists(challenged_key(idea_id, version)):
                return None  # a challenge rewrote this version's verdict
            value = await self.store.get_json(self.key(idea_id, version, profile_ver))
        except Exception:  # a cache outage is a miss, never a failed request
            return None
        return value if isinstance(value, dict) else None

    async def put(self, idea_id: str, version: int, profile_ver: int,
                  result: dict[str, Any]) -> bool:
        if not cacheable(result):
            return False
        try:
            if await self.store.exists(challenged_key(idea_id, version)):
                return False  # never re-cache the pre-challenge verdict
            await self.store.put_json(self.key(idea_id, version, profile_ver), result,
                                      VERDICT_TTL_S)
        except Exception:
            return False
        return True

    async def mark_challenged(self, idea_id: str, version: int) -> None:
        """A challenge rewrites this version's verdict (D§5.3): drop every cached entry for it
        and refuse to cache the old one again. A cache outage never fails the challenge."""
        try:
            await self.store.put_json(challenged_key(idea_id, version), 1, VERDICT_TTL_S)
            await self.store.delete_matching(f"verdict:{idea_id}:{version}:*")
        except Exception:
            return
