"""Internal HTTP calls with a timeout and exactly one bounded retry (CLAUDE.md §1.10)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

RETRY_STATUS = {502, 503, 504}


async def call(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    retries: int = 1,
    backoff_s: float = 0.5,
    **kwargs: Any,
) -> httpx.Response:
    """Send a request; retry once on a transport error or a 502/503/504. Never loops forever."""
    for attempt in range(retries + 1):
        try:
            resp = await client.request(method, url, **kwargs)
        except httpx.TransportError:
            if attempt == retries:
                raise
        else:
            if resp.status_code not in RETRY_STATUS or attempt == retries:
                return resp
        await asyncio.sleep(backoff_s * (2**attempt))
    raise AssertionError("unreachable")
