"""HTTP only (G§3): POST /trace, GET /runs/{id}/trace, /summary, /dashboard, /registry,
POST /drift, GET /drift/latest."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from prometheus_client import Counter
from pydantic import BaseModel, Field

from agentops.repositories.files import latest_report, write_report
from agentops.services import analysis, dashboard
from agentops.services.registry import list_registry
from common import http
from contracts import TraceRecord

log = logging.getLogger("agentops")
router = APIRouter()
TRACE_RECORDS = Counter("trace_records_total", "Trace records stored", ["kind"])


class TraceBatch(BaseModel):
    records: list[TraceRecord] = Field(min_length=1, max_length=500)


@router.post("/trace", status_code=202)
async def store_trace(body: TraceBatch, request: Request) -> dict[str, int]:
    st = request.app.state
    records = [r.model_dump(mode="json") for r in body.records]
    await st.files.append(records)  # the file is the record of truth; index second
    await st.db.upsert_index(records)
    for r in body.records:
        TRACE_RECORDS.labels(r.kind).inc()
    return {"stored": len(records)}


@router.get("/runs/{run_id}/trace")
async def run_trace(request: Request,
                    run_id: str = Path(min_length=1, max_length=100)) -> dict[str, Any]:
    records = request.app.state.files.for_run(run_id)
    if not records:
        raise HTTPException(404, "no trace records for this run in the retained window")
    return {"run_id": run_id, "n_records": len(records), "tree": analysis.run_tree(records)}


async def _summary(request: Request) -> dict[str, Any]:
    st = request.app.state
    s = analysis.summary(st.files.recent())
    cost, n = await st.db.mean_cost_done()
    s.update(cost_per_verdict=cost, verdict_runs=n, runs_by_status=await st.db.runs_by_status(),
             days=st.files.days)
    return s


@router.get("/summary")
async def summary(request: Request) -> dict[str, Any]:
    return await _summary(request)


@router.get("/dashboard", response_class=HTMLResponse)
async def dash(request: Request) -> str:
    return dashboard.render(await _summary(request))


@router.get("/registry")
async def registry(request: Request) -> list[dict[str, Any]]:
    return list_registry(request.app.state.settings.registry_root)


@router.post("/drift")
async def drift(request: Request) -> dict[str, Any]:
    st = request.app.state
    stats: dict[str, Any] | None = None
    if st.settings.kb_url:
        try:
            resp = await http.call(st.http, "GET", f"{st.settings.kb_url.rstrip('/')}/stats",
                                   timeout=5.0)
            resp.raise_for_status()
            stats = resp.json()
        except (httpx.HTTPError, ValueError) as exc:  # report says KB unreachable
            log.warning("kb stats unavailable", extra={"fields": {"error": type(exc).__name__}})
    today = datetime.now(UTC).date().isoformat()
    text, data = analysis.drift_report(stats, await st.db.recent_verdicts(100), today)
    path = write_report(st.settings.reports_dir / "drift", f"{today}.md", text)
    return {**data, "path": str(path), "markdown": text}


@router.get("/drift/latest", response_class=PlainTextResponse)
async def drift_latest(request: Request) -> str:
    text = latest_report(request.app.state.settings.reports_dir / "drift")
    if text is None:
        raise HTTPException(404, "no drift report yet")
    return text
