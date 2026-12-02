"""M6 Knowledge Base: /search, /evidence, /evidence/batch, /cards, /similar, /stats."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg_pool import AsyncConnectionPool
from redis.asyncio import Redis

from common.app import make_app
from common.logs import setup_logging
from kb.config import Settings, get_settings
from kb.repositories.kb import KbRepository
from kb.routes.api import router
from kb.services.models import Embed, FastEmbedQuery, FastRerank, Rerank
from kb.services.search import SearchService


def create_app(settings: Settings | None = None, pool: AsyncConnectionPool | None = None,
               redis: Redis | None = None, embed: Embed | None = None,
               rerank: Rerank | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("kb", s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        own_pool = pool is None
        p = pool or AsyncConnectionPool(s.kb_database_url, min_size=1, max_size=8, open=False,
                                        timeout=5.0)
        if own_pool:
            await p.open(wait=False)
        r = redis or Redis.from_url(s.redis_url)
        e = embed or FastEmbedQuery(s.embed_model, s.model_cache)  # loaded before /ready
        rr = rerank or FastRerank(s.rerank_model, s.model_cache)
        app.state.repo = KbRepository(p)
        app.state.embed = e
        app.state.search = SearchService(app.state.repo, r, e, rr, s.candidates, s.rerank_top,
                                         s.search_cache_seconds)
        app.state.ready_checks["postgres"] = app.state.repo.ping
        yield
        if redis is None:
            await r.aclose()
        if own_pool:
            await p.close()

    app = make_app("kb", lifespan=lifespan)
    app.include_router(router)
    return app
