"""Compare the four retrieval variants on the hand-written queries (D§4 M6, decision record
for hybrid search). Talks to a running kb service, so it measures the deployed code path.

python eval/retrieval/run_eval.py --kb http://127.0.0.1:8106 [--write-baseline]

Writes eval/results/retrieval-<date>.json and prints a markdown table. --write-baseline
copies the chosen variant's numbers to eval/baselines/retrieval.json: do that only after a
deliberate, measured improvement, in its own commit that says why (CLAUDE.md §1.14)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import httpx
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from metrics import score  # noqa: E402

VARIANTS = ("vector", "keyword", "hybrid", "hybrid_rerank")
CHOSEN = "hybrid_rerank"


def load_queries(path: Path) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    queries = data["queries"]
    if len(queries) < 20:
        raise SystemExit(f"{path}: {len(queries)} queries; D§4 M6 needs at least 20")
    for q in queries:
        if not q.get("relevant"):
            raise SystemExit(f"query {q['id']} has no relevant card ids")
    return queries


def run(kb: str, queries: list[dict], k: int = 10) -> dict[str, dict[str, float]]:
    relevant = {q["id"]: set(q["relevant"]) for q in queries}
    table = {}
    with httpx.Client(base_url=kb, timeout=60) as c:
        for mode in VARIANTS:
            results = {}
            for q in queries:
                body = {"query": q["query"], "k": k, "filters": q.get("filters", {}),
                        "mode": mode}
                r = c.post("/search", json=body)
                r.raise_for_status()
                results[q["id"]] = [i["card_id"] for i in r.json()["items"]]
            table[mode] = score(results, relevant)
    return table


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--kb", required=True)
    p.add_argument("--queries", type=Path, default=HERE / "queries.yaml")
    p.add_argument("--write-baseline", action="store_true")
    a = p.parse_args()
    table = run(a.kb, load_queries(a.queries))
    out = HERE.parents[1] / "eval" / "results" / f"retrieval-{date.today()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    cols = list(next(iter(table.values())))
    print("| variant | " + " | ".join(cols) + " |")
    print("|---" * (len(cols) + 1) + "|")
    for mode, m in table.items():
        print(f"| {mode} | " + " | ".join(f"{m[c]:.3f}" for c in cols) + " |")
    if a.write_baseline:
        base = HERE.parents[1] / "eval" / "baselines" / "retrieval.json"
        base.parent.mkdir(parents=True, exist_ok=True)
        base.write_text(json.dumps({"variant": CHOSEN, **table[CHOSEN]}, indent=2) + "\n",
                        encoding="utf-8")
        print(f"baseline written: {base}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
