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
# Checks run concurrently under one deadline, so /ready answers inside the probe's
# timeoutSeconds (3 s in k8s/base) however many dependencies a service has.
READY_TIMEOUT_S = 1.5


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
        status = "500"  # stays 500 if the handler raises
        try:
            response: Response = await call_next(request)
            status = str(response.status_code)
            response.headers["x-request-id"] = rid
            return response
        finally:
            # Route template, never the raw path: bounded label cardinality (CLAUDE.md §1.21).
            label = getattr(request.scope.get("route"), "path", "unmatched")
            HTTP_REQUESTS.labels(label, status).inc()
            HTTP_SECONDS.labels(label).observe(time.perf_counter() - start)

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
        checks = app.state.ready_checks
        results = await asyncio.gather(
            *(asyncio.wait_for(c(), READY_TIMEOUT_S) for c in checks.values()),
            return_exceptions=True,
        )
        for dep, res in zip(checks, results, strict=True):
            if isinstance(res, BaseException):  # name the dependency, never its address
                return JSONResponse(
                    status_code=503,
                    content={"status": "not_ready", "dependency": dep,
                             "error": type(res).__name__},
                )
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
