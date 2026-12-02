"""Typed client for M5 POST /fetch: the scouts' only way out (D§4 M4, CLAUDE.md §1.7).
Backs off on 429 and 5xx (exponential, at most 3 attempts, each wait capped)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from contracts import FetchRequest, FetchResponse, Source

MAX_ATTEMPTS = 3


class SourceError(Exception):
    """A source failed after bounded retries; the run records it and other sources go on."""


def _error_code(resp: httpx.Response) -> str:
    """M5 refusals are JSON; a proxy in between may answer HTML. Never crash on it."""
    try:
        return str(resp.json().get("error", resp.status_code))
    except ValueError:
        return str(resp.status_code)


class ToolsClient:
    def __init__(
        self,
        base_url: str,
        client: httpx.AsyncClient,
        backoff_max: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.url = base_url.rstrip("/") + "/fetch"
        self.client = client
        self.backoff_max = backoff_max
        self.sleep = sleep

    async def fetch(self, url: str, source: Source, *, params: dict[str, Any] | None = None,
                    json_body: dict[str, Any] | None = None, run_id: str | None = None) -> Any:
        req = FetchRequest(
            url=url, source=source, method="POST" if json_body else "GET",
            params={k: v for k, v in (params or {}).items() if v is not None},
            json_body=json_body, run_id=run_id,
        )
        last = ""
        for attempt in range(MAX_ATTEMPTS):
            wait = 2.0**attempt
            try:
                resp = await self.client.post(self.url, json=req.model_dump(mode="json"),
                                              timeout=60.0)
            except httpx.TransportError as exc:
                last = f"tools unreachable: {type(exc).__name__}"
            else:
                if resp.status_code == 200:
                    out = FetchResponse.model_validate(resp.json())
                    if out.status == 200:
                        return out.body
                    last = f"{source} answered {out.status}"
                    if out.status != 429 and out.status < 500:
                        raise SourceError(last)  # 4xx other than 429: retrying won't help
                elif resp.status_code in (429, 502, 503, 504):
                    last = f"tools {resp.status_code} {_error_code(resp)}"
                    with contextlib.suppress(ValueError):
                        wait = max(wait, float(resp.headers.get("retry-after", wait)))
                else:  # 400/403: refused by allow-list, robots or validation
                    raise SourceError(f"tools refused: {_error_code(resp)}")
            if attempt < MAX_ATTEMPTS - 1:
                await self.sleep(min(wait, self.backoff_max))
        raise SourceError(last)
