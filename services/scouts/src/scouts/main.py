"""M4 on-demand scout: POST /scout (Validate step 2, U4), /health, /ready, /metrics."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from common.app import make_app
from common.logs import setup_logging
from scouts.clients.tools import ToolsClient
from scouts.config import Settings, get_settings, load_sources
from scouts.repositories.raw_items import RawItemRepository
from scouts.routes.scout import router


def create_app(settings: Settings | None = None, pool: AsyncConnectionPool | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("scouts", s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own_pool = pool is None
        p = pool or AsyncConnectionPool(s.kb_database_url, min_size=1, max_size=4, open=False)
        if own_pool:
            await p.open(wait=False)
        http = client or httpx.AsyncClient()
        app.state.settings = s
        app.state.cfg = load_sources(s.sources_config)
        app.state.repo = RawItemRepository(p)
        app.state.tools = ToolsClient(s.tools_url, http, s.backoff_max_seconds)
        app.state.ready_checks["postgres"] = app.state.repo.ping

        async def tools_up() -> None:
            (await http.get(s.tools_url.rstrip("/") + "/health", timeout=1.0)).raise_for_status()

        app.state.ready_checks["tools"] = tools_up
        yield
        await http.aclose()
        if own_pool:
            await p.close()

    app = make_app("scouts", lifespan=lifespan)
    app.include_router(router)
    return app
