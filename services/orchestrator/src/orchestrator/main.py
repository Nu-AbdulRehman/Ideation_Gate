"""M3 HTTP surface (M3 design §7; the gateway's contract in `gateway/clients/upstream.py`)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from common.app import make_app
from common.trace import TraceClient
from orchestrator.clients import Upstreams
from orchestrator.config import Settings, load_settings
from orchestrator.runner import Ctx, Runner
from orchestrator.store import PgStore, Store
from orchestrator.workflows import Workflows, load_yaml

log = logging.getLogger("orchestrator")


class Profile(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    hours_per_week: float = Field(ge=0, le=100)
    weeks_available: float = Field(ge=0, le=104)
    team_size: int = Field(default=1, ge=1, le=10)
    compute: str = "laptop"
    goal: Literal["startup", "portfolio", "course_project"] = "portfolio"
    interests: list[str] = Field(default_factory=list, max_length=50)


class StartRun(BaseModel):
    run_id: str = Field(min_length=1, max_length=100)
    kind: Literal["validate", "discover"]
    user_id: str
    idea_id: str | None = None
    version: int | None = Field(default=None, ge=1)
    idea_text: str | None = Field(default=None, max_length=5000)
    profile: Profile
    profile_version: int | None = None
    niche: str | None = Field(default=None, max_length=200)
    count: int | None = Field(default=None, ge=1, le=10)


class Answer(BaseModel):
    question_id: str
    answer: str = Field(max_length=2000)


class Approval(BaseModel):
    approval_id: str
    decision: Literal["approve", "decline"]


class ChallengeBody(BaseModel):
    run_id: str
    version: int = Field(ge=1)
    dimension: Literal["demand_pain", "competition", "differentiation", "feasibility", "risk",
                       "learning"]
    claim_index: int = Field(default=0, ge=0)


class WhatIfBody(BaseModel):
    run_id: str
    version: int = Field(ge=1)
    new_version: int = Field(ge=1)
    change_index: int = Field(ge=0)


def create_app(settings: Settings | None = None, store: Store | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or load_settings()
    http = client or httpx.AsyncClient()
    st: Store = store or PgStore(s.database_url, s.redis_url)
    up = Upstreams(http, {
        "validators": s.validators_url, "verdict": s.verdict_url, "critic": s.critic_url,
        "kb": s.kb_url, "tools": s.tools_url, "scouts": s.scouts_url, "agents": s.agents_url,
        "analyst": s.analyst_url,
    }, s.timeouts, s.agent_model)
    budgets = load_yaml(s.budgets_config)
    trace = TraceClient(s.agentops_url)
    runner = Runner(st, up, budgets, trace, s.wait_timeout_s, s.max_budget_extensions)
    verdict_cfg = load_yaml(s.verdict_config)
    wf = Workflows(runner, st, up, load_yaml(s.intake_prompt), verdict_cfg["evidence_gate"],
                   s.rubric_set_version, s.scout_estimate_pages, s.max_questions)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if isinstance(st, PgStore):
            await st.open()
        trace.start()
        failed = await st.fail_in_flight("interrupted by a restart; run it again")
        if failed:
            log.warning("marked %d interrupted runs as FAILED", len(failed))
        app.state.ready_checks["state"] = st.ping
        yield
        for task in list(runner.tasks.values()):
            task.cancel()
        await trace.aclose()
        await http.aclose()
        if isinstance(st, PgStore):
            await st.close()

    app = make_app("orchestrator", lifespan=lifespan)

    async def known_run(run_id: str) -> dict[str, Any]:
        row = await st.run(run_id)
        if row is None:
            raise HTTPException(404, "no such run")
        return row

    @app.post("/runs", status_code=202)
    async def start(body: StartRun) -> dict[str, str]:
        row = await known_run(body.run_id)  # the gateway creates the row first
        if row["kind"] != body.kind or row["user_id"] != body.user_id:
            raise HTTPException(409, "that run belongs to something else")
        if row["state"] != "PENDING":  # a retry after it started or finished: do nothing
            return {"run_id": body.run_id}
        profile = body.profile.model_dump()
        if body.kind == "validate":
            if not body.idea_id or body.version is None or not body.idea_text:
                raise HTTPException(422, "validate needs idea_id, version and idea_text")
            payload = {"idea_id": body.idea_id, "version": body.version,
                       "idea_text": body.idea_text, "profile": profile}

            async def work(ctx: Ctx) -> dict[str, Any]:
                return await wf.validate(ctx, payload)

            runner.start(body.run_id, "validate", work)
        else:
            disc = {"user_id": body.user_id, "niche": body.niche, "count": body.count,
                    "profile": profile, "profile_version": body.profile_version}

            async def work_d(ctx: Ctx) -> dict[str, Any]:
                return await wf.discover(ctx, disc)

            runner.start(body.run_id, "discover", work_d)
        return {"run_id": body.run_id}

    @app.get("/runs/{run_id}")
    async def get_run(run_id: str) -> dict[str, Any]:
        return await known_run(run_id)

    @app.post("/runs/{run_id}/answer", status_code=202)
    async def answer(run_id: str, body: Answer) -> dict[str, str]:
        await known_run(run_id)
        if not runner.resume(run_id, body.question_id, body.answer):
            raise HTTPException(409, "the run is not waiting for this answer")
        return {"status": "accepted"}

    @app.post("/runs/{run_id}/approve", status_code=202)
    async def approve(run_id: str, body: Approval) -> dict[str, str]:
        await known_run(run_id)
        if not runner.resume(run_id, body.approval_id, body.decision):
            raise HTTPException(409, "the run is not waiting for this approval")
        return {"status": "accepted"}

    @app.post("/ideas/{idea_id}/challenge", status_code=202)
    async def challenge(idea_id: str, body: ChallengeBody) -> dict[str, str]:
        row = await known_run(body.run_id)
        if row["kind"] != "challenge":
            raise HTTPException(409, "that run belongs to something else")
        if row["state"] != "PENDING":
            return {"run_id": body.run_id}
        payload = body.model_dump()

        async def work(ctx: Ctx) -> dict[str, Any]:
            return await wf.challenge(ctx, idea_id, payload)

        runner.start(body.run_id, "challenge", work)
        return {"run_id": body.run_id}

    @app.post("/ideas/{idea_id}/whatif", status_code=202)
    async def whatif(idea_id: str, body: WhatIfBody) -> dict[str, str]:
        row = await known_run(body.run_id)
        if row["kind"] != "whatif":
            raise HTTPException(409, "that run belongs to something else")
        if row["state"] != "PENDING":
            return {"run_id": body.run_id}
        payload = body.model_dump()

        async def work(ctx: Ctx) -> dict[str, Any]:
            return await wf.whatif(ctx, idea_id, payload)

        runner.start(body.run_id, "whatif", work)
        return {"run_id": body.run_id}

    app.state.runner = runner
    return app
