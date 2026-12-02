"""Frozen card sample for the CI retrieval gate: every card relevant to a query plus a fixed
random set of distractors, with chunk embeddings, as gzipped JSON lines (small enough to
commit). The baseline is measured on this same sample, so the gate catches regressions in
the search code, not changes in the live data.

python eval/retrieval/sample.py export --dsn <kb dsn>     # writes eval/retrieval/sample.jsonl.gz
python eval/retrieval/sample.py load   --dsn <empty migrated kb dsn>
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

import psycopg
import yaml

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "sample.jsonl.gz"
DISTRACTORS = 600  # chosen by md5 order: the same set on every export of the same kb

CARD_COLS = ("id, name, summary, problem, customer, niche_tags, stage, source, url, "
             "published_at, fetched_at, text, is_product, is_complaint, external_key, "
             "embedding::text")
CHUNK_COLS = "chunk_id, card_id, ord, text, embedding::text, source, published_at, is_complaint"


def export(dsn: str) -> int:
    queries = yaml.safe_load((HERE / "queries.yaml").read_text(encoding="utf-8"))["queries"]
    relevant = sorted({c for q in queries for c in q["relevant"]})
    n = 0
    with psycopg.connect(dsn) as conn, gzip.open(SAMPLE, "wt", encoding="utf-8") as f:
        picked = relevant + [r[0] for r in conn.execute(
            "SELECT id FROM cards WHERE id <> ALL(%s) ORDER BY md5(id || 'ideagate') LIMIT %s",
            (relevant, DISTRACTORS)).fetchall()]
        missing = set(relevant) - {r[0] for r in conn.execute(
            "SELECT id FROM cards WHERE id = ANY(%s)", (relevant,))}
        if missing:
            raise SystemExit(f"relevant ids not in the kb: {sorted(missing)}")
        for cid in picked:
            card = conn.execute(f"SELECT {CARD_COLS} FROM cards WHERE id = %s", (cid,)).fetchone()
            chunks = conn.execute(f"SELECT {CHUNK_COLS} FROM chunks WHERE card_id = %s",
                                  (cid,)).fetchall()
            f.write(json.dumps({"card": card, "chunks": chunks}, default=str) + "\n")
            n += 1
    print(f"exported {n} cards to {SAMPLE}")
    return 0


def load(dsn: str) -> int:
    n = 0
    with psycopg.connect(dsn) as conn, gzip.open(SAMPLE, "rt", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            conn.execute(
                "INSERT INTO cards (id, name, summary, problem, customer, niche_tags, stage, "
                "source, url, published_at, fetched_at, text, is_product, is_complaint, "
                "external_key, embedding) VALUES (" + ",".join(["%s"] * 15) + ",%s::vector)",
                row["card"])
            for ch in row["chunks"]:
                conn.execute(
                    "INSERT INTO chunks (chunk_id, card_id, ord, text, embedding, source, "
                    "published_at, is_complaint) VALUES (%s,%s,%s,%s,%s::vector,%s,%s,%s)", ch)
            n += 1
    print(f"loaded {n} cards")
    return 0


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["export", "load"])
    p.add_argument("--dsn", required=True)
    a = p.parse_args()
    sys.exit(export(a.dsn) if a.cmd == "export" else load(a.dsn))
