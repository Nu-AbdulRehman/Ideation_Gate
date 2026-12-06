"""M5 Tool Layer: POST /fetch, POST /llm, /health, /ready, /metrics."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from common.app import make_app
from common.logs import setup_logging
from common.trace import TraceClient
from tools.config import Settings, get_settings, load_yaml
from tools.repositories.store import Store
from tools.routes.api import router
from tools.services.fetcher import Fetcher
from tools.services.llm import HostedLLMProxy


def create_app(settings: Settings | None = None, redis: Redis | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("tools", s.log_level)
    sources = load_yaml(s.sources_config)
    budgets = load_yaml(s.budgets_config)
    models = load_yaml(s.models_config)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        r = redis or Redis.from_url(s.redis_url)
        http = client or httpx.AsyncClient(follow_redirects=False)
        trace = TraceClient(s.agentops_url)
        trace.start()
        store = Store(r)
        app.state.fetcher = Fetcher(sources, budgets, store, http, s.credential, trace)
        key = s.credential(f"{models.get('hosted_provider', 'groq')}_api_key")
        app.state.llm = HostedLLMProxy(models, budgets, store, http, key, trace)
        app.state.ready_checks["redis"] = store.ping
        yield
        await trace.aclose()
        await http.aclose()
        await r.aclose()

    app = make_app("tools", lifespan=lifespan)
    app.include_router(router)
    return app
