import asyncio
import logging
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from common import http
from common.app import make_app
from common.trace import TraceClient
from contracts import DimensionScore, EvidenceItem, TraceRecord


def _app(check=None):
    app = make_app("t", {"postgres": check} if check else None)

    @app.post("/echo/{item_id}")
    async def echo(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret=abc")

    return app


def test_health_touches_no_dependency():
    called = []

    async def check():
        called.append(1)

    c = TestClient(_app(check))
    assert c.get("/health").json() == {"status": "ok"}
    assert called == []


def test_ready_names_failing_dependency_without_details():
    async def down():
        raise ConnectionError("postgres://user:pw@db")

    r = TestClient(_app(down)).get("/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "not_ready", "dependency": "postgres", "error": "ConnectionError"}
    assert "pw" not in r.text


def test_ready_ok():
    async def up():
        return None

    assert TestClient(_app(up)).get("/ready").status_code == 200


def test_validation_error_does_not_echo_input():
    r = TestClient(_app()).post("/echo/not-a-number-private")
    assert r.status_code == 422
    assert "private" not in r.text


def test_unhandled_error_has_no_stack_trace():
    r = TestClient(_app(), raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.json() == {"error": "internal", "message": "internal error"}
    assert "secret" not in r.text and "Traceback" not in r.text


def test_metrics_use_route_template_not_raw_path():
    c = TestClient(_app())
    c.post("/echo/12345")
    body = c.get("/metrics").text
    assert 'route="/echo/{item_id}"' in body
    assert "12345" not in body


def _rec(i=0):
    return TraceRecord(run_id="r1", step_id=i, agent="a", kind="decision", ts=datetime.now(UTC))


async def test_trace_flushes_batch_to_agentops():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200)

    tc = TraceClient("http://agentops", batch_size=2,
                     client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    tc.emit(_rec(0))
    assert seen == []
    tc.emit(_rec(1))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert len(seen) == 1 and seen[0].url.path == "/trace"
    await tc.aclose()


async def test_trace_outage_falls_back_to_stdout(caplog):
    def handler(req):
        raise httpx.ConnectError("down")

    tc = TraceClient("http://agentops",
                     client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    tc.emit(_rec())
    with caplog.at_level(logging.INFO, logger="common.trace"):
        await tc.flush()  # must not raise
    assert any(getattr(r, "fields", {}).get("trace") for r in caplog.records)


async def test_http_retries_exactly_once():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503)

    c = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    r = await http.call(c, "GET", "http://x/", backoff_s=0)
    assert r.status_code == 503 and len(calls) == 2


async def test_http_does_not_retry_client_errors():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(404)

    c = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    await http.call(c, "GET", "http://x/", backoff_s=0)
    assert len(calls) == 1


def test_score_without_evidence_rejected():
    with pytest.raises(ValueError):
        DimensionScore(dimension="risk", score=3, confidence=0.5, rubric_version="r@v1", model="m")
    DimensionScore(dimension="risk", score=None, confidence=0, rubric_version="risk@v1", model="m")


def test_evidence_id_must_match_card():
    with pytest.raises(ValueError):
        EvidenceItem(evidence_id="card_aaaaaaaa#c0", card_id="card_bbbbbbbb", quote="q",
                     source="github", url="https://x.io", retrieved_at=datetime.now(UTC))


def test_ready_times_out_slow_dependency():
    async def hangs():
        await asyncio.sleep(10)

    r = TestClient(_app(hangs)).get("/ready")
    assert r.status_code == 503 and r.json()["error"] == "TimeoutError"


def test_metrics_count_crashed_requests():
    c = TestClient(_app(), raise_server_exceptions=False)
    c.get("/boom")
    assert 'route="/boom",status="500"' in c.get("/metrics").text


def test_trace_emit_without_loop_does_not_raise():
    tc = TraceClient(None, batch_size=1)
    tc.emit(_rec())  # no running loop here
    assert len(tc._buf) == 1


def test_httpx_request_urls_are_not_logged():
    from common.logs import setup_logging

    setup_logging("t")
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


def test_dimension_score_features_may_hold_lists_of_strings() -> None:
    from contracts import DimensionScore

    s = DimensionScore(dimension="feasibility", score=None, confidence=0,
                       features={"components": ["ui:M"], "effort_hours": 26.0, "x": None},
                       rubric_version="feasibility@v1", model="m")
    assert s.model_dump(mode="json")["features"]["components"] == ["ui:M"]
