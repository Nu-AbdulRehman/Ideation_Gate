from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from gateway.routes.deps import current_user

router = APIRouter()


@router.get("/ideas")
async def list_ideas(request: Request, page: int = Query(default=1, ge=1, le=1000),
                     uid: str = Depends(current_user)) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = await request.app.state.ideas.history(uid, page)
    return rows


@router.get("/ideas/{idea_id}/versions")
async def versions(idea_id: str, request: Request,
                   uid: str = Depends(current_user)) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = await request.app.state.ideas.versions(uid, idea_id)
    return rows


@router.get("/ideas/{idea_id}/versions/{version}/card")
async def card(idea_id: str, version: int, request: Request,
               uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.ideas.card(uid, idea_id, version)
    return result


@router.get("/compare")
async def compare(request: Request, a: str = Query(max_length=60),
                  b: str = Query(max_length=60),
                  uid: str = Depends(current_user)) -> dict[str, Any]:
    result: dict[str, Any] = await request.app.state.ideas.compare(uid, a, b)
    return result
