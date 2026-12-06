from __future__ import annotations

import asyncio
import json

import pytest
from conftest import PROFILE, login, sql

IDEA = "A study planner that turns a course syllabus into weekly tasks."
VERDICT = {"verdict": {"verdict": "GO", "score": 72.0}}


def _validate(c, **body):
    return c.post("/validate", json=body or {"idea_text": IDEA})


def test_validate_needs_profile(make_client, upstream):
    c = make_client()
    login(c, profile=False)
    assert _validate(c).json()["error"] == "profile_required"
    assert upstream.requests == []


def test_validate_checks_input_then_hands_to_orchestrator(make_client, upstream, dsn):
    c = make_client()
    uid = login(c)
    r = _validate(c)
    assert r.status_code == 202
    body = r.json()
    assert upstream.paths() == ["critic/input-rail", "orchestrator/runs"]
    sent = upstream.requests[1][1]
    assert sent["run_id"] == body["run_id"] and sent["user_id"] == uid
    assert sent["idea_text"] == IDEA and sent["profile_version"] == 1
    state = sql(dsn, "SELECT state, kind FROM runs WHERE id = %s", (body["run_id"],))
    assert state == [("PENDING", "validate")]
    got = c.get(f"/runs/{body['run_id']}").json()
    assert got["state"] == "PENDING" and got["cache_hit"] is False


def test_blocked_input_starts_nothing(make_client, upstream, dsn):
    c = make_client()
    login(c)
    upstream.rail = "block"
    r = _validate(c)
    assert r.status_code == 422 and r.json() == {"error": "input_blocked", "message": "PII found"}
    assert "orchestrator/runs" not in upstream.paths()
    assert sql(dsn, "SELECT count(*) FROM ideas") == [(0,)]


def test_input_rail_down_fails_closed(make_client, upstream, dsn):
    c = make_client()
    login(c)
    upstream.rail = "down"
    assert _validate(c).status_code == 503
    assert sql(dsn, "SELECT count(*) FROM runs") == [(0,)]


def test_orchestrator_down_leaves_nothing_half_written(make_client, upstream, dsn):
    c = make_client()
    login(c)
    upstream.orch_status = 503
    r = _validate(c)
    assert r.status_code == 503 and r.json()["error"] == "orchestrator_unavailable"
    assert sql(dsn, "SELECT (SELECT count(*) FROM runs), (SELECT count(*) FROM ideas)") == [(0, 0)]


def test_run_ownership(make_client):
    a, b = make_client(), make_client()
    login(a, "a@x.io")
    login(b, "b@x.io")
    run_id = _validate(a).json()["run_id"]
    assert b.get(f"/runs/{run_id}").status_code == 403
    assert b.post(f"/runs/{run_id}/approve",
                  json={"approval_id": "ap1", "decision": "approve"}).status_code == 403
    assert a.get("/runs/run_doesnotexist").status_code == 404


def test_answer_passes_rail_and_wrong_state_is_409(make_client, upstream):
    c = make_client()
    login(c)
    run_id = _validate(c).json()["run_id"]
    upstream.orch_status = 409
    r = c.post(f"/runs/{run_id}/answer", json={"question_id": "q1", "answer": "students"})
    assert r.status_code == 409
    assert upstream.paths()[-2:] == ["critic/input-rail", f"orchestrator/runs/{run_id}/answer"]


def test_whatif_creates_next_version_and_rolls_back_on_failure(make_client, upstream, dsn):
    c = make_client()
    login(c)
    idea_id = _validate(c).json()["idea_id"]
    r = c.post(f"/ideas/{idea_id}/whatif", json={"version": 1, "change_index": 0})
    assert r.status_code == 202 and r.json()["new_version"] == 2
    assert upstream.requests[-1][1]["new_version"] == 2
    upstream.orch_status = 500
    assert c.post(f"/ideas/{idea_id}/whatif",
                  json={"version": 2, "change_index": 1}).status_code == 503
    versions = [v["version"] for v in c.get(f"/ideas/{idea_id}/versions").json()]
    assert versions == [1, 2]


def test_challenge_forwards_and_checks_version(make_client, upstream):
    c = make_client()
    login(c)
    idea_id = _validate(c).json()["idea_id"]
    body = {"version": 1, "dimension": "competition", "claim_index": 0}
    assert c.post(f"/ideas/{idea_id}/challenge", json=body).status_code == 202
    assert upstream.paths()[-1] == f"orchestrator/ideas/{idea_id}/challenge"
    assert c.post(f"/ideas/{idea_id}/challenge",
                  json={**body, "version": 7}).status_code == 404


