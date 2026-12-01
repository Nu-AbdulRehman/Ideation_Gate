from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import httpx
import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg_pool import AsyncConnectionPool

from common.migrate import apply
from scouts.clients.tools import ToolsClient
from scouts.repositories.raw_items import RawItemRepository

if sys.platform == "win32":  # psycopg async can't use the Proactor loop
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]

ROOT = Path(__file__).resolve().parents[3]
FIX = Path(__file__).parent / "fixtures"


def fixture(name: str) -> Any:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def kb_dsn() -> AsyncIterator[str]:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.fail("TEST_DATABASE_URL is not set: DB tests need a throwaway Postgres")
    schema = f"t_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    dsn = make_conninfo(base, options=f"-c search_path={schema},public")
    apply(dsn, ROOT / "jobs/ingestion/migrations")
    yield dsn
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
async def repo(kb_dsn: str) -> AsyncIterator[RawItemRepository]:
    async with AsyncConnectionPool(kb_dsn, min_size=1, max_size=2) as pool:
        async with pool.connection() as c:
            await c.execute("TRUNCATE raw_items, scout_state, ingestion_runs")
        yield RawItemRepository(pool)


class FakeTools:
    """Stands in for M5: answers POST /fetch from recorded pages, by target host+path."""

    def __init__(self) -> None:
        self.pages: dict[str, list[httpx.Response]] = {}
        self.calls: list[dict[str, Any]] = []

    def on(self, target: str, *responses: httpx.Response) -> None:
        self.pages[target] = list(responses)

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        self.calls.append(body)
        target = httpx.URL(body["url"])
        queue = self.pages.get(f"{target.host}{target.path}")
        if not queue:
            return ok({})
        return queue.pop(0) if len(queue) > 1 else queue[0]


def ok(body: Any, status: int = 200) -> httpx.Response:
    return httpx.Response(200, json={"status": status, "content_type": "application/json",
                                     "body": body, "cached": False, "sanitised_count": 0,
                                     "fetched_at": "2026-12-02T00:00:00+00:00"})


@pytest.fixture
def fake_tools() -> FakeTools:
    return FakeTools()


@pytest.fixture
def tools(fake_tools: FakeTools) -> Callable[[], ToolsClient]:
    sleeps: list[float] = []

    async def no_sleep(s: float) -> None:
        sleeps.append(s)

    client = ToolsClient("http://tools:8000",
                         httpx.AsyncClient(transport=httpx.MockTransport(fake_tools)),
                         sleep=no_sleep)
    client.sleeps = sleeps  # type: ignore[attr-defined]
    return lambda: client
