"""POST /llm: the only route to a hosted model (M5 design §5). Adds the key, enforces the run's
LLM budget and the provider's request rate, backs off on 429 (bounded), counts cost, writes a
trace. `hosted_provider` in models.yaml is tried first (gemini), and `backup_provider` (groq) once
if it is unconfigured, rate-limited, down or slow. Both use their OpenAI-compatible
chat/completions (decision 0015)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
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
# Failures that move a call to the backup provider: no key, rate limit, upstream error or
# timeout. A refused model (400) or a spent run budget never does.
BACKUP_ON = {"llm_unconfigured", "rate_limited", "upstream_error", "upstream_timeout",
             "upstream_unreachable", "bad_upstream_response"}
log = logging.getLogger("tools")


class LLMRouter:
    """The /llm entry point: one run-budget check, then the primary provider, then the backup."""

    def __init__(
        self,
        models_cfg: dict[str, Any],
        budgets: dict[str, Any],
        store: Store,
        client: httpx.AsyncClient,
        key_for: Callable[[str], str | None],
        trace: TraceClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        names = [str(models_cfg.get("hosted_provider", "groq"))]
        backup = models_cfg.get("backup_provider")
        if backup and backup not in names:
            names.append(str(backup))
        self.providers = [HostedLLMProxy(models_cfg, n, store, client, key_for(f"{n}_api_key"),
                                         trace, sleep) for n in names]
        self.max_calls = int(budgets["per_run"]["max_llm_calls"])
        self.store = store

    @property
    def sleep(self) -> Callable[[float], Awaitable[None]]:
        return self.providers[0].sleep

    @sleep.setter
    def sleep(self, fn: Callable[[float], Awaitable[None]]) -> None:  # tests replace it
        for p in self.providers:
            p.sleep = fn

    async def complete(self, req: LLMRequest) -> LLMResponse:
        if req.run_id and await self.store.count_run(req.run_id, "llm") > self.max_calls:
            raise ToolError(429, "budget_exceeded", "LLM call budget for this run is spent")
        for n, provider in enumerate(self.providers):
            try:
                return await provider.complete(req)
            except ToolError as exc:
                if exc.code not in BACKUP_ON or n == len(self.providers) - 1:
                    raise
                metrics.LLM_BACKUP.labels(provider.provider).inc()
                log.warning("hosted LLM %s failed (%s); trying %s", provider.provider,
                            exc.code, self.providers[n + 1].provider)
        raise AssertionError("unreachable")  # the loop returns or raises


class HostedLLMProxy:
    def __init__(
        self,
        models_cfg: dict[str, Any],
        provider: str,
        store: Store,
        client: httpx.AsyncClient,
        api_key: str | None,
        trace: TraceClient | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.provider = provider
        cfg = models_cfg[provider]
        self.base_url = cfg["base_url"].rstrip("/")
        self.models: dict[str, dict[str, Any]] = cfg["models"]
        # Callers ask for the model ids in `roles`; a provider maps them to its own ids.
        self.model_map: dict[str, str] = cfg.get("model_map") or {}
        self.default_backoff = float(cfg.get("default_backoff_seconds", 2))
        self.max_backoff = float(cfg.get("max_backoff_seconds", 20))
        # How long a call may queue for the provider's request rate before M5 answers 429.
        # Bounded (CLAUDE.md §1.10) and below the callers' HTTP timeouts (critic: 30 s).
        self.max_rate_wait = float(cfg.get("max_rate_wait_seconds", MAX_RATE_WAIT_S))
        self.store = store
        self.client = client
        self.api_key = api_key
        self.trace = trace
        self.sleep = sleep

    async def complete(self, req: LLMRequest) -> LLMResponse:
        if not self.api_key:
            raise ToolError(503, "llm_unconfigured", f"no {self.provider} key on this cluster")
        asked = req.model or next(iter(self.models))
        model = self.model_map.get(asked, asked)
        spec = self.models.get(model)
        if spec is None:
            raise ToolError(400, "model_not_allowed",
                            f"{asked} is not in models.yaml for {self.provider}")
        rpm = int(spec["rpm"])
        # burst = requests allowed together; the window is burst / rate, so the per-minute rate
        # stays at rpm. Default: a tenth of rpm (Groq's 30 -> 3 per 6 s).
        burst = int(spec.get("burst") or max(1, rpm // 10))
        bucket = (f"{self.provider}:{model}", rpm / 60, burst)
        wait, waited = await self.store.take(*bucket), 0.0
        while wait > 0 and waited + wait <= self.max_rate_wait:  # parallel callers queue
            await self.sleep(wait)
            waited += wait
            wait = await self.store.take(*bucket)
        if wait > 0:
            metrics.RATE_LIMITED.labels(self.provider).inc()
            raise ToolError(429, "rate_limited", f"{self.provider} request rate", retry_after=wait)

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
            raise ToolError(502, "bad_upstream_response",
                            f"unexpected {self.provider} response") from exc
        cost = (t_in * float(spec["price_in"]) + t_out * float(spec["price_out"])) / 1_000_000
        metrics.LLM_CALLS.labels(model, "ok", str(req.fallback).lower()).inc()
        metrics.LLM_COST.labels(model).inc(cost)
        if self.trace and req.run_id:
            self.trace.emit(TraceRecord(
                run_id=req.run_id, step_id=req.step_id or 0, parent_step=req.parent_step,
                agent=req.role, kind="llm_call", tool=self.provider,
                input={"n_messages": len(req.messages)}, output=content[:4000],
                tokens_in=t_in, tokens_out=t_out, cost_usd=cost, latency_ms=latency,
                model=model, provider=self.provider, fallback=req.fallback, ts=datetime.now(UTC),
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
                raise ToolError(504, "upstream_timeout",
                                f"{self.provider} did not answer in time") from exc
            except httpx.TransportError as exc:
                raise ToolError(502, "upstream_unreachable",
                                f"{self.provider} unreachable") from exc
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
        raise ToolError(status, "upstream_error", f"{self.provider} answered {resp.status_code}")
