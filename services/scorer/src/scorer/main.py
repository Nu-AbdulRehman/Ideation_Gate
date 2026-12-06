"""M10 HTTP surface: POST /score, GET /health, /ready, /metrics (design §4)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from prometheus_client import Gauge
from pydantic import BaseModel, Field

from common.app import make_app
from contracts import Dimension
from scorer.backends import Backend, BackendError, LlamaCppBackend, OllamaBackend
from scorer.config import Settings, load_settings
from scorer.service import USAGE, Scorer, load_rubrics

log = logging.getLogger("scorer")
LOCAL_UP = Gauge("scorer_local_model_up", "1 when the local model answered the last /ready check")


class EvidenceBlock(BaseModel):
    id: str = Field(pattern=r"^card_[0-9a-f]{8,}#c\d+$")
    source: str = Field(max_length=40)
    quote: str = Field(max_length=2000)


class Idea(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=1000)


class ScoreBody(BaseModel):
    dimension: Dimension
    rubric_version: str = Field(pattern=r"^[a-z_]+@v\d+$")
    idea: Idea
    profile_summary: str = Field(default="", max_length=1000)  # accepted; not in the trained prompt
    features: dict[str, float | int | str | bool | list[str] | None] = Field(default_factory=dict)
    evidence: list[EvidenceBlock] = Field(default_factory=list, max_length=30)
    run_id: str | None = None
    step_id: int | None = Field(default=None, ge=0)


def make_backend(s: Settings) -> Backend:
    if s.backend == "llamacpp":
        return LlamaCppBackend(s.gguf_path, s.timeout_s)
    return OllamaBackend(s.ollama_url, s.ollama_model, s.timeout_s)


def create_app(settings: Settings | None = None, backend: Backend | None = None,
               client: httpx.AsyncClient | None = None) -> FastAPI:
    s = settings or load_settings()
    rubrics = load_rubrics(s.rubrics_dir)
    be = backend or make_backend(s)
    http = client or httpx.AsyncClient(timeout=s.timeout_s)
    scorer = Scorer(be, rubrics, s.tools_url, s.fallback_model, http, s.deadline_s)
    warm = {"ok": False}

    async def can_score() -> None:
        """Ready when this pod can answer a /score: the local model is there, or, if it is not,
        the hosted fallback is reachable through M5. Only when neither is, the pod leaves the
        Service. An Ollama outage must end in a fallback, not in a scorer nobody can call
        (CLAUDE.md §1.9, §1.17)."""
        try:
            if not warm["ok"]:
                await be.warm_up()  # the first success also loads the model
                warm["ok"] = True
            else:
                await be.ping()
            LOCAL_UP.set(1)
            return
        except BackendError:
            LOCAL_UP.set(0)
            warm["ok"] = False  # warm it up again when it comes back
        resp = await http.get(f"{s.tools_url.rstrip('/')}/health")
        resp.raise_for_status()

    async def rubrics_loaded() -> None:
        if not rubrics:
            raise RuntimeError("no rubric files")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()

    app = make_app("scorer", ready_checks={"rubrics": rubrics_loaded, "scoring": can_score},
                   lifespan=lifespan)

    @app.post("/score")
    async def score(body: ScoreBody) -> dict[str, Any]:
        if not scorer.known(body.rubric_version):
            raise HTTPException(422, f"unknown rubric {body.rubric_version}")
        if not body.rubric_version.startswith(body.dimension + "@"):
            raise HTTPException(422, "rubric does not belong to this dimension")
        usage = {"tokens": 0, "usd": 0.0}
        USAGE.set(usage)
        result = await scorer.score(body.model_dump())
        # The score is a DimensionScore; `usage` is an addition (G§1) the caller may charge.
        return {**result.model_dump(mode="json"), "usage": usage}

    return app
