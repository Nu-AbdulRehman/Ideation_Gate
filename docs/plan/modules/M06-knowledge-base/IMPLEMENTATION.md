# M6 Knowledge Base — Implementation

Owner: **Member 1** · Branch `feat/m6-*`

## Files
```
services/kb/src/{routes/search.py, routes/cards.py, services/search.py, services/rerank.py, services/embed.py, repositories/chunks.py, repositories/cards.py, config.py}
services/kb/Dockerfile (downloads fastembed models in the build stage)
eval/retrieval/{queries.yaml, run_eval.py, test_retrieval_gate.py}   eval/baselines/retrieval.json
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | `kb` schema (cards, chunks, indexes) as Alembic migration in `jobs/ingestion` | Wed 16–17 |
| 2 | Vector + keyword queries with filters | Thu 09–10 |
| 3 | RRF + rerank + EvidenceItem output + cache | Thu 10–11 |
| 4 | `/cards`, `/evidence`, `/evidence/batch`, `/similar`, `/stats` | Thu 11–12 |
| 5 | Write 20 queries by hand (both members, Wed 22–23) | Wed night |
| 6 | `run_eval.py` over 4 variants → table + baseline; CI gate test | Thu 12–13 |

## Tests
Filters narrow results; every result has an `evidence_id` that `/evidence` resolves;
`/evidence/batch` drops invented ids; rerank changes order on a fixture; cache hit on repeat;
retrieval gate test compares with baseline.

## Done when
- [ ] Hybrid + rerank deployed; results table for the report and decision record.
- [ ] Retrieval gate is a required CI check.
- [ ] Screenshot of the retrieval result.

## Cut if late
Rerank top 10 instead of 30.
