"""Batch rebuild of niches, monthly series, trend labels and gaps (M7 design §2).
Everything is written in one transaction under an advisory lock, so a reader never sees a
half-built set and two builds (CronJob, CLI, POST /rebuild) never overlap."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import psycopg

from analyst.services import algo

log = logging.getLogger("analyst")
LOCK_ID = 4037


class BuildBusy(Exception):
    """Another build holds the lock."""


@dataclass
class BuildSummary:
    cards: int
    niches: int
    gaps: int
    k: int


def _vec(text: str) -> list[float]:
    return [float(x) for x in json.loads(text)]


def _lit(v: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def build(dsn: str, cfg: dict[str, Any], today: date | None = None) -> BuildSummary:
    today = today or date.today()
    with psycopg.connect(dsn) as conn:
        got = conn.execute("SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,)).fetchone()
        if not (got and got[0]):
            raise BuildBusy("a build is already running")
        rows = conn.execute(
            "SELECT id, name, summary, embedding::text, is_product, is_complaint, published_at "
            "FROM cards WHERE embedding IS NOT NULL AND (is_product OR is_complaint) "
            "ORDER BY id").fetchall()
        if len(rows) < 2:
            log.warning("too few cards to build niches", extra={"fields": {"cards": len(rows)}})
            return BuildSummary(len(rows), 0, 0, 0)
        ids = [r[0] for r in rows]
        x = np.array([_vec(r[3]) for r in rows])
        labels, k = algo.cluster(x, list(cfg["k_values"]), int(cfg["seed"]),
                                 int(cfg["silhouette_sample"]))
        terms = algo.ctfidf_terms([f"{r[1]} {r[2]}" for r in rows], labels, k,
                                  int(cfg["top_terms"]))
        sizes = np.bincount(labels, minlength=k)
        size_cut = float(np.quantile(sizes, float(cfg["saturated_quantile"])))
        months = algo.months_back(today, int(cfg["series_months"]))
        month_idx = {m: i for i, m in enumerate(months)}
        launches = np.zeros((k, len(months)), dtype=int)
        mentions = np.zeros((k, len(months)), dtype=int)
        for r, lab in zip(rows, labels, strict=True):
            pub: date | None = r[6]
            i = month_idx.get(pub.replace(day=1)) if pub else None
            if i is None:
                continue
            if r[4]:
                launches[lab, i] += 1
            if r[5]:
                mentions[lab, i] += 1

        conn.execute("DELETE FROM gaps")
        conn.execute("DELETE FROM niche_stats")
        conn.execute("UPDATE cards SET niche_id = NULL WHERE niche_id IS NOT NULL")
        conn.execute("DELETE FROM niches")
        trend_n = int(cfg["trend_months"])
        total = launches.sum(axis=0)[-trend_n:]
        for c in range(k):
            # share of all launches that month, not raw counts (HN is sampled per month)
            slope = algo.trend_slope(algo.shares(launches[c, -trend_n:], total).tolist())
            label = algo.trend_label(slope, int(sizes[c]), size_cut, float(cfg["rising_slope"]))
            centroid = algo.normalise(x[labels == c]).mean(axis=0)
            conn.execute(
                "INSERT INTO niches (id, name, size, trend_label, trend_slope, centroid, "
                "top_terms) VALUES (%s, %s, %s, %s, %s, %s::vector, %s)",
                (c + 1, algo.niche_name(terms[c], f"niche {c + 1}"), int(sizes[c]), label,
                 round(slope, 4), _lit(centroid), terms[c]))
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO niche_stats (niche_id, month, launches, mentions) "
                    "VALUES (%s, %s, %s, %s)",
                    [(c + 1, m, int(launches[c, i]), int(mentions[c, i]))
                     for i, m in enumerate(months)])
        conn.execute(
            "UPDATE cards SET niche_id = v.n FROM (SELECT unnest(%s::text[]) id, "
            "unnest(%s::int[]) n) v WHERE cards.id = v.id",
            (ids, [int(lab) + 1 for lab in labels]))
        conn.execute("UPDATE chunks SET niche_id = cards.niche_id FROM cards "
                     "WHERE chunks.card_id = cards.id")
        n_gaps = _gaps(conn, cfg, rows, x, dict(zip(ids, (int(v) + 1 for v in labels),
                                                     strict=True)))
    log.info("build done", extra={"fields": {"cards": len(rows), "niches": k, "gaps": n_gaps}})
    return BuildSummary(len(rows), k, n_gaps, k)


def _gaps(conn: psycopg.Connection[Any], cfg: dict[str, Any], rows: list[Any], x: np.ndarray,
          niche_of: dict[str, int]) -> int:
    products = x[[i for i, r in enumerate(rows) if r[4]]]
    chunks = conn.execute(
        "SELECT c.chunk_id, c.card_id, k.name, c.embedding::text FROM chunks c "
        "JOIN cards k ON k.id = c.card_id WHERE c.is_complaint ORDER BY c.chunk_id").fetchall()
    if not chunks:
        return 0
    vecs = np.array([_vec(r[3]) for r in chunks])
    max_sim = algo.far_from_products(vecs, products)
    far = [i for i in np.argsort(max_sim, kind="stable") if max_sim[i] < cfg["gap_far_cosine"]]
    far = sorted(far[:int(cfg["gap_max_input"])])  # the least-served complaints first
    if len(far) < int(cfg["gap_min_size"]):
        return 0
    platforms: dict[str, set[str]] = defaultdict(set)
    for card_id, platform in conn.execute(
            "SELECT card_id, platform FROM card_sources WHERE card_id = ANY(%s)",
            ([chunks[i][1] for i in far],)):
        platforms[card_id].add(platform)
    groups = algo.group_gaps(vecs[far], float(cfg["gap_distance"]))
    written = 0
    for g in sorted(set(groups.tolist())):
        idx = [far[j] for j in range(len(far)) if groups[j] == g]
        if len(idx) < int(cfg["gap_min_size"]):
            continue
        members = [{"chunk_id": chunks[i][0], "card_id": chunks[i][1], "name": chunks[i][2]}
                   for i in idx]
        gap = algo.summarise_gap(members, vecs[idx], max_sim[idx], platforms,
                                 dict(niche_of), int(cfg["gap_max_evidence"]))
        conn.execute(
            "INSERT INTO gaps (id, niche_id, title, evidence_ids, n_sources, n_platforms, "
            "strength) VALUES (%(id)s, %(niche_id)s, %(title)s, %(evidence_ids)s, "
            "%(n_sources)s, %(n_platforms)s, %(strength)s) ON CONFLICT (id) DO NOTHING", gap)
        written += 1
    return written
