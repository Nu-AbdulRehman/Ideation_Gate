"""Hacker News through the Algolia search API (official HN search): Show HN = launches,
Ask HN = pain points (M4 design §2). Pages backwards in time by `created_at_i`, because
Algolia caps one query at 1,000 hits."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from scouts.clients.tools import ToolsClient
from scouts.sources.base import RawItem, ScanArgs, ScanResult, clip

ALGOLIA = "https://hn.algolia.com/api/v1/search_by_date"
ITEM_URL = "https://news.ycombinator.com/item?id="
FEEDS = {"show_hn": "launch", "ask_hn": "pain"}
MIN_POINTS = 2  # drops obvious spam / dead posts; keeps small launches
# Scheduled scans only take posts at least a day old, so points have settled before the
# MIN_POINTS filter runs; the cursor then never skips a post that was still fresh.
SETTLE_SECONDS = 86400


def pick(hit: dict[str, Any], kind: str) -> RawItem | None:
    title = hit.get("title")
    oid = hit.get("objectID")
    if not title or not oid or int(hit.get("points") or 0) < MIN_POINTS:
        return None
    hn_url = ITEM_URL + str(oid)
    return RawItem(
        source="hackernews",
        external_id=str(oid),
        kind="launch" if kind == "launch" else "pain",
        url=hit.get("url") or hn_url,
        payload={
            "title": clip(title, 300),
            "story_text": clip(hit.get("story_text")),
            "url": hit.get("url"),
            "hn_url": hn_url,
            "points": hit.get("points"),
            "num_comments": hit.get("num_comments"),
            "created_at": hit.get("created_at"),
            "tags": [t for t in hit.get("_tags", []) if t in FEEDS],
        },  # author dropped: not needed for a card (G§5)
    )


def month_windows(since_ts: int, until_ts: int) -> list[tuple[int, int]]:
    """[start, end) unix-second windows, one per calendar month, newest first."""
    out = []
    d = datetime.fromtimestamp(since_ts, UTC).replace(day=1, hour=0, minute=0, second=0)
    while (start := int(d.timestamp())) < until_ts:
        d = d.replace(year=d.year + 1, month=1) if d.month == 12 else d.replace(month=d.month + 1)
        out.append((max(start, since_ts), min(int(d.timestamp()), until_ts)))
    return out[::-1]


async def backfill(tools: ToolsClient, args: ScanArgs) -> AsyncIterator[ScanResult]:
    """Spread a first load evenly over months, so monthly trends (M7) see every month and
    not only the latest few weeks. Pages per month are capped, so this is a sample."""
    until = int(time.time()) - SETTLE_SECONDS
    newest: dict[str, int] = {}
    for tag, kind in FEEDS.items():
        for start, end in month_windows(args.since_ts or until - 365 * 86400, until):
            for page in range(args.per_month_pages or 1):
                body = await tools.fetch(ALGOLIA, "hackernews", params={
                    "tags": tag, "hitsPerPage": 100, "page": page,
                    "numericFilters": f"created_at_i>={start},created_at_i<{end}",
                })
                hits = body.get("hits", []) if isinstance(body, dict) else []
                stamps = [int(h["created_at_i"]) for h in hits if h.get("created_at_i")]
                if stamps:
                    newest[tag] = max(newest.get(tag, 0), *stamps)
                yield ScanResult([i for h in hits if (i := pick(h, kind))], dict(newest))
                if len(hits) < 100:
                    break


async def scan(
    tools: ToolsClient, args: ScanArgs, cfg: dict[str, Any]
) -> AsyncIterator[ScanResult]:
    if args.per_month_pages and not args.query:
        async for page in backfill(tools, args):
            yield page
        return
    newest = dict(args.cursor)
    for tag, kind in FEEDS.items():
        floor = args.since_ts if args.query else max(args.since_ts or 0, newest.get(tag, 0))
        before: int | None = None if args.query else int(time.time()) - SETTLE_SECONDS
        for _ in range(args.max_pages):
            filters = [f"created_at_i>{floor}"] if floor else []
            if before:
                filters.append(f"created_at_i<{before}")
            body = await tools.fetch(ALGOLIA, "hackernews", params={
                "tags": tag, "hitsPerPage": 100, "query": args.query,
                "numericFilters": ",".join(filters) or None,
            })
            hits = body.get("hits", []) if isinstance(body, dict) else []
            if not hits:
                break
            stamps = [int(h["created_at_i"]) for h in hits if h.get("created_at_i")]
            if not args.query and stamps:
                newest[tag] = max(newest.get(tag, 0), max(stamps))
            items = [i for h in hits if (i := pick(h, kind))]
            yield ScanResult(items, dict(newest))
            if not stamps or len(hits) < 100:
                break
            before = min(stamps)
