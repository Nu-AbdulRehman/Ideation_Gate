"""M12 HTTP surface: POST /check, /input-rail, /budget-gate (design §2)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from common.app import make_app
from critic.budget import decide
from critic.check import USAGE, CheckerDown, ClaimChecker, RateLimited
from critic.config import Settings, load_settings
from critic.rail import InputRail

log = logging.getLogger("critic")


class Claim(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class CheckBody(BaseModel):
    claims: list[Claim] = Field(min_length=1, max_length=20)
    run_id: str | None = Field(default=None, max_length=100)


class RailBody(BaseModel):
    text: str = Field(max_length=20000)  # longer text is blocked by the rail, not by a 422
    field: str = Field(default="idea", max_length=40)


class Amounts(BaseModel):
    pages: float = Field(default=0, ge=0)
    tokens: float = Field(default=0, ge=0)
    usd: float = Field(default=0, ge=0)
    steps: float = Field(default=0, ge=0)
    llm_calls: float = Field(default=0, ge=0)


class BudgetBody(BaseModel):
    run_id: str = Field(max_length=100)
    action: str = Field(max_length=100)
    estimate: Amounts
    spent: Amounts = Field(default_factory=Amounts)  # M3's tally for this run


def _yaml(path: Any) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: not a mapping")
    return doc


def create_app(settings: Settings | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or load_settings()
    http = client or httpx.AsyncClient(timeout=s.timeout_s)
    sources = _yaml(s.sources_config)
    rail = InputRail(sources["injection_patterns"], int(sources["input_max_chars"]))
    budgets = _yaml(s.budgets_config)
    checker = ClaimChecker(http, s.kb_url, s.tools_url, _yaml(s.claim_prompt), s.agent_model,
                           float(budgets["critic"]["rate_wait_max_s"]))

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    async def alive(url: str) -> None:
        (await http.get(f"{url.rstrip('/')}/health")).raise_for_status()

    async def kb_ready() -> None:
        await alive(s.kb_url)

    async def tools_ready() -> None:
        await alive(s.tools_url)

    app = make_app("critic", ready_checks={"kb": kb_ready, "tools": tools_ready},
                   lifespan=lifespan)

    app.state.checker = checker

    @app.exception_handler(RateLimited)
    async def limited(_req: Request, exc: RateLimited) -> JSONResponse:
        return JSONResponse(status_code=429, headers={"Retry-After": str(round(exc.retry_after))},
                            content={"error": "rate_limited", "dependency": "model",
                                     "message": "the hosted model's rate limit was reached",
                                     "retry_after": round(exc.retry_after)})

    @app.exception_handler(CheckerDown)
    async def down(_req: Request, exc: CheckerDown) -> JSONResponse:
        return JSONResponse(status_code=502, content={
            "error": "upstream_unavailable", "dependency": exc.name,
            "message": f"{exc.name} did not answer"})

    @app.post("/check")
    async def check(body: CheckBody) -> dict[str, Any]:
        usage = {"tokens": 0.0, "usd": 0.0}
        USAGE.set(usage)
        results = await checker.check_all([c.model_dump() for c in body.claims], body.run_id)
        return {"results": results, "usage": usage}

    @app.post("/input-rail")
    async def input_rail(body: RailBody) -> dict[str, Any]:
        r = rail.check(body.text, body.field)
        # `decision` is what the gateway reads (M1 design §4); `allow` is the M12 design's field.
        out: dict[str, Any] = {"decision": "allow" if r.allow else "block", "allow": r.allow,
                               "redacted_text": r.redacted_text}
        if r.reason:
            out["reason"] = r.reason
        return out

    @app.post("/budget-gate")
    async def budget_gate(body: BudgetBody) -> dict[str, Any]:
        decision, left, why = decide(budgets, body.spent.model_dump(), body.estimate.model_dump())
        return {"decision": decision, "remaining": left, "reason": why}

    return app
