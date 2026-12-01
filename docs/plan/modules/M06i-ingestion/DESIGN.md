# M6i Ingestion jobs — Design

Status: DRAFT v1 · Sources: D§4 M6i, G§2.1, G§5 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
Turn raw scout items into idea cards, then dedupe, chunk, embed and index them. Repeatable
without duplicates. Target ≥ 1,500 cards from ≥ 3 sources (aim for 2,500).

## 2. Pipeline (`python -m ingestion run [--source s] [--since d]`)
1. **Select** unprocessed `raw_items` (no `processed_at`).
2. **Normalise** per source into an IdeaCard:
   - HN Show: name from title ("Show HN: X – tagline"), summary = tagline, text = story text.
   - HN Ask / GitHub issues / Reddit: `is_complaint=true`, problem = title + first paragraph.
   - GitHub repo: name, description, topics → niche_tags, stars, created_at.
   - Product Hunt: name, tagline, description, topics, votes, launch date, `stage=launched`.
3. **Extract** `problem` and `customer` with heuristics; for cards still missing them, one
   batched agent-LLM call (10 cards per prompt, JSON output, cached by card hash,
   budget-capped). Dev: Ollama 14B; offline-safe.
4. **Dedupe**: canonical URL (lowercase host, strip `utm_*`, trailing slash) unique; then
   near-duplicate if cosine ≥ 0.95 to an existing card with the same name → merge sources into
   `card_sources` instead of a new card.
5. **Chunk**: ≈ 300 tokens, 50 overlap; chunk ids `card_id#c{n}`; every chunk keeps `card_id`.
6. **Embed** with fastembed bge-small (batch 64); build `tsv` from name + summary + text.
7. **Upsert** cards/chunks; mark raw items processed; write `ingestion_runs(run_id, source,
   added, merged, dropped, errors, started_at, finished_at)`; bump `index_ver`.
8. Trigger M7 rebuild and the M13 drift report (HTTP call; failure is logged, not fatal).

## 3. Card id
`card_` + first 8 hex of sha1(canonical_url) → stable across runs (repeatable).

## 4. Snapshot (G§5)
`python -m ingestion export` → `cards.jsonl.gz` + `chunks.parquet` (with embeddings) attached
to a GitHub Release. `python -m ingestion seed --from <release url or file>` loads it on a fresh
cluster (seed Job; in the demo overlay the file is downloaded on the host and mounted, since
pods other than M5 have no internet).

## 5. Kubernetes
CronJob `ingestion` hourly in dev (suspended in demo), Job `seed`, Job `migrate-kb`.
