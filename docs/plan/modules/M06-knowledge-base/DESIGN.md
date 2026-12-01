# M6 Knowledge Base (RAG) — Design

Status: DRAFT v1 · Sources: D§4 M6, G§2.2, G§8.1, G§11.1 example · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
Searchable memory of ideas and the source of every piece of evidence. Every claim in the
system points to an `evidence_id` served from here.

## 2. Storage (`kb` database, pgvector)
| Table | Columns |
|---|---|
| cards | id (`card_<8hex>`), name, summary, problem, customer, niche_tags text[], stage, funding_usd, source, url, published_at, fetched_at, text, niche_id, is_product bool, is_complaint bool |
| card_sources | card_id, platform, url, fetched_at |
| chunks | chunk_id (`card_x#c0`), card_id, ord, text, embedding vector(384), tsv tsvector, source, published_at, niche_id |
| niches, niche_stats, gaps | written by M7 |
| ingestion_runs, raw_items, scout_state | written by M4/M6i |

Indexes: HNSW on `embedding` (cosine), GIN on `tsv`, btree on `(source)`, `(published_at)`, `(niche_id)`.

## 3. Search pipeline (`POST /search`)
Request: `{query, k=10, filters{source[], niche[], date_from, date_to, kind[]}, rerank=true}`.
1. Embed query (fastembed `BAAI/bge-small-en-v1.5`).
2. Vector top 50: `ORDER BY embedding <=> $q` with filters in `WHERE`.
3. Keyword top 50: `ts_rank_cd(tsv, websearch_to_tsquery($q))` with the same filters.
4. Reciprocal Rank Fusion (k=60) → top 30.
5. Cross-encoder rerank (`Xenova/ms-marco-MiniLM-L-6-v2` via fastembed `TextCrossEncoder`) → top k.
6. Return EvidenceItems `{evidence_id, card_id, quote (chunk text ≤ 400 chars), source, url, retrieved_at, score}`.
Cached in Redis `search:{sha}:{index_ver}` (index_ver bumps after each ingestion).

## 4. Other endpoints
| Method | Path | Purpose |
|---|---|---|
| GET | `/cards/{id}` | full card (UI evidence links) |
| GET | `/evidence/{evidence_id}` | one chunk as EvidenceItem (M12 claim check, id validation) |
| POST | `/evidence/batch` | validate many ids at once → existing subset |
| POST | `/similar` | `{text, k, products_only}` → nearest cards with cosine (duplicate gate, competitors) |
| GET | `/stats` | freshness (age p50/p90 per source), coverage (cards per source/niche), totals, index_ver |

## 5. Retrieval evaluation (D§4 M6, G§8.1)
`eval/retrieval/queries.yaml`: ≥ 20 hand-written queries, each with relevant card ids found by
manual search and the filters used, written **before** tuning by both members (10 each).
Metrics: recall@5, recall@10, MRR@10, nDCG@10. Variants compared for the decision record:
vector only, keyword only, hybrid (RRF), hybrid + rerank. Baseline stored in
`eval/baselines/retrieval.json`; CI test fails if the chosen variant drops below it.

## 6. Freshness and coverage tracking
`/stats` feeds the M13 drift report: card age distribution per source, cards per niche,
niches with < 10 cards flagged as low coverage.

## 7. Kubernetes
Deployment `kb` (fastembed models baked into the image at build time to avoid internet at
runtime), readiness checks DB + model loaded. Memory limit ≈ 512 Mi.
