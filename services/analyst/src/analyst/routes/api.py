"""HTTP only (M7 design §3)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from analyst.services.build import BuildBusy, build
from analyst.services.features import features

router = APIRouter()
log = logging.getLogger("analyst")


class FeaturesBody(BaseModel):
    idea_text: str = Field(min_length=1, max_length=4000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=200)


@router.get("/niches")
async def niches(request: Request, interests: str = Query("", max_length=500),
                 skills: str = Query("", max_length=500),
                 limit: int = Query(10, ge=1, le=100)) -> dict[str, Any]:
    st = request.app.state
    text = " ".join(x for x in (interests.replace(",", " "), skills.replace(",", " ")) if x)
    v = await asyncio.to_thread(st.embed, text) if text.strip() else None
    rows = await st.repo.niches(v, limit)
    for r in rows:
        r["fit"] = round(float(r["fit"]), 4) if r["fit"] is not None else None
    return {"items": rows}


@router.get("/niches/{niche_id}/trend")
async def trend(niche_id: int, request: Request) -> dict[str, Any]:
    niche = await request.app.state.repo.niche(niche_id)
    if niche is None:
        raise HTTPException(404, "unknown niche")
    return {**niche, "series": await request.app.state.repo.series(niche_id)}


@router.get("/gaps")
async def gaps(request: Request, niche: int | None = None,
               limit: int = Query(20, ge=1, le=100)) -> dict[str, Any]:
    return {"items": await request.app.state.repo.gaps(niche, limit)}


@router.post("/features")
async def post_features(body: FeaturesBody, request: Request) -> dict[str, Any]:
    st = request.app.state
    return await features(st.repo, st.embed, st.cfg, body.idea_text, body.evidence_ids)


@router.post("/rebuild", status_code=202)
async def rebuild(request: Request) -> dict[str, str]:
    st = request.app.state
    if st.build_task is not None and not st.build_task.done():
        return {"status": "already_running"}

    async def _run() -> None:
        try:
            await asyncio.to_thread(build, st.settings.kb_database_url, st.cfg)
        except BuildBusy:
            log.info("rebuild skipped: another build holds the lock")
        except Exception:  # a background task's error would otherwise vanish silently
            log.exception("rebuild failed")

    st.build_task = asyncio.get_running_loop().create_task(_run())
    return {"status": "started"}
