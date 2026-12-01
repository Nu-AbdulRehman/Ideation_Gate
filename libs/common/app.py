"""FastAPI app factory shared by every Python service: /health, /ready, /metrics, request ids,
bounded HTTP metrics and error bodies without stack traces (G§3, CLAUDE.md §1.17, §1.21)."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from common.logs import request_id_var, run_id_var

log = logging.getLogger("common.app")

ReadyCheck = Callable[[], Awaitable[Any]]  # raises (or times out) when the dependency is down

HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["route", "status"])
HTTP_SECONDS = Histogram("http_request_seconds", "HTTP latency", ["route"])
READY_TIMEOUT_S = 2.0


def make_app(
    name: str,
    ready_checks: dict[str, ReadyCheck] | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    app = FastAPI(title=name, lifespan=lifespan)
    # Mutable so a lifespan can register checks once its pools exist.
    app.state.ready_checks = dict(ready_checks or {})

    @app.middleware("http")
    async def ids_and_metrics(request: Request, call_next: Callable[..., Any]) -> Response:
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request_id_var.set(rid)
        run_id_var.set(request.headers.get("x-run-id"))
        start = time.perf_counter()
        response: Response = await call_next(request)
        route = request.scope.get("route")
        # Route template, never the raw path: bounded label cardinality (CLAUDE.md §1.21).
        label = getattr(route, "path", "unmatched")
        HTTP_REQUESTS.labels(label, str(response.status_code)).inc()
        HTTP_SECONDS.labels(label).observe(time.perf_counter() - start)
        response.headers["x-request-id"] = rid
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_req: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo input back: it may be private (CLAUDE.md §1.21).
        errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(
            status_code=422, content={"error": "validation", "message": "invalid input",
                                      "detail": errors})

    @app.exception_handler(Exception)
    async def crashed(_req: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        body = {"error": "internal", "message": "internal error"}
        return JSONResponse(status_code=500, content=body)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}  # touches no dependency (CLAUDE.md §1.17)

    @app.get("/ready", response_model=None)
    async def ready() -> dict[str, str] | JSONResponse:
        for dep, check in app.state.ready_checks.items():
            try:
                await asyncio.wait_for(check(), READY_TIMEOUT_S)
            except Exception as exc:  # name the dependency, never its address or credentials
                return JSONResponse(
                    status_code=503,
                    content={"status": "not_ready", "dependency": dep,
                             "error": type(exc).__name__},
                )
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
