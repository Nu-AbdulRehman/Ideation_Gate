from __future__ import annotations

import asyncio
import os
import sys
import uuid
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from common.migrate import apply

if sys.platform == "win32":  # psycopg async can't use the Proactor loop
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]

ROOT = Path(__file__).resolve().parents[3]
DIM = 384
TODAY = date(2026, 12, 1)
CFG: dict[str, Any] = {
    "seed": 4032, "k_values": [3, 4], "silhouette_sample": 2000, "top_terms": 5,
    "series_months": 18, "trend_months": 12, "rising_slope": 0.05, "saturated_quantile": 0.75,
    "gap_far_cosine": 0.6, "gap_distance": 0.35, "gap_max_input": 2000, "gap_min_size": 2,
    "gap_max_evidence": 20, "competitor_cosine": 0.75, "competitor_scan": 50,
}
TOPICS = [("notes", "offline notes app for students"),
          ("invoice", "invoice billing tool for freelancers"),
          ("deploy", "deploy pipeline tool for developers")]


def unit(axis: int, rng: np.random.Generator, noise: float = 0.01) -> list[float]:
    v = rng.normal(0, noise, DIM)
    v[axis] += 1.0
    return (v / np.linalg.norm(v)).tolist()


def fixture_cards() -> list[dict[str, Any]]:
    """60 product cards in 3 hand-made topics (axes 0-2), 2 served complaints near topic 0,
    3 unserved complaints on axis 7 (a gap), 1 lone unserved complaint on axis 9."""
    rng = np.random.default_rng(7)
    cards = []
    for t, (word, text) in enumerate(TOPICS):
        for i in range(20):
            month = 12 - (i % 12) if t == 0 else 12 - (i % 3)  # topic 0 spread, others recent
            cards.append(dict(id=f"card_{t}{i:011d}", name=f"{word} {i}", summary=text,
                              source="github" if i % 2 else "hackernews", product=True,
                              complaint=False, pub=date(2026, month, 1), vec=unit(t, rng)))
    for i in range(2):
        cards.append(dict(id=f"card_8{i:011d}", name="notes sync pain", summary="notes",
                          source="hackernews", product=False, complaint=True,
                          pub=date(2026, 11, 1), vec=unit(0, rng)))
    for i in range(3):
        cards.append(dict(id=f"card_9{i:011d}", name="tax filing for nurses is painful",
                          summary="tax", source="hackernews" if i else "github", product=False,
                          complaint=True, pub=date(2026, 10, 1), vec=unit(7, rng, 0.005)))
    cards.append(dict(id="card_999999999999", name="lonely complaint", summary="x",
                      source="github", product=False, complaint=True, pub=date(2026, 9, 1),
                      vec=unit(9, rng)))
    return cards


def lit(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


@pytest.fixture(scope="session")
def kb_dsn() -> Iterator[str]:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.fail("TEST_DATABASE_URL is not set: DB tests need a throwaway Postgres")
    schema = f"t_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    dsn = make_conninfo(base, options=f"-c search_path={schema},public")
    apply(dsn, ROOT / "jobs/ingestion/migrations")
    with psycopg.connect(dsn) as c:
        for k in fixture_cards():
            c.execute(
                "INSERT INTO cards (id, name, summary, source, url, published_at, fetched_at, "
                "is_product, is_complaint, external_key, embedding, customer) VALUES "
                "(%s,%s,%s,%s,%s,%s,now(),%s,%s,%s,%s::vector,'students')",
                (k["id"], k["name"], k["summary"], k["source"], f"https://e.org/{k['id']}",
                 k["pub"], k["product"], k["complaint"], f"{k['source']}:{k['id']}",
                 lit(k["vec"])))
            c.execute(
                "INSERT INTO chunks (chunk_id, card_id, ord, text, embedding, source, "
                "published_at, is_complaint) VALUES (%s,%s,0,%s,%s::vector,%s,%s,%s)",
                (f"{k['id']}#c0", k["id"], f"{k['name']}. {k['summary']}", lit(k["vec"]),
                 k["source"], k["pub"], k["complaint"]))
            c.execute("INSERT INTO card_sources VALUES (%s,%s,%s,now())",
                      (k["id"], k["source"], f"https://e.org/{k['id']}"))
    yield dsn
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")
