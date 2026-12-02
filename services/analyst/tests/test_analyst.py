from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import psycopg
import pytest
import yaml
from conftest import CFG, ROOT, TODAY, fixture_cards, unit
from fastapi.testclient import TestClient

from analyst.config import Settings
from analyst.main import create_app
from analyst.services import algo
from analyst.services.build import build


def test_clustering_recovers_topics_and_is_stable():
    cards = [c for c in fixture_cards() if c["product"]]
    x = np.array([c["vec"] for c in cards])
    a, k = algo.cluster(x, [3, 4], 4032, 2000)
    b, _ = algo.cluster(x, [3, 4], 4032, 2000)
    assert k == 3 and (a == b).all()
    for t in range(3):  # each hand-made topic lands in exactly one cluster
        assert len(set(a[t * 20:(t + 1) * 20])) == 1


def test_k_never_exceeds_a_tenth_of_cards():
    assert algo.candidate_ks(60, [20, 30, 40]) == [6]
    assert algo.candidate_ks(1000, [20, 30, 200]) == [20, 30]


def test_ctfidf_finds_distinctive_terms():
    terms = algo.ctfidf_terms(["notes offline", "notes app", "invoice billing", "invoice tax"],
                              np.array([0, 0, 1, 1]), 2, 2)
    assert terms[0][0] == "notes" and terms[1][0] == "invoice"


TOTAL = np.array([100] * 12)  # sampled months: every month has the same total


@pytest.mark.parametrize(("series", "total", "size", "expected"), [
    ([1, 1, 2, 2, 3, 4, 5, 6, 8, 10, 13, 16], TOTAL, 5, "rising"),
    ([5] * 12, TOTAL, 5, "flat"),
    ([9, 9, 9, 8, 8, 8, 8, 7, 7, 7, 7, 7], TOTAL, 50, "saturated"),
    ([9, 9, 9, 8, 8, 8, 8, 7, 7, 7, 7, 7], TOTAL, 5, "flat"),  # shrinking but small
    # raw count doubles, but so does every niche: the share is flat, so not rising
    ([5, 5, 5, 5, 5, 5, 10, 10, 10, 10, 10, 10], np.array([100] * 6 + [200] * 6), 5, "flat"),
])
def test_trend_labels_use_share_of_month(series, total, size, expected):
    slope = algo.trend_slope(algo.shares(np.array(series), total).tolist())
    assert algo.trend_label(slope, size, size_cut=40, rising=0.05) == expected


def test_share_of_empty_month_is_zero():
    assert algo.shares(np.array([3, 0]), np.array([6, 0])).tolist() == [0.5, 0.0]


def test_months_back_crosses_year():
    m = algo.months_back(date(2026, 2, 15), 3)
    assert m == [date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]


def test_config_file_has_every_key():
    cfg = yaml.safe_load((ROOT / "config/analyst.yaml").read_text(encoding="utf-8"))
    assert set(CFG) <= set(cfg)


def _q(dsn, sql):
    with psycopg.connect(dsn) as c:
        return c.execute(sql).fetchall()


@pytest.fixture(scope="module")
def built(kb_dsn):
    return build(kb_dsn, CFG, today=TODAY)


def test_build_writes_niches_series_and_card_niches(built, kb_dsn):
    assert built.niches == 4  # 3 product topics + the unserved complaints
    assert _q(kb_dsn, "SELECT count(*) FROM cards WHERE niche_id IS NULL")[0][0] == 0
    assert _q(kb_dsn, "SELECT count(*) FROM chunks c JOIN cards k ON k.id = c.card_id "
                      "WHERE c.niche_id IS DISTINCT FROM k.niche_id")[0][0] == 0
    assert _q(kb_dsn, "SELECT count(*) FROM niche_stats")[0][0] == built.niches * 18
    sizes = [r[0] for r in _q(kb_dsn, "SELECT size FROM niches ORDER BY id")]
    assert sizes == sorted(sizes, reverse=True)


def test_rebuild_is_deterministic(built, kb_dsn):
    before = _q(kb_dsn, "SELECT id, niche_id FROM cards ORDER BY id")
    gaps_before = _q(kb_dsn, "SELECT id FROM gaps ORDER BY id")
    build(kb_dsn, CFG, today=TODAY)
    assert _q(kb_dsn, "SELECT id, niche_id FROM cards ORDER BY id") == before
    assert _q(kb_dsn, "SELECT id FROM gaps ORDER BY id") == gaps_before


def test_gaps_only_from_unserved_complaints_with_real_ids(built, kb_dsn):
    rows = _q(kb_dsn, "SELECT title, evidence_ids, n_sources, n_platforms FROM gaps")
    assert len(rows) == 1  # the served complaints and the lone one make no gap
    title, ids, n_sources, n_platforms = rows[0]
    assert title == "tax filing for nurses is painful"
    assert sorted(ids) == [f"card_9{i:011d}#c0" for i in range(3)]
    existing = {r[0] for r in _q(kb_dsn, "SELECT chunk_id FROM chunks")}
    assert set(ids) <= existing and (n_sources, n_platforms) == (3, 2)


def fake_embed(text: str) -> list[float]:
    rng = np.random.default_rng(1)
    return unit(1 if "invoice" in text else 0, rng, 0.0)


@pytest.fixture
def client(built, kb_dsn, tmp_path: Path):
    cfg_path = tmp_path / "analyst.yaml"
    cfg_path.write_text(yaml.safe_dump(CFG))
    app = create_app(Settings(kb_database_url=kb_dsn, analyst_config=cfg_path),
                     embed=fake_embed)
    with TestClient(app) as c:
        yield c


def test_features_counts_only_real_evidence(client):
    ids = ["card_000000000001#c0", "card_000000000002#c0", "card_000000000002#c0",
           "card_ffffffffffff#c0"]
    f = client.post("/features", json={"idea_text": "invoice tool", "evidence_ids": ids}).json()
    assert (f["n_sources"], f["n_platforms"]) == (2, 2)  # card 1 github, card 2 hackernews
    assert f["dropped_ids"] == ["card_ffffffffffff#c0"]
    assert f["nearest_product"]["name"].startswith("invoice")
    assert f["n_competitors"] == 20 and f["max_similarity"] > 0.9
    assert f["niche_label"] in {"rising", "flat", "saturated"}


def test_features_without_evidence_counts_zero(client):
    f = client.post("/features", json={"idea_text": "notes"}).json()
    assert (f["n_sources"], f["n_platforms"]) == (0, 0)


def test_niches_by_fit_trend_and_gaps(client):
    items = client.get("/niches", params={"interests": "invoice"}).json()["items"]
    assert items[0]["name"].startswith("invoice") and items[0]["fit"] > 0.9
    first = client.get(f"/niches/{items[0]['id']}/trend").json()
    assert len(first["series"]) == 18 and first["trend_label"]
    assert client.get("/niches/999/trend").status_code == 404
    assert len(client.get("/gaps").json()["items"]) == 1


def test_ready_checks_postgres(client):
    assert client.get("/ready").status_code == 200
    assert client.get("/health").json() == {"status": "ok"}


def test_second_build_refuses_while_one_holds_the_lock(built, kb_dsn):
    from analyst.services.build import LOCK_ID, BuildBusy

    with psycopg.connect(kb_dsn) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        with pytest.raises(BuildBusy):
            build(kb_dsn, CFG, today=TODAY)
        holder.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
