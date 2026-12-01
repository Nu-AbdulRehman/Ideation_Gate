"""Buffered, fire-and-forget trace client (M13, G§7). A trace outage never fails a run: records
that can't be posted are written to stdout as JSON, where `kubectl logs` still collects them."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import httpx

from contracts import TraceRecord

log = logging.getLogger("common.trace")


class TraceClient:
    def __init__(
        self,
        url: str | None,
        batch_size: int = 50,
        flush_seconds: float = 1.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.url = url.rstrip("/") + "/trace" if url else None
        self.batch_size = batch_size
        self.flush_seconds = flush_seconds
        self._client = client or httpx.AsyncClient(timeout=3.0)
        self._buf: list[TraceRecord] = []
        self._task: asyncio.Task[None] | None = None
        self._pending: set[asyncio.Task[None]] = set()  # keep refs so tasks aren't GC'd

    def emit(self, record: TraceRecord) -> None:
        self._buf.append(record)
        if len(self._buf) < self.batch_size:
            return
        try:
            task = asyncio.get_running_loop().create_task(self.flush())
        except RuntimeError:  # no running loop: the periodic flush or aclose() picks it up
            return
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def flush(self) -> None:
        batch, self._buf = self._buf, []
        if not batch:
            return
        payload = [r.model_dump(mode="json") for r in batch]
        if self.url:
            try:
                resp = await self._client.post(self.url, json={"records": payload})
                resp.raise_for_status()
                return
            except httpx.HTTPError as exc:
                log.warning("trace post failed, falling back to stdout",
                            extra={"fields": {"error": type(exc).__name__}})
        for rec in payload:
            log.info("trace", extra={"fields": {"trace": rec}})

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(self.flush_seconds)
            await self.flush()

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._loop())

    async def aclose(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        await self.flush()
        await self._client.aclose()
