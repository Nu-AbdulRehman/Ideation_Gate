"""CI retrieval quality gate (G§8.1): fails if the chosen variant scores below the stored
baseline on the frozen sample. Needs KB_DATABASE_URL (sample loaded) and MODEL_CACHE."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from metrics import score  # noqa: E402

BASELINE = HERE.parents[1] / "eval" / "baselines" / "retrieval.json"


def test_queries_meet_the_minimum():
    queries = yaml.safe_load((HERE / "queries.yaml").read_text(encoding="utf-8"))["queries"]
    assert len(queries) >= 20, "D§4 M6: at least 20 hand-written queries"
    assert all(q.get("relevant") for q in queries)


def test_hybrid_rerank_not_below_baseline():
    if not BASELINE.exists():
        pytest.fail("eval/baselines/retrieval.json missing: run run_eval.py --write-baseline")
    from kb.config import Settings
    from kb.main import create_app

    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    queries = yaml.safe_load((HERE / "queries.yaml").read_text(encoding="utf-8"))["queries"]
    settings = Settings(kb_database_url=os.environ["KB_DATABASE_URL"], redis_url="redis://none",
                        model_cache=Path(os.environ["MODEL_CACHE"]))
    import fakeredis

    results = {}
    with TestClient(create_app(settings, redis=fakeredis.FakeAsyncRedis())) as c:
        for q in queries:
            r = c.post("/search", json={"query": q["query"], "k": 10,
                                        "filters": q.get("filters", {}), "mode": base["variant"]})
            assert r.status_code == 200, r.text
            results[q["id"]] = [i["card_id"] for i in r.json()["items"]]
    got = score(results, {q["id"]: set(q["relevant"]) for q in queries})
    for metric, floor in base.items():
        if metric != "variant":
            assert got[metric] >= floor - 1e-9, f"{metric} {got[metric]} < baseline {floor}"