def test_verdict_cache_hit_and_miss_after_profile_change(make_client, upstream, dsn):
    c = make_client()
    login(c)
    first = _validate(c).json()
    sql(dsn, "UPDATE runs SET state = 'DONE', result = %s WHERE id = %s",
        (json.dumps(VERDICT), first["run_id"]))
    assert c.get(f"/runs/{first['run_id']}").json()["state"] == "DONE"  # stores the verdict
    calls = len(upstream.requests)

    again = c.post("/validate", json={"idea_id": first["idea_id"]}).json()
    assert again["cache_hit"] is True and len(upstream.requests) == calls
    run = c.get(f"/runs/{again['run_id']}").json()
    assert run["result"] == VERDICT and run["cache_hit"] is True

    c.put("/profile", json={**PROFILE, "hours_per_week": 30})  # profile v2: new key
    third = c.post("/validate", json={"idea_id": first["idea_id"]}).json()
    assert third["cache_hit"] is False and upstream.paths()[-1] == "orchestrator/runs"


def test_insufficient_evidence_from_outage_is_not_cached(make_client, upstream, dsn):
    c = make_client()
    login(c)
    first = _validate(c).json()
    outage = {"verdict": {"verdict": "INSUFFICIENT_EVIDENCE"}, "source_outage": True}
    sql(dsn, "UPDATE runs SET state = 'DONE', result = %s WHERE id = %s",
        (json.dumps(outage), first["run_id"]))
    c.get(f"/runs/{first['run_id']}")
    assert c.post("/validate", json={"idea_id": first["idea_id"]}).json()["cache_hit"] is False


def test_sse_streams_in_order_stops_at_done_and_resumes(make_client, redis):
    c = make_client()
    login(c)
    run_id = _validate(c).json()["run_id"]
    key = f"run:{run_id}:events"

    async def add():
        ids = []
        for ev, data in [("step", {"agent": "intake"}), ("cost", {"usd": 0.01}),
                         ("done", {"verdict": "GO"}), ("step", {"late": True})]:
            ids.append((await redis.xadd(key, {"event": ev, "data": json.dumps(data)})).decode())
        return ids

    ids = asyncio.run(add())
    text = c.get(f"/runs/{run_id}/events").text
    events = [line[7:] for line in text.splitlines() if line.startswith("event: ")]
    assert events == ["step", "cost", "done"]  # stops at done; the late event is not sent
    resumed = c.get(f"/runs/{run_id}/events", headers={"Last-Event-ID": ids[0]}).text
    assert f"id: {ids[0]}" not in resumed and f"id: {ids[1]}" in resumed
    assert c.get(f"/runs/{run_id}/events",
                 headers={"Last-Event-ID": "x; DROP"}).status_code == 422


def test_sse_is_bounded_without_done(make_client):
    c = make_client(sse_max_seconds=0)
    login(c)
    run_id = _validate(c).json()["run_id"]
    assert c.get(f"/runs/{run_id}/events").status_code == 200  # returns, doesn't hang


def test_run_start_rate_limit(make_client):
    c = make_client(rate_runs_per_min=2)
    login(c)
    codes = [_validate(c).status_code for _ in range(3)]
    assert codes == [202, 202, 429]
    r = _validate(c)
    assert r.json()["error"] == "rate_limited" and int(r.headers["Retry-After"]) >= 1


def test_redis_down_fails_closed_for_run_starts_only(make_client, redis):
    c = make_client()
    login(c)

    async def broken(*_a, **_k):
        raise ConnectionError("redis down")

    c.app.state.limiter.store.hit = broken
    assert _validate(c).status_code == 503
    assert c.get("/ideas").status_code == 200


