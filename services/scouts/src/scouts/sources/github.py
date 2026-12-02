"""GitHub REST search (official API): repositories by topic = products, open issues labelled
as feature requests = missing features / complaints (M4 design §2)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from scouts.clients.tools import ToolsClient
from scouts.sources.base import RawItem, ScanArgs, ScanResult, clip

REPOS = "https://api.github.com/search/repositories"
ISSUES = "https://api.github.com/search/issues"
ISSUE_QUERIES = ['label:enhancement is:issue is:open reactions:>5',
                 'label:"feature request" is:issue is:open reactions:>5']
PER_PAGE = 100
MAX_SEARCH_PAGES = 10  # the search API stops at 1,000 results per query


def pick_repo(r: dict[str, Any]) -> RawItem | None:
    if not r.get("id") or not r.get("html_url") or r.get("fork"):
        return None
    return RawItem(
        source="github", external_id=f"repo:{r['id']}", kind="product", url=r["html_url"],
        payload={
            "full_name": r.get("full_name"), "description": clip(r.get("description"), 1000),
            "topics": r.get("topics", [])[:20], "stars": r.get("stargazers_count"),
            "homepage": r.get("homepage"), "language": r.get("language"),
            "created_at": r.get("created_at"), "pushed_at": r.get("pushed_at"),
        },
    )


def pick_issue(i: dict[str, Any]) -> RawItem | None:
    if not i.get("id") or not i.get("html_url") or "pull_request" in i:
        return None
    repo = str(i.get("repository_url", "")).split("/repos/")[-1]
    return RawItem(
        source="github", external_id=f"issue:{i['id']}", kind="feature_request",
        url=i["html_url"],
        payload={
            "title": clip(i.get("title"), 300), "body": clip(i.get("body")), "repo": repo,
            "reactions": (i.get("reactions") or {}).get("total_count"),
            "comments": i.get("comments"), "created_at": i.get("created_at"),
        },  # user/assignee dropped (G§5: keep only what a card needs)
    )


def _date(ts: int | None) -> str | None:
    return datetime.fromtimestamp(ts, UTC).date().isoformat() if ts else None


async def scan(
    tools: ToolsClient, args: ScanArgs, cfg: dict[str, Any]
) -> AsyncIterator[ScanResult]:
    started = int(datetime.now(UTC).timestamp())
    since = _date(args.since_ts if args.query else (args.cursor.get("since") or args.since_ts))
    cursor = {"since": started}
    jobs: list[tuple[str, str, Any]] = []
    if args.query:
        jobs.append((REPOS, f"{args.query} in:name,description,readme stars:>10", pick_repo))
        jobs.append((ISSUES, f"{args.query} is:issue is:open", pick_issue))
    else:
        for topic in cfg.get("topics", []):
            q = f"topic:{topic} stars:>30" + (f" pushed:>{since}" if since else "")
            jobs.append((REPOS, q, pick_repo))
        for q in ISSUE_QUERIES:
            jobs.append((ISSUES, q + (f" created:>{since}" if since else ""), pick_issue))
    for url, q, picker in jobs:
        for page in range(1, min(args.max_pages, MAX_SEARCH_PAGES) + 1):
            body = await tools.fetch(url, "github", params={
                "q": q, "sort": "updated", "order": "desc", "per_page": PER_PAGE, "page": page,
            })
            rows = body.get("items", []) if isinstance(body, dict) else []
            yield ScanResult([i for r in rows if (i := picker(r))], cursor)
            if len(rows) < PER_PAGE:
                break
