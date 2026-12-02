"""M13 AgenticOps service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from agentops.config import Settings, get_settings
from agentops.repositories.db import Db
from agentops.repositories.files import TraceFiles
from agentops.routes.api import router
from common.app import make_app
from common.logs import setup_logging


def create_app(settings: Settings | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("agentops", s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # timeout: a request waits at most 5 s for a connection, so a DB outage is an
        # error and a failing /ready, not a hung request.
        pool = AsyncConnectionPool(s.app_database_url, min_size=1, max_size=5, timeout=5.0,
                                   open=False)
        await pool.open(wait=False)
        app.state.settings = s
        app.state.db = Db(pool)
        app.state.files = TraceFiles(s.traces_dir, s.trace_days)
        app.state.http = client or httpx.AsyncClient(timeout=5.0)
        app.state.ready_checks["postgres"] = app.state.db.ping
        yield
        await app.state.http.aclose()
        await pool.close()

    app = make_app("agentops", lifespan=lifespan)
    app.include_router(router)
    return app
