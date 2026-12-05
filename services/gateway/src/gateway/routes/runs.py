from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse

from gateway.routes.deps import current_user
from gateway.schemas import AnswerIn, ApproveIn, ChallengeIn, DiscoverIn, ValidateIn, WhatIfIn

router = APIRouter()


@router.post("/validate", status_code=202)
async def validate(body: ValidateIn, request: Request,
                   uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.runs.validate(uid, body.idea_text,
                                                                   body.idea_id)
    return result


@router.post("/discover", status_code=202)
async def discover(body: DiscoverIn, request: Request,
                   uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.runs.discover(uid, body.niche, body.count)
    return result


@router.get("/runs/{run_id}")
async def get_run(run_id: str, request: Request,
                  uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.runs.get(uid, run_id)
    return result


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, uid: str = Depends(current_user),
                     last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    stream = await request.app.state.runs.events(uid, run_id, last_event_id)
    return StreamingResponse(stream, media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/runs/{run_id}/answer", status_code=202)
async def answer(run_id: str, body: AnswerIn, request: Request,
                 uid: str = Depends(current_user)) -> dict[str, str]:
    await request.app.state.runs.answer(uid, run_id, body.question_id, body.answer)
    return {"status": "accepted"}


@router.post("/runs/{run_id}/approve", status_code=202)
async def approve(run_id: str, body: ApproveIn, request: Request,
                  uid: str = Depends(current_user)) -> dict[str, str]:
    await request.app.state.runs.approve(uid, run_id, body.approval_id, body.decision)
    return {"status": "accepted"}


@router.post("/ideas/{idea_id}/challenge", status_code=202)
async def challenge(idea_id: str, body: ChallengeIn, request: Request,
                    uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.runs.challenge(
        uid, idea_id, body.version, body.dimension, body.claim_index)
    return result


@router.post("/ideas/{idea_id}/whatif", status_code=202)
async def whatif(idea_id: str, body: WhatIfIn, request: Request,
                 uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.runs.whatif(
        uid, idea_id, body.version, body.change_index)
    return result
