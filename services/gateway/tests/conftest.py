from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fakeredis
import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from common.migrate import apply
from gateway.config import Settings
from gateway.main import create_app

if sys.platform == "win32":  # psycopg's async driver needs a selector loop on Windows
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
TABLES = "users, profiles, ideas, idea_versions, runs, run_steps, verdicts, " \
         "dimension_scores, approvals, conversations"
PROFILE = {"skills": ["python", "react"], "hours_per_week": 10, "weeks_available": 12,
           "team_size": 2, "compute": "laptop", "goal": "portfolio", "interests": ["edu"]}


@pytest.fixture(scope="session")
def dsn() -> Iterator[str]:
    base = os.environ.get("TEST_DATABASE_URL")
    if not base:
        pytest.fail("TEST_DATABASE_URL is not set: DB tests need a Postgres (CI sets one; "
                    "locally use the compose Postgres)")
    schema = f"test_{secrets.token_hex(4)}"
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in base else "?"
    scoped = f"{base}{sep}options=-csearch_path%3D{schema}"
    apply(scoped, MIGRATIONS)
    yield scoped
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute(f"DROP SCHEMA {schema} CASCADE")


def sql(dsn: str, query: str, params: Any = None) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn, autocommit=True) as conn:
        cur = conn.execute(query, params)
        return cur.fetchall() if cur.description else []


class Upstream:
    """Recorded M3 and M12 behaviour; no network."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, dict[str, Any]]] = []
        self.rail = "allow"          # allow | block | down
        self.orch_status = 202

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content or b"{}")
        self.requests.append((f"{req.url.host}{req.url.path}", body))
        if req.url.host == "critic":
            if self.rail == "down":
                raise httpx.ConnectError("down")
            return httpx.Response(200, json={"decision": self.rail, "reason": "PII found"})
        return httpx.Response(self.orch_status, json={})

    def paths(self) -> list[str]:
        return [p for p, _ in self.requests]


@pytest.fixture
def upstream() -> Upstream:
    return Upstream()


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


def settings(dsn: str, **over: Any) -> Settings:
    base: dict[str, Any] = dict(
        app_database_url=dsn, redis_url="redis://unused",
        jwt_secret="test-jwt-secret-that-is-32-bytes-or-more",
        orchestrator_url="http://orchestrator:8000", critic_url="http://critic:8000",
        rubric_set_version="r1", weights_version="w1", engine_version="m11@v1",
        rate_user_per_min=1000, rate_ip_per_min=1000, rate_runs_per_min=1000,
        sse_max_seconds=2, cookie_secure=False,
    )
    base.update(over)
    return Settings(**base)


@pytest.fixture
def make_client(dsn: str, upstream: Upstream, redis: fakeredis.FakeAsyncRedis):
    sql(dsn, f"TRUNCATE {TABLES} CASCADE")
    opened: list[TestClient] = []

    def _make(**over: Any) -> TestClient:
        app = create_app(settings(dsn, **over), redis=redis,
                         client=httpx.AsyncClient(transport=httpx.MockTransport(upstream)))
        c = TestClient(app)
        c.__enter__()
        opened.append(c)
        return c

    yield _make
    for c in opened:
        c.__exit__(None, None, None)


def login(c: TestClient, email: str = "a@x.io", profile: bool = True) -> str:
    uid = c.post("/auth/register", json={"email": email, "password": "pw-12345678"}).json()
    r = c.post("/auth/login", json={"email": email, "password": "pw-12345678"})
    assert r.status_code == 200
    if profile:
        assert c.put("/profile", json=PROFILE).status_code == 200
    return str(uid["user_id"])
