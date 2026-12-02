"""POST /scout: HTTP only (validation and the page cap), the work is in services/runner."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from scouts.services.runner import run_source


class ScoutRequest(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    sources: list[Literal["hackernews", "github", "producthunt"]] = Field(
        default=["hackernews", "github"], min_length=1, max_length=3)
    max_pages: int = Field(default=2, ge=1)
    run_id: str | None = None


router = APIRouter()


@router.post("/scout")
async def scout(body: ScoutRequest, request: Request) -> dict[str, Any]:
    st = request.app.state
    pages = min(body.max_pages, st.settings.on_demand_max_pages)  # hard cap (CLAUDE.md §1.10)
    results = [await run_source(src, st.repo, st.tools, st.cfg, pages, body.query)
               for src in dict.fromkeys(body.sources)]
    return {"max_pages": pages, "results": [asdict(r) for r in results]}
