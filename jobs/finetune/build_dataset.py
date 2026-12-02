"""Build the unlabelled M10t dataset: (idea, evidence, dimension, features) rows (M10t design §2).

Ideas come from kb cards: a product card's pitch, or an idea derived from a complaint card.
Evidence is what M6 retrieves for the idea (3–8 chunks), with the idea's own card removed so
it can't count as its own competitor or its own proof. About 15 % of rows get evidence
retrieved for a different idea, to teach low scores and abstention. Dimensions are spread
evenly; score levels are balanced later, after labelling (`split.py`).

Ideas in the verdict labelled set (`eval/labelled/`) are excluded (CLAUDE.md §1.13).

Usage:
  python build_dataset.py --dsn "$KB_DATABASE_URL" --kb-url http://localhost:8002 \
      [--analyst-url http://localhost:8004] --n 400 --out data/raw.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import features as feats
from prompt import DIMENSIONS

RUBRIC_VERSION = 1
WEAK_SHARE = 0.15
K_RETRIEVE = 10
MIN_EVIDENCE, MAX_EVIDENCE = 3, 8
QUOTE_CHARS = 400
REPO = Path(__file__).resolve().parents[2]

# Synthetic student profiles for feasibility/learning rows (the dataset needs a profile;
# real users never enter this file).
PROFILES: tuple[dict[str, Any], ...] = (
    {"skills": ["python", "sql", "fastapi"], "hours_per_week": 10, "weeks_available": 8,
     "compute": "laptop", "goal": "course_project", "interests": ["education", "productivity"]},
    {"skills": ["javascript", "react", "node"], "hours_per_week": 15, "weeks_available": 12,
     "compute": "laptop", "goal": "portfolio", "interests": ["devtools", "saas"]},
    {"skills": ["python", "machine learning", "nlp", "docker"], "hours_per_week": 20,
     "weeks_available": 16, "compute": "free_gpu", "goal": "startup",
     "interests": ["ai", "analytics"]},
    {"skills": ["java", "android"], "hours_per_week": 6, "weeks_available": 6,
     "compute": "laptop", "goal": "course_project", "interests": ["health", "fitness"]},
    {"skills": ["python", "data analysis"], "hours_per_week": 8, "weeks_available": 10,
     "compute": "laptop", "goal": "portfolio", "interests": ["fintech", "automation"]},
    {"skills": ["typescript", "react", "postgres", "docker", "kubernetes"],
     "hours_per_week": 25, "weeks_available": 20, "compute": "paid", "goal": "startup",
     "interests": ["open-source", "self-hosted"]},
)

Search = Callable[[str, int], list[dict[str, Any]]]
Analyst = Callable[[str, list[str]], dict[str, Any]]
Complaints = Callable[[list[str]], set[str]]


def stable_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


def idea_from_card(card: dict[str, Any]) -> dict[str, Any] | None:
    """A product card's pitch is an idea as-is; a complaint becomes 'a tool that fixes it'."""
    name = " ".join(str(card.get("name") or "").split())
    if card.get("is_product"):
        summary = " ".join(str(card.get("summary") or "").split())
        if len(summary) < 20:
            return None
        return {"title": name[:120], "summary": summary[:400], "kind": "product"}
    problem = " ".join(str(card.get("problem") or card.get("summary") or "").split())
    if len(problem) < 30:
        return None
    who = card.get("customer") or "people"
    return {"title": f"Fix: {name[:100]}",
            "summary": f"A tool for {who} who face this problem: {problem[:350]}",
            "kind": "complaint"}


def excluded_ideas(folder: Path) -> tuple[set[str], set[str]]:
    """Card ids and lower-cased titles of every idea in the verdict labelled set."""
    ids: set[str] = set()
    titles: set[str] = set()
    for f in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for key in ("card_id", "source_card_id"):
                if row.get(key):
                    ids.add(str(row[key]))
            idea = row.get("idea") or {}
            title = idea.get("title") if isinstance(idea, dict) else row.get("title")
            if title:
                titles.add(str(title).strip().lower())
    return ids, titles


def pick_evidence(items: list[dict[str, Any]], own_card: str, rng: random.Random,
                  complaints: set[str]) -> list[dict[str, Any]]:
    keep = [i for i in items if i["card_id"] != own_card][:MAX_EVIDENCE]
    if len(keep) < MIN_EVIDENCE:
        return []
    n = rng.randint(MIN_EVIDENCE, len(keep))
    return [{"id": i["evidence_id"], "source": i["source"],
             "quote": " ".join(str(i["quote"]).split())[:QUOTE_CHARS],
             "is_complaint": i["card_id"] in complaints} for i in keep[:n]]


