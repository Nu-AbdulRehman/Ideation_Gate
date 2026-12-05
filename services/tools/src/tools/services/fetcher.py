"""POST /fetch pipeline (M5 design §3): allow-list → robots.txt → cache → run budget →
rate limit → request with credentials → sanitise → cache (G§5, CLAUDE.md §1.8)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import httpx
from protego import Protego

from common.trace import TraceClient
from contracts import FetchRequest, FetchResponse, TraceRecord
from tools.repositories.store import Store
from tools.services import metrics
from tools.services.errors import ToolError
from tools.services.sanitiser import Sanitiser

MAX_RATE_WAIT_S = 2.0
DENY_ALL = "User-agent: *\nDisallow: /\n"


class Fetcher:
    def __init__(
        self,
        sources: dict[str, Any],
        budgets: dict[str, Any],
        store: Store,
        client: httpx.AsyncClient,
        credential: Callable[[str | None], str | None],
        trace: TraceClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.domains: dict[str, dict[str, Any]] = sources["domains"]
        self.user_agent: str = sources["user_agent"]
        self.timeout = float(sources.get("timeout_seconds", 15))
        self.max_bytes = int(sources.get("max_body_bytes", 2_000_000))
        self.robots_ttl = int(sources.get("robots_cache_seconds", 86400))
        self.max_pages = int(budgets["per_run"]["max_pages"])
        self.sanitiser = Sanitiser(sources.get("injection_patterns", []))
        self.store = store
        self.client = client
        self.credential = credential
        self.trace = trace
        self.sleep = sleep

    async def fetch(self, req: FetchRequest) -> FetchResponse:
        url = httpx.URL(req.url)
        if url.scheme != "https" or url.userinfo:
            raise ToolError(400, "https_only", "only plain https URLs are fetched")
        host = url.host.lower()
        dom = self.domains.get(host)
        if dom is None:
            raise ToolError(403, "domain_not_allowed", f"{host} is not on the allow-list")
        if dom["platform"] != req.source:
            raise ToolError(400, "source_mismatch", f"{host} belongs to {dom['platform']}")

        if not await self._robots_allows(host, str(url)):
            metrics.ROBOTS_DENIED.labels(req.source).inc()
            raise ToolError(403, "robots_disallow", f"robots.txt of {host} disallows this path")

        key = hashlib.sha256(
            json.dumps([req.method, str(url), req.params, req.json_body], sort_keys=True).encode()
        ).hexdigest()
        cached = await self.store.get_cached(key)
        if cached is not None:
            metrics.FETCH_CACHE_HITS.labels(req.source).inc()
            return FetchResponse(**cached, cached=True)

        if req.run_id and await self.store.count_run(req.run_id, "pages") > self.max_pages:
            raise ToolError(429, "budget_exceeded", "page budget for this run is spent")
        await self._rate_limit(host, float(dom["rate"]), int(dom["burst"]))

        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        token = self.credential(dom.get("credential"))
        if token:
            headers["Authorization"] = f"Bearer {token}"
        start = time.perf_counter()
        try:
            resp = await self.client.request(
                req.method, url, params=req.params, json=req.json_body, headers=headers,
                timeout=self.timeout,
            )
        except httpx.TimeoutException as exc:
            metrics.FETCH_TOTAL.labels(req.source, "timeout").inc()
            raise ToolError(504, "upstream_timeout", f"{host} did not answer in time") from exc
        except httpx.TransportError as exc:
            metrics.FETCH_TOTAL.labels(req.source, "unreachable").inc()
            raise ToolError(502, "upstream_unreachable", f"{host} unreachable") from exc
        if len(resp.content) > self.max_bytes:
            raise ToolError(502, "too_large", "response body over the size cap")

        ctype = resp.headers.get("content-type", "").split(";")[0].strip()
        body: Any
        try:
            body = resp.json() if "json" in ctype else resp.text
        except ValueError:
            body = resp.text
        clean, removed = self.sanitiser.value(body)
        if removed:
            metrics.INJECTIONS_BLOCKED.labels(req.source).inc(removed)
        out = {
            "status": resp.status_code,
            "content_type": ctype,
            "body": clean,
            "sanitised_count": removed,
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        metrics.FETCH_TOTAL.labels(req.source, str(resp.status_code)).inc()
        if 200 <= resp.status_code < 300:  # never cache an error
            await self.store.put_cached(key, out, int(dom.get("cache_seconds", 3600)))
        if self.trace and req.run_id:
            self.trace.emit(TraceRecord(
                run_id=req.run_id, step_id=req.step_id or 0, parent_step=req.parent_step,
                agent="tools", kind="tool_call", tool="fetch",
                input={"host": host, "path": url.path, "purpose": req.purpose},
                output={"status": resp.status_code, "sanitised_count": removed},
                latency_ms=(time.perf_counter() - start) * 1000, ts=datetime.now(UTC),
            ))
        return FetchResponse(**out, cached=False)

    async def _rate_limit(self, scope: str, rate: float, burst: int) -> None:
        wait = await self.store.take(scope, rate, burst)
        if 0 < wait <= MAX_RATE_WAIT_S:
            await self.sleep(wait)
            wait = await self.store.take(scope, rate, burst)
        if wait > 0:
            metrics.RATE_LIMITED.labels(scope).inc()
            raise ToolError(429, "rate_limited", f"rate limit for {scope}", retry_after=wait)

    async def _robots_allows(self, host: str, url: str) -> bool:
        text = await self.store.get_robots(host)
        if text is None:
            text, ttl = await self._download_robots(host)
            await self.store.put_robots(host, text, ttl)
        return bool(Protego.parse(text).can_fetch(url, self.user_agent))

    async def _download_robots(self, host: str) -> tuple[str, int]:
        """RFC 9309: 4xx = no rules; 401/403 and unreachable/5xx = disallow (retried soon)."""
        try:
            resp = await self.client.get(
                f"https://{host}/robots.txt", headers={"User-Agent": self.user_agent},
                follow_redirects=True,
                timeout=self.timeout,
            )
        except httpx.HTTPError:
            return DENY_ALL, 300
        if resp.status_code in (401, 403):
            return DENY_ALL, self.robots_ttl
        if 400 <= resp.status_code < 500:
            return "", self.robots_ttl
        if resp.status_code >= 500:
            return DENY_ALL, 300
        return resp.text, self.robots_ttl
