from __future__ import annotations

import json
import logging

import httpx

GROQ = "api.groq.com/openai/v1/chat/completions"
OK = {"choices": [{"message": {"content": '{"score": 3}'}}],
      "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}


def _llm(client, **kw):
    body = {"role": "scorer", "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": "score this"}], **kw}
    return client.post("/llm", json=body)


def test_no_key_means_503_not_crash(make_client):
    r = _llm(make_client(groq_key=None))
    assert r.status_code == 503 and r.json()["error"] == "llm_unconfigured"


def test_unknown_model_refused(make_client):
    r = _llm(make_client(), model="gpt-9")
    assert r.status_code == 400 and r.json()["error"] == "model_not_allowed"


def test_success_counts_tokens_and_cost(make_client, upstream):
    upstream.on(GROQ, httpx.Response(200, json=OK))
    r = _llm(make_client())
    assert r.status_code == 200
    body = r.json()
    assert body["content"] == '{"score": 3}'
    assert (body["tokens_in"], body["tokens_out"]) == (1000, 100)
    assert abs(body["cost_usd"] - (1000 * 0.33 + 100 * 0.71) / 1e6) < 1e-12


def test_reasoning_effort_from_models_yaml_is_sent(make_client, upstream):
    upstream.on(GROQ, httpx.Response(200, json=OK))
    assert _llm(make_client()).status_code == 200
    sent = json.loads(upstream.requests[-1].content)
    assert sent["reasoning_effort"] == "low"


def test_429_honours_retry_after_then_succeeds(make_client, upstream):
    answers = iter([httpx.Response(429, headers={"retry-after": "1.5"}),
                    httpx.Response(200, json=OK)])
    upstream.on(GROQ, lambda _r: next(answers))
    c = make_client()
    assert _llm(c).status_code == 200
    assert c.sleeps == [1.5]


def test_persistent_429_gives_up_after_bounded_attempts(make_client, upstream):
    upstream.on(GROQ, httpx.Response(429, headers={"retry-after": "1"}))
    c = make_client()
    r = _llm(c)
    assert r.status_code == 429 and r.json()["error"] == "upstream_error"
    assert upstream.hits("/openai/v1/chat/completions") == 3


def test_retry_after_too_long_fails_fast(make_client, upstream):
    upstream.on(GROQ, httpx.Response(429, headers={"retry-after": "120"}))
    c = make_client()
    assert _llm(c).status_code == 429
    assert c.sleeps == [] and upstream.hits("/openai/v1/chat/completions") == 1


def test_key_sent_but_never_logged(make_client, upstream, caplog):
    upstream.on(GROQ, httpx.Response(200, json=OK))
    with caplog.at_level(logging.DEBUG):
        r = _llm(make_client())
    sent = next(q for q in upstream.requests if q.url.host == "api.groq.com")
    assert sent.headers["authorization"] == "Bearer gsk_test_SECRET"
    assert "SECRET" not in r.text and "SECRET" not in caplog.text


def test_health_and_ready(make_client):
    c = make_client()
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/ready").json() == {"status": "ready"}
