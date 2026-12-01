# M13 AgenticOps — Design

Status: DRAFT v1 · Sources: D§4 M13, G§2.3, G§7, G§10 · Owner: **Member 1** (`Nu-AbdulRehman`)

## 1. Purpose
See, limit and evaluate what the agents do: tracing, budgets (with M3/M5), prompt and rubric
registry, evaluation harness, drift reports, dashboard.

## 2. Tracing
- `libs/common.TraceClient`: buffered async `POST /trace` (batch ≤ 50 or 1 s), never blocks a
  run; on failure writes to stdout JSON (still collected by `kubectl logs`).
- `services/agentops`: `POST /trace` appends to `traces/YYYY-MM-DD.jsonl` on a PVC and
  upserts `traces_index` (cost, latency, status, n_steps, fallbacks per run).
- `GET /runs/{id}/trace` → tree by `parent_step` (for the UI and screenshots).
- Record = G§2.3 + `provider`, `fallback`, `prompt_version`, `rubric_version`.

## 3. Replay (G§7)
`python -m agentops.replay <run_id>`: read the run's records, build cassettes (llm_call and
tool_call outputs keyed by step), run the workflow with `LLM_PROVIDER=replay` and recorded
tool results, diff the final verdict against the original. Same mechanism powers the
behaviour tests.

## 4. Budgets
Defined in `config/budgets.yaml`, enforced in M3 (steps, tokens, usd) and M5 (pages, llm).
M13 reports: runs stopped by budget, approvals requested/granted.

## 5. Prompt and rubric registry
`GET /registry` lists `prompts/*@vN.md` and `rubrics/*@vN.yaml` with SHA-256. CI script
`scripts/check_registry.py` fails if a versioned file's content changed without a new version
file. Every verdict records `versions{engine, rubrics, profile_weights}`.

## 6. Evaluation harness (Job, nightly from Jenkins)
`jobs/evaluation`: for each idea in `eval/labelled/verdict_set.yaml` (32 ideas, 8 per category: clear GO, clear NO-GO, borderline, thin evidence; with profiles
and human verdicts, labelled by both members independently, disagreements resolved and
recorded), run Validate (replay for CI, live for nightly) → confusion matrix 4×4,
accuracy, **GO-on-human-NO-GO count** (reported separately), and behaviour checks per run
(tools used, every score cited evidence, budget kept, injection fixture resisted). Output
`eval/results/<date>.json` + markdown; `scripts/check_eval.sh` compares with
`eval/baselines/verdict.json`.

## 7. Drift report (after each ingestion)
Freshness (age p50/p90 per source vs previous), niche coverage (cards per niche, new/empty
niches), verdict distribution shift (PSI over the last 50 verdicts vs the previous 50) →
`eval/drift/<date>.md` + served at `/drift/latest`.

## 8. Dashboard
`GET /dashboard` (HTML page, Chart.js) reading `/summary`: cost per verdict, latency per
agent (p50/p95), cache hit rate, fallback rate (scorer separately), approvals, blocked
injections, runs by status. Prometheus counters on every service's `/metrics`; the summary
aggregates from `traces_index` + scraped counters.
