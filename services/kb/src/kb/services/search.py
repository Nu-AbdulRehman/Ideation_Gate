"""Hybrid retrieval (M6 design §3): vector top-N + keyword top-N → Reciprocal Rank Fusion →
cross-encoder rerank → EvidenceItems whose evidence_id is the chunk id (card_id#cN).
`mode` exists for the retrieval evaluation (vector | keyword | hybrid | hybrid_rerank)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Literal

from prometheus_client import Counter
from redis.asyncio import Redis

from contracts import EvidenceItem, SearchRequest, SearchResponse
from kb.repositories.kb import KbRepository
from kb.services.models import Embed, Rerank

Mode = Literal["vector", "keyword", "hybrid", "hybrid_rerank"]
RRF_K = 60
PER_CARD = 2  # at most this many chunks of one card in a result: evidence from many cards
QUOTE_CHARS = 400
CACHE_HITS = Counter("cache_hits_total", "Cache hits", ["cache"])
CACHE_MISSES = Counter("cache_misses_total", "Cache misses", ["cache"])


def rrf(*ranked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reciprocal Rank Fusion: score = Σ 1 / (k + rank); ties keep first-seen order."""
    score: dict[str, float] = {}
    rows: dict[str, dict[str, Any]] = {}
    for lst in ranked:
        for rank, row in enumerate(lst, start=1):
            cid = row["chunk_id"]
            score[cid] = score.get(cid, 0.0) + 1.0 / (RRF_K + rank)
            rows.setdefault(cid, row)
    return [rows[c] for c in sorted(score, key=lambda c: -score[c])]


def cap_per_card(rows: list[dict[str, Any]], k: int) -> list[int]:
    """Indexes of the first k rows, keeping at most PER_CARD rows per card."""
    seen: dict[str, int] = {}
    keep: list[int] = []
    for i, r in enumerate(rows):
        if seen.get(r["card_id"], 0) < PER_CARD:
            seen[r["card_id"]] = seen.get(r["card_id"], 0) + 1
            keep.append(i)
            if len(keep) == k:
                break
    return keep


def to_evidence(row: dict[str, Any], score: float | None, now: datetime) -> EvidenceItem:
    return EvidenceItem(evidence_id=row["chunk_id"], card_id=row["card_id"],
                        quote=row["text"][:QUOTE_CHARS], source=row["source"], url=row["url"],
                        retrieved_at=now, score=score)


class SearchService:
    def __init__(self, repo: KbRepository, redis: Redis | None, embed: Embed, rerank: Rerank,
                 candidates: int = 50, rerank_top: int = 30, cache_seconds: int = 86400) -> None:
        self.repo, self.redis, self.embed, self.rerank = repo, redis, embed, rerank
        self.candidates, self.rerank_top, self.cache_seconds = candidates, rerank_top, cache_seconds

    async def search(self, req: SearchRequest, mode: Mode = "hybrid_rerank") -> SearchResponse:
        if mode == "hybrid_rerank" and not req.rerank:
            mode = "hybrid"
        index_ver = await self.repo.index_ver()
        # index_ver in the key: a new ingestion can never serve an old result (CLAUDE.md §1.11)
        key = "search:" + hashlib.sha256(json.dumps(
            [req.query, req.k, req.filters.model_dump(mode="json"), mode], sort_keys=True,
        ).encode()).hexdigest() + f":{index_ver}"
        if self.redis is not None:
            try:
                hit = await self.redis.get(key)
            except Exception:  # cache is optional: Redis down means slower, not broken
                hit = None
            if hit:
                CACHE_HITS.labels("search").inc()
                return SearchResponse.model_validate({**json.loads(hit), "cache_hit": True})
            CACHE_MISSES.labels("search").inc()

        items = await self._run(req, mode)
        resp = SearchResponse(items=items, cache_hit=False, index_ver=index_ver)
        if self.redis is not None and items:  # an empty result is not cached
            with contextlib.suppress(Exception):
                await self.redis.set(key, resp.model_dump_json(), ex=self.cache_seconds)
        return resp

    async def _run(self, req: SearchRequest, mode: Mode) -> list[EvidenceItem]:
        now = datetime.now(UTC)
        n, f = self.candidates, req.filters
        if mode == "keyword":
            rows = await self.repo.keyword_top(req.query, f, n)
            return [to_evidence(rows[i], None, now) for i in cap_per_card(rows, req.k)]
        qvec = await asyncio.to_thread(self.embed, req.query)
        if mode == "vector":
            rows = await self.repo.vector_top(qvec, f, n)
            return [to_evidence(rows[i], None, now) for i in cap_per_card(rows, req.k)]
        vec_rows, kw_rows = await asyncio.gather(
            self.repo.vector_top(qvec, f, n), self.repo.keyword_top(req.query, f, n))
        fused = rrf(vec_rows, kw_rows)
        if mode == "hybrid":
            return [to_evidence(fused[i], None, now) for i in cap_per_card(fused, req.k)]
        top = fused[:self.rerank_top]
        if not top:
            return []
        scores = await asyncio.to_thread(self.rerank, req.query, [r["text"] for r in top])
        order = sorted(range(len(top)), key=lambda i: -scores[i])
        ranked = [top[i] for i in order]
        return [to_evidence(ranked[i], scores[order[i]], now) for i in cap_per_card(ranked, req.k)]
