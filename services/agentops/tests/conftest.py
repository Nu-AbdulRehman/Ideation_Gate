from __future__ import annotations

import asyncio
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from agentops.config import Settings
from agentops.main import create_app
from common.migrate import apply

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"

if sys.platform == "win32":  # psycopg async can't run on Windows' default Proactor loop
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@pytest.fixture
def dsn() -> Iterator[str]:
    """A throwaway schema per test with the migrations applied. No DB = a failure, not a
    skip (CLAUDE.md §1.20)."""
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.fail("TEST_DATABASE_URL is not set (CI sets it; locally point it at compose)")
    schema = f"t_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f'CREATE SCHEMA "{schema}"')
    url = make_conninfo(base, options=f"-csearch_path={schema}")
    apply(url, MIGRATIONS)
    yield url
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f'DROP SCHEMA "{schema}" CASCADE')


@pytest.fixture
def kb_stats() -> dict:
    return {"value": {"sources": {"hackernews": {"count": 900, "age_p50_days": 30.0,
                                                 "age_p90_days": 200.0}},
                      "niches": {"1": 40, "2": 3}, "index_ver": 7}}


@pytest.fixture
def client(dsn: str, tmp_path: Path, kb_stats: dict) -> Iterator[TestClient]:
    def kb(req: httpx.Request) -> httpx.Response:
        if kb_stats["value"] is None:
            raise httpx.ConnectError("kb down")
        return httpx.Response(200, json=kb_stats["value"])

    reg = tmp_path / "registry"
    (reg / "rubrics").mkdir(parents=True)
    (reg / "rubrics" / "risk@v1.yaml").write_text("anchors: {}\n")
    (reg / "rubrics" / "notes.md").write_text("not versioned\n")
    settings = Settings(app_database_url=dsn, traces_dir=tmp_path / "traces",
                        reports_dir=tmp_path / "reports", registry_root=reg,
                        kb_url="http://kb:8000")
    app = create_app(settings, client=httpx.AsyncClient(transport=httpx.MockTransport(kb)))
    with TestClient(app) as c:
        yield c
