"""HTTP surface of M11: POST /verdict, /whatif, /challenge-apply; GET /health, /ready."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from verdict.config import load_settings
from verdict.engine import ConfigError, VerdictConfig, challenge, evaluate, load_config
from verdict.schemas import ChallengeRequest, ChallengeResult, Verdict, VerdictInput, WhatIfRequest


def create_app(config_path: str | None = None) -> FastAPI:
    path = config_path or load_settings().config_path
    cfg: VerdictConfig | None = None
    config_error: str | None = None
    try:
        cfg = load_config(path)
    except ConfigError as exc:  # stay up so /ready can say why; /health stays green
        config_error = str(exc)

    app = FastAPI(title="verdict (M11)", version="0.1.0")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_req: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the input back: it may be non-JSON (inf/NaN) or private (CLAUDE.md §1.21).
        errors = [
            {"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")}
            for e in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})

    def rules() -> VerdictConfig:
        if cfg is None:
            raise HTTPException(status_code=503, detail="verdict config not loaded; see /ready")
        return cfg

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}  # touches no dependency (CLAUDE.md §1.17)

    @app.get("/ready", response_model=None)
    def ready() -> dict[str, Any] | JSONResponse:
        if cfg is None:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "dependency": "verdict-config",
                    "error": config_error,
                },
            )
        return {"status": "ready", "engine": cfg.engine_version, "weights": cfg.weights_version}

    @app.post("/verdict")
    def verdict(body: VerdictInput) -> Verdict:
        return evaluate(body, rules())

    @app.post("/whatif")
    def whatif(body: WhatIfRequest) -> Verdict:
        inp = body.verdict_input
        cur = inp.score_map()[body.change.dimension]
        if cur.score is None:
            raise HTTPException(
                status_code=422,
                detail=f"{body.change.dimension} abstained; re-run its scorer with evidence",
            )
        changed = inp.with_scores(
            {body.change.dimension: cur.model_copy(update={"score": body.change.score})}
        )
        return evaluate(changed, rules())

    @app.post("/challenge-apply")
    def challenge_apply(body: ChallengeRequest) -> ChallengeResult:
        return challenge(body.verdict_input, body.accepted_objections, rules())

    return app
