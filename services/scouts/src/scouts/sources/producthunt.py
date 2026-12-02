"""Product Hunt API v2 (official GraphQL, token added by M5): launched products by topic."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from scouts.clients.tools import ToolsClient
from scouts.sources.base import RawItem, ScanArgs, ScanResult, clip

GRAPHQL = "https://api.producthunt.com/v2/api/graphql"
QUERY = """
query Posts($topic: String, $after: String, $postedAfter: DateTime) {
  posts(topic: $topic, first: 20, after: $after, order: NEWEST, postedAfter: $postedAfter) {
    pageInfo { endCursor hasNextPage }
    edges { node {
      id name tagline description url website votesCount createdAt
      topics(first: 5) { edges { node { slug } } }
    } }
  }
}
"""


def pick(node: dict[str, Any]) -> RawItem | None:
    if not node.get("id") or not node.get("name") or not node.get("url"):
        return None
    topics = [e["node"]["slug"] for e in (node.get("topics") or {}).get("edges", [])
              if e.get("node", {}).get("slug")]
    return RawItem(
        source="producthunt", external_id=str(node["id"]), kind="launch", url=node["url"],
        payload={
            "name": clip(node["name"], 300), "tagline": clip(node.get("tagline"), 500),
            "description": clip(node.get("description")), "website": node.get("website"),
            "votes": node.get("votesCount"), "created_at": node.get("createdAt"),
            "topics": topics,
        },
    )


async def scan(
    tools: ToolsClient, args: ScanArgs, cfg: dict[str, Any]
) -> AsyncIterator[ScanResult]:
    topics = [args.query] if args.query else cfg.get("producthunt_topics", [])
    posted_after = datetime.fromtimestamp(args.since_ts, UTC).isoformat() if args.since_ts else None
    for topic in topics:
        after = None
        for _ in range(args.max_pages):
            body = await tools.fetch(GRAPHQL, "producthunt", json_body={
                "query": QUERY,
                "variables": {"topic": topic, "after": after, "postedAfter": posted_after},
            })
            posts = ((body or {}).get("data") or {}).get("posts") or {}
            nodes = [e.get("node", {}) for e in posts.get("edges", [])]
            yield ScanResult([i for n in nodes if (i := pick(n))], {})
            info = posts.get("pageInfo") or {}
            if not info.get("hasNextPage"):
                break
            after = info.get("endCursor")
