"""M8 HTTP surface: POST /ideate, /gaps, /skeptic (design §6)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from scoring import components as comp

from agents import turns
from agents.config import Settings, load_settings
from agents.kb import KB
from agents.llm import USAGE, Agent, AgentFailed
from common.app import make_app


class Evidence(BaseModel):
    id: str = Field(max_length=100)
    source: str = Field(max_length=40)
    quote: str = Field(max_length=2000)


class Profile(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: float = Field(ge=0, le=104)
    team_size: int = Field(default=1, ge=1, le=10)
    compute: str = "laptop"
    goal: str = "portfolio"
    interests: list[str] = Field(default_factory=list, max_length=50)


class Gap(BaseModel):
    text: str = Field(max_length=500)
    evidence_ids: list[str] = Field(default_factory=list, max_length=10)


class Previous(BaseModel):
    title: str = Field(max_length=200)
    objection: str = Field(max_length=400)


class IdeateBody(BaseModel):
    run_id: str | None = Field(default=None, max_length=100)
    profile: Profile
    niches: list[str] = Field(default_factory=list, max_length=10)
    gaps: list[Gap] = Field(default_factory=list, max_length=20)
    evidence: list[Evidence] = Field(min_length=1, max_length=40)
    previous: list[Previous] = Field(default_factory=list, max_length=10)
    count: int | None = Field(default=None, ge=1, le=10)


class IdeaIn(BaseModel):
    id: str = Field(max_length=100)
    title: str = Field(max_length=200)
    one_liner: str = Field(default="", max_length=400)


class GapsBody(BaseModel):
    run_id: str | None = Field(default=None, max_length=100)
    ideas: list[IdeaIn] = Field(min_length=1, max_length=10)


class SkepticBody(BaseModel):
    run_id: str | None = Field(default=None, max_length=100)
    ideas: list[IdeaIn] | None = Field(default=None, max_length=10)
    idea: dict[str, Any] | None = None
    dimension: str | None = Field(default=None, max_length=30)
    score: dict[str, Any] | None = None
    evidence: list[Evidence] = Field(default_factory=list, max_length=40)


def _load(path: Any) -> dict[str, Any]:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: not a mapping")
    return doc


def create_app(settings: Settings | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or load_settings()
    http = client or httpx.AsyncClient(timeout=s.timeout_s)
    effort = comp.load_effort(s.effort_config)
    kb = KB(http, s.kb_url)
    agents = {n: Agent(http, s.tools_url, s.agent_model,
                       _load(s.prompts_dir / f"{s.prompts[n]}.yaml"), s.fallback_model)
              for n in ("ideator", "gap_analyst", "skeptic")}

    def metered() -> dict[str, float]:
        usage = {"tokens": 0.0, "usd": 0.0}
        USAGE.set(usage)  # the turn's model calls add to it; the route returns it
        return usage

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    async def kb_reachable() -> None:
        resp = await http.get(f"{s.kb_url.rstrip('/')}/health")
        resp.raise_for_status()

    app = make_app("agents", ready_checks={"kb": kb_reachable}, lifespan=lifespan)

    @app.exception_handler(AgentFailed)
    async def failed(_req: Request, exc: AgentFailed) -> JSONResponse:
        return JSONResponse(status_code=502, content={
            "error": "upstream_unavailable", "dependency": exc.dependency,
            "message": f"{exc.dependency} did not give a usable answer"})

    @app.post("/ideate")
    async def ideate(body: IdeateBody) -> dict[str, Any]:
        usage = metered()
        out = await turns.ideate(agents["ideator"], kb, effort, body.model_dump(), s.max_ideas,
                                 s.dup_similarity, s.effort_slack, s.copy_without_customer)
        return {**out, "usage": usage}

    @app.post("/gaps")
    async def gaps(body: GapsBody) -> dict[str, Any]:
        usage = metered()
        return {**await turns.gaps(agents["gap_analyst"], kb, body.model_dump()), "usage": usage}

    @app.post("/skeptic")
    async def skeptic(body: SkepticBody) -> dict[str, Any]:
        if (body.ideas is None) == (body.idea is None):
            return JSONResponse(status_code=422, content={  # type: ignore[return-value]
                "error": "validation", "message": "send either ideas or idea"})
        usage = metered()
        out = await turns.skeptic(agents["skeptic"], kb, body.model_dump(), s.max_objections)
        return {**out, "usage": usage}

    return app
