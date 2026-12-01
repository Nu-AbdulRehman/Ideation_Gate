"""HTTP only (G§3 M6 POST /search plus the evidence endpoints in M6 design §4)."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from contracts import EvidenceItem, SearchRequest, SearchResponse
from kb.services.search import Mode, to_evidence

router = APIRouter()


class SearchBody(SearchRequest):
    mode: Mode = "hybrid_rerank"  # evaluation only; callers use the default


class BatchBody(BaseModel):
    ids: list[str] = Field(max_length=200)


class SimilarBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    k: int = Field(default=5, ge=1, le=50)
    products_only: bool = True


@router.post("/search", response_model=SearchResponse)
async def search(body: SearchBody, request: Request) -> SearchResponse:
    req = SearchRequest.model_validate(body.model_dump(exclude={"mode"}))
    result: SearchResponse = await request.app.state.search.search(req, body.mode)
    return result


@router.get("/evidence/{evidence_id}", response_model=EvidenceItem)
async def evidence(evidence_id: str, request: Request) -> EvidenceItem:
    """Ids contain '#': callers must URL-encode it (%23), or use POST /evidence/batch."""
    rows = await request.app.state.repo.chunks([evidence_id])
    if not rows:
        raise HTTPException(404, "unknown evidence id")
    return to_evidence(rows[0], None, datetime.now(UTC))


@router.post("/evidence/batch")
async def evidence_batch(body: BatchBody, request: Request) -> dict[str, Any]:
    """Return only the ids that exist: invented ids are dropped by code (CLAUDE.md §1.4)."""
    rows = await request.app.state.repo.chunks(list(dict.fromkeys(body.ids)))
    now = datetime.now(UTC)
    items = [to_evidence(r, None, now) for r in rows]
    found = {i.evidence_id for i in items}
    return {"items": [i.model_dump(mode="json") for i in items],
            "missing": [i for i in body.ids if i not in found]}


@router.get("/cards/{card_id}")
async def card(card_id: str, request: Request) -> dict[str, Any]:
    row = await request.app.state.repo.card(card_id)
    if row is None:
        raise HTTPException(404, "unknown card id")
    result: dict[str, Any] = row
    return result


@router.post("/similar")
async def similar(body: SimilarBody, request: Request) -> dict[str, Any]:
    qvec = await asyncio.to_thread(request.app.state.embed, body.text)
    rows = await request.app.state.repo.similar(qvec, body.k, body.products_only)
    return {"items": [{**r, "cosine": round(float(r["cosine"]), 4)} for r in rows]}


@router.get("/stats")
async def stats(request: Request) -> dict[str, Any]:
    repo = request.app.state.repo
    out: dict[str, Any] = await repo.stats(date.today())
    out["index_ver"] = await repo.index_ver()
    return out