def test_history_versions_and_compare(make_client, dsn):
    c = make_client()
    login(c)
    idea_id = _validate(c).json()["idea_id"]
    c.post(f"/ideas/{idea_id}/whatif", json={"version": 1, "change_index": 0})
    for version, score in ((1, 2.0), (2, 3.0)):
        (vid,) = sql(dsn, "INSERT INTO verdicts (idea_id, version, verdict, score) "
                          "VALUES (%s, %s, 'PIVOT', 60) RETURNING id", (idea_id, version))[0]
        sql(dsn, "INSERT INTO dimension_scores (verdict_id, dimension, score, confidence, "
                 "evidence_ids, rubric_version, model) VALUES (%s, 'competition', %s, 0.7, "
                 "'{card_aaaaaaaa#c0}', 'competition@v1', 'm')", (vid, score))
    ideas = c.get("/ideas").json()
    assert ideas[0]["id"] == idea_id and ideas[0]["verdict"] == "PIVOT"
    versions = c.get(f"/ideas/{idea_id}/versions").json()
    assert [v["verdict"] for v in versions] == ["PIVOT", "PIVOT"]
    cmp = c.get("/compare", params={"a": f"{idea_id}:1", "b": f"{idea_id}:2"}).json()
    assert cmp["a"]["scores"]["competition"]["score"] == 2.0
    assert cmp["b"]["scores"]["competition"]["score"] == 3.0
    assert c.get("/compare", params={"a": "bad", "b": f"{idea_id}:2"}).status_code == 422


def test_card_returns_only_what_the_screen_shows_and_only_to_the_owner(make_client, dsn):
    a, b = make_client(), make_client()
    login(a, "a@x.io")
    login(b, "b@x.io")
    idea_id = _validate(a).json()["idea_id"]
    assert a.get(f"/ideas/{idea_id}/versions/1/card").status_code == 404  # nothing saved yet
    doc = {"verdict": {"verdict": "GO"}, "evidence": [{"id": "card_aaaaaaaa#c0"}],
           "extras": {"components": []}, "idea": {"title": "t"},
           "verdict_input": {"profile": {"hours_per_week": 10}}}
    sql(dsn, "UPDATE idea_versions SET structured = %s::jsonb WHERE idea_id = %s",
        (json.dumps(doc), idea_id))
    got = a.get(f"/ideas/{idea_id}/versions/1/card")
    assert got.status_code == 200 and got.json()["verdict"] == {"verdict": "GO"}
    assert "verdict_input" not in got.json()  # the engine's input (profile) is not exposed
    assert b.get(f"/ideas/{idea_id}/versions/1/card").status_code == 403


def test_compare_refuses_other_users_ideas(make_client):
    a, b = make_client(), make_client()
    login(a, "a@x.io")
    login(b, "b@x.io")
    idea_id = _validate(a).json()["idea_id"]
    assert b.get("/compare", params={"a": f"{idea_id}:1", "b": f"{idea_id}:1"}).status_code == 403
    assert b.get(f"/ideas/{idea_id}/versions").status_code == 403


def test_discover_rolls_back_when_orchestrator_refuses(make_client, upstream, dsn):
    c = make_client()
    login(c)
    upstream.orch_status = 500
    assert c.post("/discover", json={"niche": "edtech", "count": 3}).status_code == 503
    assert sql(dsn, "SELECT count(*) FROM runs") == [(0,)]
    upstream.orch_status = 202
    r = c.post("/discover", json={"niche": "edtech", "count": 3})
    assert r.status_code == 202 and upstream.requests[-1][1]["kind"] == "discover"


def test_short_jwt_secret_refused(dsn):
    import pytest
    from conftest import settings
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        settings(dsn, jwt_secret="short")


def test_a_quiet_block_is_no_events_not_an_outage():
    """A step longer than the XREAD block (e.g. a 48 s skeptic call) must keep the SSE stream
    open: redis-py's read timeout at the end of the block means "nothing new" (seen on k3d)."""
    from redis.exceptions import ConnectionError as RedisConnectionError
    from redis.exceptions import TimeoutError as RedisTimeout

    from gateway.repositories.redis_store import RedisStore

    class Stub:
        def __init__(self, exc: Exception) -> None:
            self.exc = exc

        async def xread(self, *_a, **_k):
            raise self.exc

    quiet = RedisStore(Stub(RedisTimeout("Timeout reading from redis:6379")))  # type: ignore[arg-type]
    assert asyncio.run(quiet.read_stream("run:x:events", "0-0", 5000)) == []
    down = RedisStore(Stub(RedisConnectionError("refused")))  # type: ignore[arg-type]
    with pytest.raises(RedisConnectionError):  # a real outage still ends the stream
        asyncio.run(down.read_stream("run:x:events", "0-0", 5000))
