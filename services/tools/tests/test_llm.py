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


GEMINI = "generativelanguage.googleapis.com/v1beta/openai/chat/completions"


def test_gemini_provider_maps_the_role_model_and_uses_its_own_key(make_client, upstream):
    """hosted_provider: gemini sends the callers' gpt-oss id as the mapped Gemini id, with the
    Gemini key, and traces the provider (decision 0015). Groq is never called."""
    upstream.on(GEMINI, httpx.Response(200, json=OK))
    c = make_client(provider="gemini", gemini_key="gem_test_SECRET")
    r = _llm(c)
    assert r.status_code == 200 and r.json()["model"] == "gemini-3.5-flash-lite"
    sent = next(q for q in upstream.requests
                if q.url.host == "generativelanguage.googleapis.com")
    assert json.loads(sent.content)["model"] == "gemini-3.5-flash-lite"
    assert sent.headers["authorization"] == "Bearer gem_test_SECRET"
    assert json.loads(sent.content)["reasoning_effort"] == "low"
    assert not any(q.url.host == "api.groq.com" for q in upstream.requests)


def test_gemini_without_its_key_uses_the_groq_backup(make_client, upstream):
    """Groq is the backup (decision 0015): no Gemini key moves the call to Groq, and nothing
    is sent to Google."""
    upstream.on(GROQ, httpx.Response(200, json=OK))
    r = _llm(make_client(provider="gemini", gemini_key=None))  # groq key still set
    assert r.status_code == 200 and r.json()["model"] == "openai/gpt-oss-120b"
    assert not any(q.url.host == "generativelanguage.googleapis.com" for q in upstream.requests)


def test_a_failing_gemini_moves_to_groq_once(make_client, upstream):
    upstream.on(GEMINI, httpx.Response(500))
    upstream.on(GROQ, httpx.Response(200, json=OK))
    r = _llm(make_client(provider="gemini", gemini_key="gem_test_SECRET"))
    assert r.status_code == 200 and r.json()["model"] == "openai/gpt-oss-120b"


def test_both_providers_down_is_a_clean_error_not_a_crash(make_client, upstream):
    upstream.on(GEMINI, httpx.Response(500))
    upstream.on(GROQ, httpx.Response(500))
    r = _llm(make_client(provider="gemini", gemini_key="gem_test_SECRET"))
    assert r.status_code == 502 and r.json()["error"] == "upstream_error"


def test_gemini_cost_is_estimated_at_paid_prices(make_client, upstream):
    """The free tier bills $0, but the run's cost budget needs a real estimate."""
    upstream.on(GEMINI, httpx.Response(200, json=OK))
    r = _llm(make_client(provider="gemini", gemini_key="gem_test_SECRET"))
    assert abs(r.json()["cost_usd"] - (1000 * 0.30 + 100 * 2.50) / 1e6) < 1e-12


def test_gemini_calls_queue_for_the_rate_up_to_the_provider_wait(make_client, upstream):
    """At 15 rpm a slot opens every 4 s, beyond Groq's 2 s wait, so parallel Discover calls
    were refused. Gemini's max_rate_wait_seconds lets a call queue, bounded (§1.10)."""
    upstream.on(GEMINI, httpx.Response(200, json=OK))
    upstream.on(GROQ, httpx.Response(200, json=OK))
    c = make_client(provider="gemini", gemini_key="gem_test_SECRET")
    for _ in range(5):  # burst: 5 takes the window's slots
        assert _llm(c).json()["model"] == "gemini-3.5-flash-lite"
    r = _llm(c)  # fake sleep: the window never opens, so the bounded wait runs out
    # the 20 s window opens later than the 15 s the call may wait (or the wait ran out): bounded
    assert sum(c.sleeps) <= 15.0
    assert r.status_code == 200 and r.json()["model"] == "openai/gpt-oss-120b"  # then the backup


def test_gemini_burst_lets_parallel_scorer_calls_through_at_once(make_client, upstream):
    """burst: 5 at 15 rpm = 5 calls per 20 s window. The six scorer calls of one Validate start
    together; five go straight through instead of one every 4 s."""
    upstream.on(GEMINI, httpx.Response(200, json=OK))
    c = make_client(provider="gemini", gemini_key="gem_test_SECRET", groq_key=None)
    models = [_llm(c).json().get("model") for _ in range(5)]
    assert models == ["gemini-3.5-flash-lite"] * 5 and c.sleeps == []
