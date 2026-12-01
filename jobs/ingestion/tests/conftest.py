from __future__ import annotations

import hashlib
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from common.migrate import apply

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Deterministic stand-in for fastembed: same text, same unit vector (no model download)."""
    out = []
    for t in texts:
        raw = hashlib.sha512(t.encode()).digest() * 6  # 384 bytes
        v = [b - 127.5 for b in raw[:384]]
        n = sum(x * x for x in v) ** 0.5
        out.append([x / n for x in v])
    return out


@pytest.fixture(scope="session")
def schema_dsn() -> Iterator[str]:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.fail("TEST_DATABASE_URL is not set: DB tests need a throwaway Postgres")
    schema = f"t_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    dsn = make_conninfo(base, options=f"-c search_path={schema},public")
    apply(dsn, MIGRATIONS)
    yield dsn
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def dsn(schema_dsn: str) -> str:
    with psycopg.connect(schema_dsn, autocommit=True) as c:
        c.execute("TRUNCATE raw_items, cards, chunks, card_sources, ingestion_runs CASCADE")
        c.execute("UPDATE kb_meta SET value = '0' WHERE key = 'index_ver'")
    return schema_dsn
