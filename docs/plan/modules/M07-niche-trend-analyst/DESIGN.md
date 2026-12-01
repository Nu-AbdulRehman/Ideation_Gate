# M7 Niche and Trend Analyst — Design

Status: DRAFT v1 · Sources: D§4 M7, D§3.1 step 2 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
Cluster cards into named niches, track them monthly, label rising / flat / saturated, and
list gaps that feed M8 (ideas) and M9 (features).

## 2. Batch build (`python -m analyst.build`)
1. Load card-level embeddings (mean of chunk embeddings) for product and complaint cards.
2. **Cluster**: KMeans with k chosen by silhouette over {20, 30, 40, 50, 60}, fixed seed.
3. **Name**: c-TF-IDF top 10 terms per cluster + 5 sample card names → agent LLM gives a 2–4
   word niche name (cached; fallback = top 3 terms). Dev: Ollama 14B.
4. **Monthly series** (last 18 months): `launches` = product cards by `published_at`;
   `mentions` = complaint cards. Stored in `niche_stats`.
5. **Trend label**: slope of least-squares fit on log(1 + launches) over the last 12 months,
   normalised by mean. rising if slope ≥ +0.05/month; saturated if size in top quartile and
   slope ≤ 0; else flat (thresholds in config).
6. **Gaps**: for each niche, complaint chunks whose nearest product card (M6 `/similar`) has
   cosine < 0.6 → cluster those complaints (agglomerative, distance 0.35) → gap
   `{id, niche_id, title, evidence_ids[], n_sources, n_platforms, strength}`.

## 3. Service API
| Method | Path | Purpose |
|---|---|---|
| GET | `/niches` | `?interests=&skills=&limit=` → niches with fit score (cosine between profile text and niche centroid) + trend |
| GET | `/niches/{id}/trend` | monthly series + label |
| GET | `/gaps` | `?niche=&limit=` → gaps with evidence ids |
| POST | `/features` | `{idea_text, evidence_ids}` → `{trend_growth, niche_id, niche_label, n_competitors, max_similarity, nearest_product}` |
| POST | `/rebuild` | trigger batch (called by ingestion) |

## 4. Storage
`niches(id, name, size, trend_label, trend_slope, centroid vector(384), top_terms)`,
`niche_stats(niche_id, month, launches, mentions)`, `gaps(...)` in `kb`.

## 5. Kubernetes
Deployment `analyst` + CronJob `analyst-build` daily (suspended in demo; results come with
the snapshot).
