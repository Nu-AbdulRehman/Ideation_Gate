# M4 Scout agents — Design

Status: DRAFT v1 · Sources: D§4 M4, G§5 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
Bring new public data in from at least 3 sources, scheduled and on demand, only through
the Tool Layer (M5).

## 2. Sources (official APIs)
| Source | Endpoint (through M5) | What we take | Platform tag |
|---|---|---|---|
| Hacker News | `hn.algolia.com/api/v1/search_by_date?tags=show_hn` | launches (title, url, text, points, date) | hackernews |
| Hacker News | `...tags=ask_hn` + Firebase `item/{id}` for top comments | pain points, "I wish there was" | hackernews |
| GitHub | `api.github.com/search/repositories?q=topic:X stars:>30` | products / tools (name, description, topics, stars, dates) | github |
| GitHub | `api.github.com/search/issues?q=label:enhancement is:open repo:...` | missing features, complaints | github |
| Product Hunt | `api.producthunt.com/v2/api/graphql` (posts by topic) | launches (name, tagline, description, topics, votes) | producthunt |
| Reddit (fallback) | `oauth.reddit.com/r/{sub}/search` | pain points | reddit |

Topics list in `config/sources.yaml` (saas, devtools, education, productivity, health,
fintech, ai, …). Keys are not held by scouts; M5 adds them per domain.

## 3. Output
`raw_items(source, external_id, kind[launch|pain|feature_request], url, payload jsonb,
fetched_at)` in the `kb` database, unique on `(source, external_id)`. M6i turns them into cards.

## 4. Modes
- CronJobs: `scout-hn` every 6 h, `scout-github` daily, `scout-ph` daily (suspended in demo overlay).
- Deployment with `POST /scout {query, sources[], max_pages}` for Validate step 2 (on demand),
  which also triggers ingestion of the new items (calls the ingestion package function).
- CLI: `python -m scouts --source hn --since 2025-01-01 --max-pages 200` for the initial load.

## 5. Politeness and failure handling
Per-source page cap and checkpoint cursor (`scout_state` table); M5 enforces rate limits and
robots; scouts back off on 429/5xx (exponential, max 3); a failing source records an
`ingestion_runs` row with the error and does not fail other sources; empty result is a valid
outcome, logged.

## 6. Interfaces
Calls M5 `POST /fetch`. Writes `raw_items`. Exposes `/scout`, `/health`, `/ready` (checks DB
and M5).
