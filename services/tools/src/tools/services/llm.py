"""POST /llm: the only route to Groq (M5 design §5). Adds the key, enforces the run's LLM
budget and Groq's request rate, backs off on 429 (bounded), counts cost, writes a trace."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from common.trace import TraceClient
from contracts import LLMRequest, LLMResponse, TraceRecord
from tools.repositories.store import Store
from tools.services import metrics
from tools.services.errors import ToolError

MAX_RATE_WAIT_S = 2.0
MAX_ATTEMPTS = 3


class GroqProxy:
    def __init__(
        self,
        models_cfg: dict[str, Any],
        budgets: dict[str, Any],
        store: Store,
        client: httpx.AsyncClient,
        api_key: str | None,
        trace: TraceClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        groq = models_cfg["groq"]
        self.base_url = groq["base_url"].rstrip("/")
        self.models: dict[str, dict[str, Any]] = groq["models"]
        self.default_backoff = float(groq.get("default_backoff_seconds", 2))
        self.max_backoff = float(groq.get("max_backoff_seconds", 20))
        self.max_calls = int(budgets["per_run"]["max_llm_calls"])
        self.store = store
        self.client = client
        self.api_key = api_key
        self.trace = trace
        self.sleep = sleep

    async def complete(self, req: LLMRequest) -> LLMResponse:
        if not self.api_key:
            raise ToolError(503, "llm_unconfigured", "no hosted LLM key on this cluster")
        model = req.model or next(iter(self.models))
        spec = self.models.get(model)
        if spec is None:
            raise ToolError(400, "model_not_allowed", f"{model} is not in models.yaml")
        if req.run_id and await self.store.count_run(req.run_id, "llm") > self.max_calls:
            raise ToolError(429, "budget_exceeded", "LLM call budget for this run is spent")

        rpm = int(spec["rpm"])
        wait = await self.store.take(f"groq:{model}", rpm / 60, max(1, rpm // 10))
        if 0 < wait <= MAX_RATE_WAIT_S:
            await self.sleep(wait)
            wait = await self.store.take(f"groq:{model}", rpm / 60, max(1, rpm // 10))
        if wait > 0:
            metrics.RATE_LIMITED.labels("groq").inc()
            raise ToolError(429, "rate_limited", "Groq request rate", retry_after=wait)

        payload: dict[str, Any] = {
            "model": model,
            "messages": [m.model_dump() for m in req.messages],
            "temperature": req.temperature,
            "max_tokens": req.max_tokens,
        }
        if req.response_format:
            payload["response_format"] = req.response_format
        if spec.get("reasoning_effort"):  # reasoning models: thinking tokens count against limits
            payload["reasoning_effort"] = spec["reasoning_effort"]
        start = time.perf_counter()
        data = await self._post(payload, model, req.fallback)
        latency = (time.perf_counter() - start) * 1000

        try:
            content = data["choices"][0]["message"]["content"] or ""
            usage = data.get("usage") or {}
            t_in, t_out = int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))
        except (KeyError, IndexError, TypeError) as exc:
            raise ToolError(502, "bad_upstream_response", "unexpected Groq response") from exc
        cost = (t_in * float(spec["price_in"]) + t_out * float(spec["price_out"])) / 1_000_000
        metrics.LLM_CALLS.labels(model, "ok", str(req.fallback).lower()).inc()
        metrics.LLM_COST.labels(model).inc(cost)
        if self.trace and req.run_id:
            self.trace.emit(TraceRecord(
                run_id=req.run_id, step_id=req.step_id or 0, parent_step=req.parent_step,
                agent=req.role, kind="llm_call", tool="groq",
                input={"n_messages": len(req.messages)}, output=content[:4000],
                tokens_in=t_in, tokens_out=t_out, cost_usd=cost, latency_ms=latency,
                model=model, provider="groq", fallback=req.fallback, ts=datetime.now(UTC),
            ))
        return LLMResponse(model=model, content=content, tokens_in=t_in, tokens_out=t_out,
                           cost_usd=cost, latency_ms=latency)

    async def _post(self, payload: dict[str, Any], model: str, fallback: bool) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        for attempt in range(MAX_ATTEMPTS):
            try:
                resp = await self.client.post(f"{self.base_url}/chat/completions",
                                              json=payload, headers=headers, timeout=30.0)
            except httpx.TimeoutException as exc:
                metrics.LLM_CALLS.labels(model, "timeout", str(fallback).lower()).inc()
                raise ToolError(504, "upstream_timeout", "Groq did not answer in time") from exc
            except httpx.TransportError as exc:
                raise ToolError(502, "upstream_unreachable", "Groq unreachable") from exc
            if resp.status_code == 200:
                result: dict[str, Any] = resp.json()
                return result
            retryable = resp.status_code == 429 or resp.status_code >= 500
            if not retryable or attempt == MAX_ATTEMPTS - 1:
                break
            wait = self.default_backoff * (2**attempt)
            if resp.status_code == 429:
                with contextlib.suppress(ValueError):
                    wait = float(resp.headers.get("retry-after", wait))
            if wait > self.max_backoff:
                break
            await self.sleep(wait)
        metrics.LLM_CALLS.labels(model, str(resp.status_code), str(fallback).lower()).inc()
        # Upstream error bodies are not passed on: they can echo the request.
        status = 429 if resp.status_code == 429 else 502
        raise ToolError(status, "upstream_error", f"Groq answered {resp.status_code}")
