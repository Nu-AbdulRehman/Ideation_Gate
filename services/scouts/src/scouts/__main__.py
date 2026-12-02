"""CLI for CronJobs and the initial load:
python -m scouts --source hackernews|github|producthunt|all [--max-pages N] [--since YYYY-MM-DD]
Exit code 1 if any source failed (so a CronJob shows it); the others still ran."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime

import httpx
from psycopg_pool import AsyncConnectionPool

from common.logs import setup_logging
from scouts.clients.tools import ToolsClient
from scouts.config import get_settings, load_sources
from scouts.repositories.raw_items import RawItemRepository
from scouts.services.runner import SCANNERS, run_source


async def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="scouts")
    p.add_argument("--source", required=True, choices=[*SCANNERS, "all"])
    p.add_argument("--max-pages", type=int, default=10)
    p.add_argument("--since", help="only items created after this date (YYYY-MM-DD)")
    p.add_argument("--query")
    p.add_argument("--per-month-pages", type=int,
                   help="hackernews backfill: pages per calendar month since --since")
    a = p.parse_args(argv)
    s = get_settings()
    setup_logging("scouts", s.log_level)
    cfg = load_sources(s.sources_config)
    since = (int(datetime.fromisoformat(a.since).replace(tzinfo=UTC).timestamp())
             if a.since else None)
    sources = list(SCANNERS) if a.source == "all" else [a.source]
    async with AsyncConnectionPool(s.kb_database_url, min_size=1, max_size=2) as pool, \
            httpx.AsyncClient() as http:
        repo = RawItemRepository(pool)
        tools = ToolsClient(s.tools_url, http, s.backoff_max_seconds)
        results = [await run_source(src, repo, tools, cfg, a.max_pages, a.query, since,
                                    a.per_month_pages)
                   for src in sources]
    print(json.dumps([asdict(r) for r in results]))
    return 1 if any(r.error for r in results) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
