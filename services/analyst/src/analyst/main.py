"""M7 Niche and Trend Analyst: /niches, /niches/{id}/trend, /gaps, /features, /rebuild."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool

from analyst.config import Settings, get_settings, load_config
from analyst.repositories.kb import AnalystRepository
from analyst.routes.api import router
from analyst.services.models import Embed, FastEmbedQuery
from common.app import make_app
from common.logs import setup_logging


def create_app(settings: Settings | None = None, embed: Embed | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("analyst", s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        pool = AsyncConnectionPool(s.kb_database_url, min_size=1, max_size=4, open=False,
                                   timeout=5.0)
        await pool.open(wait=False)
        app.state.settings = s
        app.state.cfg = load_config(s.analyst_config)
        app.state.embed = embed or FastEmbedQuery(s.embed_model, s.model_cache)
        app.state.repo = AnalystRepository(pool)
        app.state.build_task = None
        app.state.ready_checks["postgres"] = app.state.repo.ping
        yield
        if app.state.build_task is not None:
            app.state.build_task.cancel()
        await pool.close()

    app = make_app("analyst", lifespan=lifespan)
    app.include_router(router)
    return app
