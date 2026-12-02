"""M1 API gateway with the M2 data layer: the only entrance to the system (G§3)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from common.app import make_app
from common.logs import setup_logging
from gateway.clients.upstream import CriticClient, OrchestratorClient
from gateway.config import Settings, get_settings
from gateway.repositories.db import Pool, make_pool, ping
from gateway.repositories.ideas import IdeaRepository
from gateway.repositories.profiles import ProfileRepository
from gateway.repositories.redis_store import RedisStore
from gateway.repositories.runs import RunRepository
from gateway.repositories.users import UserRepository
from gateway.routes import auth, ideas, runs
from gateway.routes.deps import COOKIE
from gateway.services.auth_service import AuthService
from gateway.services.cache import VerdictCache
from gateway.services.errors import ServiceError
from gateway.services.idea_service import IdeaService
from gateway.services.profile_service import ProfileService
from gateway.services.ratelimit import RateLimiter
from gateway.services.run_service import RunService


def _error(err: ServiceError) -> JSONResponse:
    headers = {"Retry-After": str(max(1, round(err.retry_after)))} if err.retry_after else None
    return JSONResponse(status_code=err.status, headers=headers,
                        content={"error": err.code, "message": err.message})


def client_ip(request: Request) -> str:
    # Behind the Ingress the last X-Forwarded-For hop is the address Traefik saw; the
    # gateway Service is not reachable from outside the cluster any other way.
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[-1].strip()[:64]
    return request.client.host if request.client else "unknown"


def create_app(settings: Settings | None = None, redis: Redis | None = None,
               client: httpx.AsyncClient | None = None,
               pool: Pool | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging("gateway", s.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = pool or make_pool(s.app_database_url.get_secret_value())
        await db.open(wait=False)
        r = redis or Redis.from_url(s.redis_url)
        http = client or httpx.AsyncClient()
        store = RedisStore(r)
        users, profiles = UserRepository(db), ProfileRepository(db)
        idea_repo, run_repo = IdeaRepository(db), RunRepository(db)
        app.state.settings = s
        app.state.auth = AuthService(users, s.jwt_secret.get_secret_value(), s.session_hours)
        app.state.profiles = ProfileService(profiles)
        app.state.runs = RunService(
            run_repo, idea_repo, profiles, OrchestratorClient(s.orchestrator_url, http),
            CriticClient(s.critic_url, http),
            VerdictCache(store, s.rubric_set_version, s.weights_version, s.engine_version),
            store, s.sse_max_seconds,
        )
        app.state.ideas = IdeaService(idea_repo, app.state.runs)
        app.state.limiter = RateLimiter(store, s.rate_user_per_min, s.rate_ip_per_min,
                                        s.rate_runs_per_min)
        # The orchestrator is not a readiness dependency: reads, auth and profile work
        # without it, and run starts answer 503 naming it (M1 design §11).
        app.state.ready_checks["postgres"] = lambda: ping(db)
        app.state.ready_checks["redis"] = store.ping
        yield
        await http.aclose()
        await r.aclose()
        await db.close()

    app = make_app("gateway", lifespan=lifespan)

    @app.exception_handler(ServiceError)
    async def service_error(_req: Request, exc: ServiceError) -> JSONResponse:
        return _error(exc)

    @app.middleware("http")
    async def rate_limit(request: Request,
                         call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        limiter: RateLimiter | None = getattr(request.app.state, "limiter", None)
        if limiter is not None:
            uid = request.app.state.auth.user_id(request.cookies.get(COOKIE))
            try:
                wait = await limiter.check(request.method, request.url.path,
                                           client_ip(request), uid)
            except ServiceError as err:
                return _error(err)
            if wait > 0:
                return _error(ServiceError(429, "rate_limited", "too many requests",
                                           retry_after=wait))
        return await call_next(request)

    for r in (auth.router, runs.router, ideas.router):
        app.include_router(r)
    return app
