from __future__ import annotations

from urllib.parse import quote

import psycopg

A, B, C, D = (f"card_{c * 12}" for c in "abcd")


def _search(client, query, **kw):
    r = client.post("/search", json={"query": query, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def _ids(body):
    return [i["card_id"] for i in body["items"]]


def test_vector_mode_ranks_by_embedding(client):
    assert _ids(_search(client, "invoice", k=2, mode="vector")) == [B, D]


def test_keyword_mode_uses_full_text(client):
    assert _ids(_search(client, "markdown", mode="keyword")) == [C]


def test_hybrid_fuses_both_and_rerank_reorders(client):
    hybrid = _ids(_search(client, "invoice freelancers", k=3, mode="hybrid"))
    reranked = _ids(_search(client, "invoice freelancers", k=3))
    assert set(hybrid[:2]) == {B, D}
    assert reranked != hybrid and reranked[0] == C  # fake reranker prefers the shortest chunk


def test_equal_scores_rank_by_chunk_id(client):
    # "zzz" embeds orthogonal to every card, so all four distances tie.
    assert _ids(_search(client, "zzz", k=4, mode="vector")) == [A, B, C, D]


def test_filters_narrow_results(client):
    assert set(_ids(_search(client, "invoice", filters={"source": ["github"]}))) <= {C, D}
    assert _ids(_search(client, "invoice", filters={"kind": ["complaint"]})) == [B]
    old = _ids(_search(client, "notes", filters={"date_to": "2025-12-31"}))
    assert old == [C]


def test_every_result_resolves_through_evidence(client):
    for item in _search(client, "notes invoice tool", k=4)["items"]:
        assert item["evidence_id"] == f"{item['card_id']}#c0"
        got = client.get(f"/evidence/{quote(item['evidence_id'])}")  # '#' must be %23
        assert got.status_code == 200 and got.json()["card_id"] == item["card_id"]


def test_batch_drops_invented_ids(client):
    r = client.post("/evidence/batch", json={"ids": [f"{A}#c0", "card_ffffffffffff#c9"]}).json()
    assert [i["evidence_id"] for i in r["items"]] == [f"{A}#c0"]
    assert r["missing"] == ["card_ffffffffffff#c9"]
    assert client.get("/evidence/" + quote("card_ffffffffffff#c0")).status_code == 404


def test_cache_hit_then_miss_after_new_index_version(client, kb_dsn):
    first = _search(client, "notes", k=2)
    second = _search(client, "notes", k=2)
    assert (first["cache_hit"], second["cache_hit"]) == (False, True)
    assert _ids(first) == _ids(second)
    with psycopg.connect(kb_dsn) as c:
        c.execute("UPDATE kb_meta SET value = (value::int + 1)::text WHERE key='index_ver'")
    assert _search(client, "notes", k=2)["cache_hit"] is False


def test_similar_products_only(client):
    items = client.post("/similar", json={"text": "invoice", "k": 4}).json()["items"]
    assert items[0]["card_id"] == D and all(i["is_product"] for i in items)
    anything = client.post("/similar", json={"text": "invoice", "products_only": False}).json()
    assert anything["items"][0]["card_id"] == B and anything["items"][0]["cosine"] > 0.99


def test_stats_matches_the_drift_report_contract(client):
    s = client.get("/stats").json()
    assert set(s) == {"sources", "niches", "index_ver"}
    assert s["sources"]["github"]["count"] == 2
    assert {"count", "age_p50_days", "age_p90_days"} <= set(s["sources"]["hackernews"])


def test_card_lists_platforms(client):
    card = client.get(f"/cards/{A}").json()
    assert card["platforms"] == ["hackernews"]
    assert client.get("/cards/card_000000000000").status_code == 404


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200


def test_keyword_matches_any_word_not_all(client):
    # no chunk has both "markdown" and "invoice": AND semantics would return nothing
    assert set(_ids(_search(client, "markdown invoice", mode="keyword"))) == {B, C, D}


def test_at_most_two_chunks_per_card(kb_dsn, client):
    with psycopg.connect(kb_dsn) as c:
        for n in range(1, 4):
            c.execute("INSERT INTO chunks (chunk_id, card_id, ord, text, embedding, source) "
                      "SELECT card_id || '#c' || %s, card_id, %s, text || ' invoice', embedding, "
                      "source FROM chunks WHERE chunk_id = %s", (n, n, f"{D}#c0"))
        c.execute("UPDATE kb_meta SET value = (value::int + 1)::text WHERE key='index_ver'")
    try:
        for mode in ("vector", "keyword", "hybrid", "hybrid_rerank"):
            ids = _ids(_search(client, "invoice tool", k=5, mode=mode))
            assert ids.count(D) <= 2, mode
    finally:
        with psycopg.connect(kb_dsn) as c:
            c.execute("DELETE FROM chunks WHERE card_id = %s AND ord > 0", (D,))
