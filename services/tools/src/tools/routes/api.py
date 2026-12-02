"""HTTP only: validate input, call the service, map refusals to status codes (G§3)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from contracts import FetchRequest, FetchResponse, LLMRequest, LLMResponse
from tools.services.errors import ToolError

router = APIRouter()


def _refusal(err: ToolError) -> JSONResponse:
    headers = {"Retry-After": str(max(1, round(err.retry_after)))} if err.retry_after else None
    return JSONResponse(status_code=err.status, headers=headers,
                        content={"error": err.code, "message": err.message})


@router.post("/fetch", response_model=FetchResponse)
async def fetch(body: FetchRequest, request: Request) -> FetchResponse | JSONResponse:
    try:
        result: FetchResponse = await request.app.state.fetcher.fetch(body)
        return result
    except ToolError as err:
        return _refusal(err)


@router.post("/llm", response_model=LLMResponse)
async def llm(body: LLMRequest, request: Request) -> LLMResponse | JSONResponse:
    try:
        result: LLMResponse = await request.app.state.llm.complete(body)
        return result
    except ToolError as err:
        return _refusal(err)