def build(cards: Iterable[dict[str, Any]], n: int, seed: int, search: Search,
          analyst: Analyst, complaints_of: Complaints,
          exclude: tuple[set[str], set[str]] = (set(), set())) -> list[dict[str, Any]]:
    """Rows in the prompt.py raw format, without labels. Deterministic for a given seed."""
    rng = random.Random(seed)
    ex_ids, ex_titles = exclude
    ideas: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for card in cards:
        idea = idea_from_card(card)
        if idea and card["id"] not in ex_ids and idea["title"].lower() not in ex_titles:
            ideas.append((card, idea))
    rng.shuffle(ideas)
    rows: list[dict[str, Any]] = []
    for card, idea in ideas:
        if len(rows) >= n:
            break
        dim = DIMENSIONS[len(rows) % len(DIMENSIONS)]
        weak = rng.random() < WEAK_SHARE
        query_idea = idea
        if weak:  # evidence retrieved for a different idea
            others = [i for c, i in ideas if c["id"] != card["id"]]
            query_idea = rng.choice(others) if others else idea
            weak = query_idea is not idea
        query = f"{query_idea['title']}. {query_idea['summary']}"
        items = search(query, K_RETRIEVE)
        complaints = complaints_of([i["card_id"] for i in items])
        evidence = pick_evidence(items, card["id"], rng, complaints)
        if not evidence:
            continue
        text = f"{idea['title']}. {idea['summary']}"
        an = analyst(text, [e["id"] for e in evidence])
        profile = PROFILES[int(stable_id(card["id"]), 16) % len(PROFILES)]
        idea_out = {"title": idea["title"], "summary": idea["summary"]}
        rows.append({
            "idea_id": "idea_" + stable_id(card["id"]),
            "dimension": dim,
            "rubric_version": f"{dim}@v{RUBRIC_VERSION}",
            "idea": idea_out,
            "features": feats.compute(dim, idea_out, evidence, an, profile),
            "evidence": [{k: e[k] for k in ("id", "source", "quote")} for e in evidence],
            "meta": {"card_id": card["id"], "idea_kind": idea["kind"], "weak_evidence": weak,
                     "profile": profile if dim in ("feasibility", "learning") else None},
        })
    return rows


# ---------- I/O (kept out of build() so tests need no database or services) ----------


def load_cards(dsn: str) -> list[dict[str, Any]]:
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows: list[dict[str, Any]] = conn.execute(
            "SELECT id, name, summary, problem, customer, source, is_product, is_complaint "
            "FROM cards WHERE is_product OR is_complaint ORDER BY id").fetchall()
    return rows


def complaints_from_db(dsn: str) -> Complaints:
    import psycopg

    conn = psycopg.connect(dsn, autocommit=True)

    def lookup(card_ids: list[str]) -> set[str]:
        rows = conn.execute("SELECT id FROM cards WHERE is_complaint AND id = ANY(%s)",
                            (card_ids,)).fetchall()
        return {r[0] for r in rows}

    return lookup


def kb_search(kb_url: str) -> Search:
    import httpx

    client = httpx.Client(base_url=kb_url.rstrip("/"), timeout=30.0)

    def search(query: str, k: int) -> list[dict[str, Any]]:
        resp = client.post("/search", json={"query": query[:1000], "k": k})
        resp.raise_for_status()
        items: list[dict[str, Any]] = resp.json()["items"]
        return items

    return search


def analyst_features(analyst_url: str | None) -> Analyst:
    if not analyst_url:
        return lambda _text, _ids: {}
    import httpx

    client = httpx.Client(base_url=analyst_url.rstrip("/"), timeout=30.0)

    def get(text: str, ids: list[str]) -> dict[str, Any]:
        resp = client.post("/features", json={"idea_text": text[:4000], "evidence_ids": ids})
        resp.raise_for_status()
        out: dict[str, Any] = resp.json()
        return out

    return get


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="build_dataset")
    p.add_argument("--dsn", required=True, help="kb database (read-only use)")
    p.add_argument("--kb-url", required=True, help="M6 kb service")
    p.add_argument("--analyst-url", help="M7 analyst service (competition features)")
    p.add_argument("--n", type=int, default=400)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--labelled-dir", type=Path, default=REPO / "eval" / "labelled")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    rows = build(load_cards(a.dsn), a.n, a.seed, kb_search(a.kb_url),
                 analyst_features(a.analyst_url), complaints_from_db(a.dsn),
                 excluded_ideas(a.labelled_dir))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    by_dim = {d: sum(r["dimension"] == d for r in rows) for d in DIMENSIONS}
    weak = sum(r["meta"]["weak_evidence"] for r in rows)
    print(json.dumps({"rows": len(rows), "by_dimension": by_dim, "weak_evidence": weak}))
    return 0 if len(rows) >= a.n else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
