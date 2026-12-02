"""Run one source: page through it, store raw items, record the run. A failing source is
recorded and does not stop the others (M4 design §5)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any

from prometheus_client import Counter

from scouts.clients.tools import SourceError, ToolsClient
from scouts.repositories.raw_items import RawItemRepository
from scouts.sources import github, hn, producthunt
from scouts.sources.base import ScanArgs, Scanner

log = logging.getLogger("scouts")

SCANNERS: dict[str, Scanner] = {
    "hackernews": hn.scan,
    "github": github.scan,
    "producthunt": producthunt.scan,
}
ITEMS_ADDED = Counter("scout_items_added_total", "New raw items", ["source"])
SCOUT_FAILURES = Counter("scout_failures_total", "Scout runs that failed", ["source"])


@dataclass
class RunSummary:
    source: str
    run_id: str
    added: int
    seen: int
    error: str | None


async def run_source(
    source: str,
    repo: RawItemRepository,
    tools: ToolsClient,
    cfg: dict[str, Any],
    max_pages: int,
    query: str | None = None,
    since_ts: int | None = None,
    per_month_pages: int | None = None,
) -> RunSummary:
    run_id = f"scout-{source}-{uuid.uuid4().hex[:10]}"
    await repo.start_run(run_id, source)
    # A query-scoped (on-demand) scan never moves the scheduled scan's cursor.
    cursor = {} if query else await repo.get_cursor(source)
    added = seen = 0
    error: str | None = None
    last_cursor: dict[str, Any] = cursor
    try:
        args = ScanArgs(max_pages=max_pages, cursor=cursor, query=query, since_ts=since_ts,
                        per_month_pages=per_month_pages)
        async for page in SCANNERS[source](tools, args, cfg):
            seen += len(page.items)
            added += await repo.upsert(page.items)
            last_cursor = page.cursor or last_cursor
    except SourceError as exc:
        error = str(exc)
        SCOUT_FAILURES.labels(source).inc()
        log.warning("scout failed", extra={"fields": {"source": source, "error": error}})
    if error is None and not query and last_cursor:
        await repo.set_cursor(source, last_cursor)  # only after a complete run
    await repo.finish_run(run_id, added, error)
    ITEMS_ADDED.labels(source).inc(added)
    log.info("scout run", extra={"fields": {"source": source, "added": added, "seen": seen}})
    return RunSummary(source, run_id, added, seen, error)
