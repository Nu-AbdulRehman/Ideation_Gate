"""M7 batch algorithms (M7 design §2). Pure functions over numpy arrays, no I/O, fixed seeds,
so the same cards always give the same niches, labels and gaps."""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Any

import numpy as np
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics import silhouette_score


def normalise(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    return np.asarray(x / np.where(n == 0, 1, n))


def candidate_ks(n: int, k_values: list[int]) -> list[int]:
    """k from the config list, never more than n/10 (≥ 10 cards per niche on average)."""
    cap = max(2, n // 10)
    ks = [k for k in k_values if 2 <= k <= cap]
    return ks or [min(cap, max(2, n - 1))]


def cluster(vectors: np.ndarray, k_values: list[int], seed: int,
            sample: int) -> tuple[np.ndarray, int]:
    """KMeans with k picked by cosine silhouette. Labels are renumbered by cluster size
    (largest = 0) so niche ids stay stable-ish across rebuilds."""
    x = normalise(vectors)
    best: tuple[float, int, np.ndarray] | None = None
    for k in candidate_ks(len(x), k_values):
        labels = KMeans(n_clusters=k, random_state=seed, n_init=4).fit_predict(x)
        if len(set(labels)) < 2:
            continue
        s = float(silhouette_score(x, labels, metric="cosine",
                                   sample_size=min(sample, len(x)), random_state=seed))
        if best is None or s > best[0]:
            best = (s, k, labels)
    if best is None:
        return np.zeros(len(x), dtype=int), 1
    _, k, labels = best
    sizes = np.bincount(labels, minlength=k)
    order = np.argsort(-sizes, kind="stable")
    remap = np.empty(k, dtype=int)
    remap[order] = np.arange(k)
    return remap[labels], k


def ctfidf_terms(texts: list[str], labels: np.ndarray, k: int, top: int) -> list[list[str]]:
    """Class-based TF-IDF: a term scores high if frequent in one niche and rare elsewhere."""
    docs = [" ".join(t for t, lab in zip(texts, labels, strict=True) if lab == c)
            for c in range(k)]
    vec = CountVectorizer(stop_words="english", token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]{2,}\b",
                          max_features=20000)
    try:
        counts = vec.fit_transform(docs).toarray().astype(float)
    except ValueError:  # no usable words at all
        return [[] for _ in range(k)]
    words = vec.get_feature_names_out()
    tf = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    avg = counts.sum() / k
    idf = np.log(1 + avg / np.maximum(counts.sum(axis=0), 1))
    score = tf * idf
    return [[str(words[i]) for i in np.argsort(-row, kind="stable")[:top] if row[i] > 0]
            for row in score]


def niche_name(terms: list[str], fallback: str) -> str:
    # Hook for LLM naming (cut list, 03-SCHEDULE item 3): top 3 terms, no model call.
    return " / ".join(terms[:3]) or fallback


def months_back(today: date, n: int) -> list[date]:
    """First day of each of the last n months, oldest first, ending with today's month."""
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(date(y, m, 1))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def shares(niche: np.ndarray, total: np.ndarray) -> np.ndarray:
    """A niche's monthly counts as a share of all counts that month. HN is sampled with a
    fixed number of pages per calendar month (scouts backfill), so raw monthly counts are
    capped by the sampling; the share is what actually moves."""
    return np.asarray(np.divide(niche, total, out=np.zeros(len(niche)), where=total > 0))


def trend_slope(share: list[float]) -> float:
    """Least-squares slope of the monthly share, per month, divided by the mean share."""
    y = np.asarray(share, dtype=float)
    if len(y) < 2 or y.mean() == 0:
        return 0.0
    slope = np.polyfit(np.arange(len(y)), y, 1)[0]
    return float(slope / y.mean())


def trend_label(slope: float, size: int, size_cut: float, rising: float) -> str:
    if slope >= rising:
        return "rising"
    if size >= size_cut and slope <= 0:
        return "saturated"
    return "flat"


def far_from_products(complaints: np.ndarray, products: np.ndarray) -> np.ndarray:
    """Max cosine of each complaint chunk to any product card."""
    if len(products) == 0 or len(complaints) == 0:
        return np.zeros(len(complaints))
    return np.asarray((normalise(complaints) @ normalise(products).T).max(axis=1))


def group_gaps(vectors: np.ndarray, distance: float) -> np.ndarray:
    # ponytail: average-linkage agglomerative is O(n^2) memory; input capped by gap_max_input.
    # Upgrade path: cluster per niche, or HDBSCAN, if the complaint set grows past ~5k.
    if len(vectors) < 2:
        return np.zeros(len(vectors), dtype=int)
    return np.asarray(AgglomerativeClustering(
        n_clusters=None, distance_threshold=distance, metric="cosine", linkage="average",
    ).fit_predict(normalise(vectors)))


def gap_id(chunk_ids: list[str]) -> str:
    return "gap_" + hashlib.sha1(",".join(sorted(chunk_ids)).encode()).hexdigest()[:12]


def platforms_count(card_ids: set[str], platforms: dict[str, set[str]]) -> int:
    return len(set().union(*(platforms.get(c, set()) for c in card_ids))) if card_ids else 0


def summarise_gap(members: list[dict[str, Any]], vectors: np.ndarray, max_sim: np.ndarray,
                  platforms: dict[str, set[str]], niche_of: dict[str, int | None],
                  max_evidence: int) -> dict[str, Any]:
    """One gap from its complaint chunks: title from the most central complaint, evidence
    ids are the chunk ids themselves (they exist by construction)."""
    centre = normalise(vectors).mean(axis=0)
    central = int(np.argmax(normalise(vectors) @ centre))
    cards = {m["card_id"] for m in members}
    niches = [niche_of.get(c) for c in cards if niche_of.get(c) is not None]
    chunk_ids = sorted(m["chunk_id"] for m in members)
    return {
        "id": gap_id(chunk_ids),
        "niche_id": max(set(niches), key=niches.count) if niches else None,
        "title": members[central]["name"][:300],
        "evidence_ids": chunk_ids[:max_evidence],
        "n_sources": len(cards),
        "n_platforms": platforms_count(cards, platforms),
        # more complaints, further from any product = a stronger gap
        "strength": round(len(members) * float(1 - max_sim.mean()), 4),
    }
