from __future__ import annotations

import asyncio
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import fakeredis
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from common.migrate import apply
from kb.config import Settings
from kb.main import create_app

if sys.platform == "win32":  # psycopg async can't use the Proactor loop
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]

ROOT = Path(__file__).resolve().parents[3]
DIM = 384


def axis(*weights: tuple[int, float]) -> list[float]:
    v = [0.0] * DIM
    for i, w in weights:
        v[i] = w
    n = sum(x * x for x in v) ** 0.5
    return [x / n for x in v]


# Each concept is one axis, so vector ranking is predictable without a real model.
CONCEPTS = {"notes": 0, "invoice": 1, "markdown": 2, "tool": 3}


def fake_embed(text: str) -> list[float]:
    hits = [(i, 1.0) for word, i in CONCEPTS.items() if word in text.lower()]
    return axis(*(hits or [(10, 1.0)]))


def fake_rerank(query: str, docs: list[str]) -> list[float]:
    return [-float(len(d)) for d in docs]  # shortest first: differs from fusion order


CARDS = [
    # id, name, source, is_product, is_complaint, published_at, chunk text, vector
    ("card_aaaaaaaaaaaa", "Taskly", "hackernews", True, False, "2026-03-02",
     "Taskly. Offline notes for students", axis((0, 1.0))),
    ("card_bbbbbbbbbbbb", "Invoicing pain", "hackernews", False, True, "2026-04-01",
     "Why is invoicing for freelancers still so painful? Every invoice tool is for agencies",
     axis((1, 1.0))),
    ("card_cccccccccccc", "notes-md", "github", True, False, "2025-01-10",
     "notes-md. Notes to markdown", axis((2, 1.0), (0, 0.5))),  # the shortest chunk
    ("card_dddddddddddd", "Billr", "github", True, False, "2026-06-01",
     "Billr. A simple invoice tool for freelancers with recurring invoices",
     axis((1, 0.9), (3, 0.4))),
]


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
        # Reversed: heap order differs from id order, so a missing tie-break shows up.
        for cid, name, src, prod, comp, pub, text, v in reversed(CARDS):
            lit = "[" + ",".join(map(str, v)) + "]"
            c.execute(
                "INSERT INTO cards (id, name, source, url, published_at, fetched_at, text, "
                "is_product, is_complaint, external_key, embedding, customer) VALUES "
                "(%s,%s,%s,%s,%s,now(),%s,%s,%s,%s,%s::vector,'freelancers')",
                (cid, name, src, f"https://example.org/{cid}", pub, text, prod, comp,
                 f"{src}:{cid}", lit))
            c.execute(
                "INSERT INTO chunks (chunk_id, card_id, ord, text, embedding, source, "
                "published_at, is_complaint) VALUES (%s,%s,0,%s,%s::vector,%s,%s,%s)",
                (f"{cid}#c0", cid, text, lit, src, pub, comp))
            c.execute("INSERT INTO card_sources VALUES (%s,%s,%s,now())",
                      (cid, src, f"https://example.org/{cid}"))
    yield dsn
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def client(kb_dsn: str) -> Iterator[TestClient]:
    settings = Settings(kb_database_url=kb_dsn, redis_url="redis://unused")
    app = create_app(settings, redis=fakeredis.FakeAsyncRedis(), embed=fake_embed,
                     rerank=fake_rerank)
    with TestClient(app) as c:  # the lifespan opens its own pool on the client's loop
        yield c
