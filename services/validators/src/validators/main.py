"""M9 HTTP surface: POST /score/{demand|compdiff|feasibility|risk} (design §5)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from scoring import components as comp

from common.app import make_app
from contracts import Compute, DimensionScore, Goal
from validators.clients import UpstreamError, Upstreams
from validators.config import Settings, load_settings
from validators.scorers import SCORERS, Validators

log = logging.getLogger("validators")


class Idea(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=1000)


class Profile(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: float = Field(ge=0, le=104)
    team_size: int = Field(default=1, ge=1, le=10)
    compute: Compute = "laptop"
    goal: Goal = "portfolio"
    interests: list[str] = Field(default_factory=list, max_length=50)


class ScoreBody(BaseModel):
    idea: Idea
    profile: Profile
    customer: str = Field(default="", max_length=500)  # from INTAKE; feeds the duplicate check
    run_id: str | None = Field(default=None, max_length=100)
    step_id: int | None = Field(default=None, ge=0)


class ScoreResponse(BaseModel):
    scores: list[DimensionScore]
    extras: dict[str, Any]
    evidence_ids: list[str]
    usage: dict[str, float] = Field(default_factory=dict)  # tokens and usd spent on model calls


def create_app(settings: Settings | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or load_settings()
    http = client or httpx.AsyncClient(timeout=s.timeout_s)
    up = Upstreams(http, s.kb_url, s.analyst_url, s.scorer_url, s.tools_url)
    effort = comp.load_effort(s.effort_config)
    prompt = comp.load_prompt(s.components_prompt)
    v = Validators(up, effort, prompt, s.rubric_version, s.search_k, s.agent_model,
                   s.duplicate_cosine, s.deadline_s)

    async def config_loaded() -> None:
        if not effort or not prompt:
            raise RuntimeError("effort config or components prompt missing")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    app = make_app("validators", ready_checks={"config": config_loaded}, lifespan=lifespan)

    @app.exception_handler(UpstreamError)
    async def upstream_down(_req: Request, exc: UpstreamError) -> JSONResponse:
        # Names the dependency, never its address or a stack trace (CLAUDE.md §1.9, §1.21).
        return JSONResponse(status_code=502, content={
            "error": "upstream_unavailable", "dependency": exc.name,
            "message": f"{exc.name} did not answer"})

    @app.post("/score/{scorer}")
    async def score(scorer: str, body: ScoreBody) -> ScoreResponse:
        if scorer not in SCORERS:
            raise HTTPException(404, f"unknown scorer; use one of {sorted(SCORERS)}")
        out = await v.run(scorer, {**body.model_dump(), "profile": body.profile.model_dump()})
        return ScoreResponse(**out)

    return app
