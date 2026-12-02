# 0006 — Knowledge-base snapshot format

| | |
|---|---|
| **Title** | How the card-data snapshot (G§5) is stored and loaded on a fresh cluster |
| **Status** | DECIDED (Member 1, 2026-12-02) |
| **Context** | G§5 asks for a snapshot so the system doesn't depend on a website being up. The demo laptop (design §2.2) starts from an empty cluster, and pods other than M5 have no internet. Measured on 2026-12-02: embedding ~6,000 raw items (≈ 5 chunks each) with fastembed bge-small in Docker on Member 1's laptop runs at ≈ 9 chunks/s and peaks at 2.3 GiB RAM, so rebuilding from raw items takes about an hour. |
| **Options** | (1) Export raw items only and re-run ingestion on seed. (2) JSON lines of cards and chunks with embeddings. (3) `pg_dump --format=custom --data-only` of the kb tables, restored with `pg_restore`. |
| **Decision** | (3) as the seed path (`scripts/export_snapshot.sh`, `scripts/seed_snapshot.sh`, the k8s seed Job uses the same Postgres image). (1) stays available as `python -m ingestion export/seed` for a from-scratch rebuild. |
| **Why** | (1) costs an hour and 2+ GiB on the 11 GB demo laptop. (2) needs our own loader and float encoding for ~30k vectors. (3) is one command each way, compressed, keeps embeddings and ids byte-identical, and needs no Python. |
| **Cost** | The dump is tied to the schema version (`m6_*` migrations); after a schema change, re-export. Stored as a GitHub Release asset (not git). |
| **AI use** | Drafted with Claude Code (`ponytail`) from the measured numbers; accepted. |
