"""Retrieval metrics at card level (D§4 M6): a hit is a result whose card_id is in the query's
hand-labelled relevant set. Results are de-duplicated by card, keeping the first rank."""

from __future__ import annotations

import math
from collections.abc import Iterable


def dedupe(card_ids: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(card_ids))


def recall_at(ranked: list[str], relevant: set[str], k: int) -> float:
    return len(set(ranked[:k]) & relevant) / len(relevant) if relevant else 0.0


def mrr_at(ranked: list[str], relevant: set[str], k: int) -> float:
    return next((1.0 / i for i, c in enumerate(ranked[:k], 1) if c in relevant), 0.0)


def ndcg_at(ranked: list[str], relevant: set[str], k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 1) for i, c in enumerate(ranked[:k], 1) if c in relevant)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(relevant)) + 1))
    return dcg / ideal if ideal else 0.0


def score(results: dict[str, list[str]], relevant: dict[str, set[str]]) -> dict[str, float]:
    """Mean of each metric over queries. `results[qid]` = ranked card ids for that query."""
    rows = []
    for qid, rel in relevant.items():
        ranked = dedupe(results.get(qid, []))
        rows.append((recall_at(ranked, rel, 5), recall_at(ranked, rel, 10),
                     mrr_at(ranked, rel, 10), ndcg_at(ranked, rel, 10)))
    n = len(rows) or 1
    names = ("recall@5", "recall@10", "mrr@10", "ndcg@10")
    return {name: round(sum(r[i] for r in rows) / n, 4) for i, name in enumerate(names)}


if __name__ == "__main__":  # self-check
    assert recall_at(["a", "b", "c"], {"b", "z"}, 2) == 0.5
    assert mrr_at(["a", "b"], {"b"}, 10) == 0.5
    assert ndcg_at(["b", "a"], {"b"}, 10) == 1.0
    assert abs(ndcg_at(["a", "b"], {"b"}, 10) - 1 / math.log2(3)) < 1e-12
    assert score({"q": ["a", "a", "b"]}, {"q": {"b"}})["mrr@10"] == 0.5  # dedupe by card
    print("ok")
