"""POST /features for M9 (M7 design §3). Every number is computed in code from the kb:
n_sources / n_platforms feed M11's evidence gate, so they come only from evidence ids that
exist (invented ids are dropped and reported), never from a model (CLAUDE.md §1.3, §1.4)."""

from __future__ import annotations

import asyncio
from typing import Any

from analyst.repositories.kb import AnalystRepository
from analyst.services.models import Embed


async def features(repo: AnalystRepository, embed: Embed, cfg: dict[str, Any],
                   idea_text: str, evidence_ids: list[str]) -> dict[str, Any]:
    ids = list(dict.fromkeys(evidence_ids))
    rows = await repo.evidence_cards(ids) if ids else []
    found = {r["chunk_id"] for r in rows}
    cards = {r["card_id"] for r in rows}
    platforms = {p for r in rows for p in (r["platforms"] or [])}

    v = await asyncio.to_thread(embed, idea_text)
    niche = await repo.nearest_niche(v)
    near = await repo.nearest_products(v, int(cfg["competitor_scan"]))
    cut = float(cfg["competitor_cosine"])
    top = near[0] if near else None
    return {
        "n_sources": len(cards),
        "n_platforms": len(platforms),
        "evidence_ids": [i for i in ids if i in found],
        "dropped_ids": [i for i in ids if i not in found],
        "niche_id": niche["id"] if niche else None,
        "niche_label": niche["trend_label"] if niche else None,
        "trend_growth": float(niche["trend_slope"] or 0) if niche else 0.0,
        # ponytail: counts only within the nearest `competitor_scan` products
        "n_competitors": sum(1 for r in near if float(r["cosine"]) >= cut),
        "max_similarity": round(float(top["cosine"]), 4) if top else 0.0,
        "nearest_product": ({"card_id": top["card_id"], "name": top["name"],
                             "cosine": round(float(top["cosine"]), 4),
                             "customer": top["customer"]} if top else None),
    }
