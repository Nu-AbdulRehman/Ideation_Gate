# M6i Ingestion jobs — Implementation

Owner: **Member 1** · Branch `feat/m6i-*`

## Files
```
jobs/ingestion/src/{cli.py, normalise/{hn.py,github.py,producthunt.py,reddit.py}, extract.py, dedupe.py, chunk.py, embed.py, upsert.py, snapshot.py}
jobs/ingestion/migrations/ (kb schema)   k8s/base/jobs/{ingestion-cronjob.yaml, seed-job.yaml, migrate-kb.yaml}
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | kb migrations | Wed 16–16:30 |
| 2 | Normalisers for 3 sources + fixtures | Wed 16:30–17:30 |
| 3 | Dedupe + chunk + embed + upsert + ingestion_runs | Wed 17:30–19 |
| 4 | Run over all raw items; check counts ≥ 1,500 | Wed 19–20 |
| 5 | LLM extraction for missing problem/customer (batched, cached) | Wed 20–21 |
| 6 | Snapshot export/seed + Release upload | Wed 21–22 |

## Tests
Running twice adds 0 cards (idempotency); same URL with tracking params → one card; every
chunk has a `card_id` that exists; normaliser fixtures produce valid IdeaCards (schema
validation); extraction failure leaves fields empty instead of failing the run.

## Done when
- [ ] `SELECT source, count(*) FROM cards GROUP BY source` shows ≥ 1,500 total across ≥ 3 sources (record in report).
- [ ] Snapshot on a Release; seed Job loads it into an empty cluster.

## Cut if late
Skip LLM extraction; rely on heuristics (problem = summary).
