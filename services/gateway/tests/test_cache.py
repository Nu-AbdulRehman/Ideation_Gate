"""M2 cache rules (CLAUDE.md §1.11). No database needed."""

from __future__ import annotations

import fakeredis
import pytest

from gateway.repositories.redis_store import RedisStore
from gateway.services.cache import VerdictCache, cacheable, verdict_key

BASE = dict(idea_id="idea_1", version=2, profile_ver=3, rubric_set="r1", weights_ver="w1",
            engine_ver="m11@v1")


@pytest.mark.parametrize("field,new", [("version", 3), ("profile_ver", 4), ("rubric_set", "r2"),
                                       ("weights_ver", "w2"), ("engine_ver", "m11@v2")])
def test_key_changes_with_every_version(field, new):
    assert verdict_key(**BASE) != verdict_key(**{**BASE, field: new})


@pytest.mark.parametrize("result,ok", [
    ({"verdict": {"verdict": "GO"}}, True),
    ({"verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}}, True),
    ({"verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}, "source_outage": True}, False),
    ({"verdict": {"verdict": "GO"}, "validation_failed": True}, False),
    ({"verdict": {"verdict": "GO"}, "fallback_errored": True}, False),
    ({"error": "boom"}, False),
])
def test_never_cache_rules(result, ok):
    assert cacheable(result) is ok


async def test_round_trip_and_rule_change_misses():
    store = RedisStore(fakeredis.FakeAsyncRedis())
    v1 = VerdictCache(store, "r1", "w1", "m11@v1")
    assert await v1.put("idea_1", 1, 1, {"verdict": {"verdict": "GO"}})
    assert await v1.get("idea_1", 1, 1) == {"verdict": {"verdict": "GO"}}
    assert await VerdictCache(store, "r2", "w1", "m11@v1").get("idea_1", 1, 1) is None


async def test_cache_outage_is_a_miss():
    class Down(RedisStore):
        async def get_json(self, key):
            raise ConnectionError("down")

    cache = VerdictCache(Down(fakeredis.FakeAsyncRedis()), "r1", "w1", "e1")
    assert await cache.get("idea_1", 1, 1) is None


async def test_challenge_drops_and_blocks_the_old_verdict():
    store = RedisStore(fakeredis.FakeAsyncRedis())
    cache = VerdictCache(store, "r1", "w1", "m11@v1")
    old = {"verdict": {"verdict": "GO"}}
    assert await cache.put("idea_1", 2, 1, old)
    assert await cache.put("idea_1", 2, 5, old)  # another profile version, same idea version
    assert await cache.put("idea_1", 3, 1, old)  # another idea version is untouched
    await cache.mark_challenged("idea_1", 2)
    assert await cache.get("idea_1", 2, 1) is None
    assert await cache.get("idea_1", 2, 5) is None
    assert not await cache.put("idea_1", 2, 1, old)  # re-reading the validate run can't re-cache
    assert await cache.get("idea_1", 3, 1) == old


async def test_stale_write_racing_a_challenge_is_never_served():
    # Another gateway replica passed the put() check just before the challenge, then wrote.
    store = RedisStore(fakeredis.FakeAsyncRedis())
    cache = VerdictCache(store, "r1", "w1", "m11@v1")
    await cache.mark_challenged("idea_1", 2)
    await store.put_json(cache.key("idea_1", 2, 1), {"verdict": {"verdict": "GO"}}, 60)
    assert await cache.get("idea_1", 2, 1) is None


async def test_challenge_mark_survives_a_cache_outage():
    class Down(RedisStore):
        async def put_json(self, key, value, ttl):
            raise ConnectionError("down")

    await VerdictCache(Down(fakeredis.FakeAsyncRedis()), "r1", "w1", "e1").mark_challenged("i", 1)
