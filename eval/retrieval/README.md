# Retrieval evaluation (D§4 M6, G§8.1)

**The queries are written by hand, by both members, before any tuning** (CLAUDE.md §1.14).
Never copy a query or a relevant id from what the system returns: find relevant cards by
reading them yourself (`psql` on the `kb` database, or `GET /cards/{id}`).

## 1. Write the queries (10 each, ≥ 20 total)

Create `eval/retrieval/queries.yaml` (the CI gate activates when this file exists):

```yaml
queries:
  - id: q01
    author: member1            # who wrote it (contribution table)
    query: "offline note taking app for students"
    filters: {}                # optional: {source: [github], kind: [complaint], date_from: 2025-06-01}
    relevant: [card_1a2b3c4d5e6f, card_...]   # every card you judge relevant, found by hand
```

Useful hand searches (read the rows, judge them yourself):

```sql
SELECT id, source, name, left(summary, 80) FROM cards WHERE name ILIKE '%invoice%' OR summary ILIKE '%invoice%';
```

## 2. Measure the four variants

```bash
python eval/retrieval/metrics.py                       # self-check of the metric code
python eval/retrieval/run_eval.py --kb http://127.0.0.1:8106
```

Prints recall@5, recall@10, MRR@10 and nDCG@10 for vector, keyword, hybrid (RRF) and
hybrid + rerank, and saves `eval/results/retrieval-<date>.json` (table for the report and
the hybrid-search decision record).

## 3. Store the baseline (once, deliberately)

`run_eval.py --write-baseline` writes `eval/baselines/retrieval.json` for the chosen
variant. Commit it on its own with the reason. From then on the `retrieval-gate` CI job
fails if a change drops the score below it.
