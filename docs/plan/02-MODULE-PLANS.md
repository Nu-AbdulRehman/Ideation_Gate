# Module plans (M1 to M14)

Status: DRAFT v2 (2026-12-01). Read `01-SYSTEM-DESIGN.md` first.
Model policy (design §3): **the fine-tuned scorer is always local, with Groq as its only
fallback.** Agents use Ollama 14B in dev and Groq at the demo, with a local 3B fallback.

Owners: **A** = Member 1, M. Abdul Rehman (24I-3001, `Nu-AbdulRehman`), Data and Platform.
**B** = Member 2, M. Tahir Habib (24I-3087, `MTH99910`), Agents and Decision, plus
everything that needs Member 2's PC (Ryzen 5 8400F, 31 GB RAM, RX 6700 XT 12 GB): Ollama
host, labelling, the dev/test cluster and Jenkins until Friday. That PC is **not** at the
demo (see design §2.1). Due Sat 5 Dec, 12:00 PM PKT. Hours are focused-work estimates with
AI coding tools. "Cut if late" is the agreed fallback, so nobody has to decide it at 2am.

Every service gets for free from the template: `/health`, `/ready`, `/metrics`,
`config.py`, trace client, JSON logging, Dockerfile, `.dockerignore`, k8s Deployment +
Service + probes, a tests folder.

---

## Shared foundation (Day 0, A leads, ~4 h)

- `libs/contracts`: Pydantic models for IdeaCard, StudentProfile, EvidenceItem,
  DimensionScore, Verdict, TraceRecord, plus request/response models of every internal
  endpoint (G§3). JSON Schema exported to `schemas/` by a script and checked in CI.
- `libs/common`: `Settings` base (pydantic-settings), `make_app()` adding health, ready
  (takes a list of dependency checks), metrics, request-id + `run_id` middleware;
  `TraceClient` (async, fire-and-forget, buffered); `HttpClient` (httpx, timeout, one
  retry with backoff); `LLMClient` (OpenAI-compatible, modes live / record / replay,
  JSON-schema validation, retry once, fallback hook, token + cost accounting).
- `services/_template/` and `scripts/new_service.sh`.
- `docker-compose.yml` with postgres(pgvector), redis and all services.

---

## M1 Web UI and API Gateway (gateway: A, UI: B shell + A pages) · 9 h

**Gateway** (`services/gateway`): public API from G§3.
- Auth: `/auth/register`, `/auth/login` (argon2, JWT in httpOnly cookie, 24 h).
- `/profile` GET/PUT (bumps `profile.version`), `/discover`, `/validate` → forwards to M3,
  returns `run_id`. `/runs/{id}`, `/runs/{id}/events` (SSE reading Redis Stream
  `run:{id}:events` with `XREAD BLOCK`), `/runs/{id}/answer`, `/approve`,
  `/ideas/{id}/challenge`, `/whatif`, `/ideas`, `/ideas/{id}/versions`, `/compare`,
  `/metrics`.
- Rate limits: Redis token bucket per user and per IP; stricter on `/discover` and
  `/validate`. Input validation: Pydantic with max lengths; idea text passes M12 input
  rail before a run starts.
- HPA on CPU (needs `requests.cpu`).

**UI** (`services/ui`): React + Vite + TS, React Query, Tailwind (optional).
Screens: Login/Register · Profile (U1) · Discover form + ranked results (U2) · Validate
form + clarifying question prompt (U5) · Live run panel (agent, tool calls, spend, via
EventSource; U3) · Approval modal with stated cost (U4) · Verdict card (verdict,
stability, 4 gates, six scores with evidence links, weights, confidence; U6, U10) ·
Challenge button per claim (U8) · What-would-make-GO list with Apply → v2 (U7) ·
History + versions + Compare two ideas on six dimensions (U9).
- `config.js` written at container start from `API_BASE_URL` env (no localhost in image).
- **Tests**: Vitest + Testing Library for VerdictCard (each verdict, BORDERLINE,
  INSUFFICIENT EVIDENCE reason), ApprovalModal, ProfileForm validation, LiveRunPanel event
  rendering. Gateway: pytest for auth, rate limit, validation, cache-hit flag.
- **Done when**: U1 to U10 screens demonstrable; component tests in CI.
- **Cut if late**: Compare is a plain table; no styling polish; history without search.

## M2 Profile, Session and Cache (A) · 3 h

- Alembic migrations for all `app` tables (G§2 Figure 1) + `runs`, `run_steps`.
- Layering inside gateway: `routes/ → services/ → repositories/` (Assignment 1 style).
- Cache helper with versioned keys (see design §4); responses carry `cache_hit: true`
  and the trace records it.
- **Tests**: repository tests on a throwaway Postgres (pytest + testcontainers or the
  compose DB); cache key changes when profile, rubric, weights or engine version changes.
- **Done when**: migrations run as a k8s Job / init step; cache hits visible in UI and
  trace.

## M3 Orchestrator (B) · 8 h

- `StateMachine` class: `states`, `transitions`, `async step(run)`; Validate and Discover
  machines (design §5). Run state persisted in `runs` (Postgres via a small repository;
  the orchestrator owns `runs`/`run_steps` tables).
- Events: every transition and tool call → `XADD run:{id}:events` and `POST /trace`.
- Parallel scorers with `asyncio.gather`, per-call timeout, one retry.
- Budget guard: `Budget(steps, tokens, pages, usd)` checked before each call; breach →
  `STOPPED_BUDGET`, or `WAIT_APPROVAL` for deep search with the estimate.
- Pause/resume: `/runs/{id}/answer` and `/approve` move WAIT states forward.
- Re-run only what changed: scorer cache keys (design §4).
- Endpoints (internal): `POST /runs` (kind, idea, profile), `POST /runs/{id}/answer`,
  `/approve`, `POST /ideas/{id}/challenge`, `/whatif`.
- **Tests** (replay cassettes, no network): full Validate happy path; scorer returns
  invalid JSON (retry, then fallback, logged); tool timeout; empty source → INSUFFICIENT
  EVIDENCE; budget exceeded → stop and ask; debate stops at 3 rounds; what-if reruns only
  changed dimensions.
- **Cut if late**: Discover validates only the top 3 survivors.

## M4 Scout agents (A) · 4 h

- One image, `python -m scouts --source hn|github|producthunt [--query q] [--since d]`.
- HN: Algolia `search_by_date` with `tags=show_hn` (launches) and `ask_hn` (pain
  points); GitHub: `search/repositories` by topic (saas, side-project, devtools, …) and
  `issues` labelled `enhancement` on popular repos (missing features); Product Hunt:
  GraphQL `posts` by topic.
- All requests go to M5 `/fetch`; scouts never hold API keys (M5 injects them per
  domain).
- Writes `raw_items` (source, external_id, url, payload, fetched_at); idempotent on
  `(source, external_id)`.
- Per-source checkpoint (last cursor), failure handling: a failed source logs, records
  in `ingestion_runs`, does not fail the others.
- CronJobs: HN every 6 h, GitHub daily, PH daily. Deployment exposes `POST /scout`
  (on-demand, query-scoped, page-capped) for Validate step 2.
- **Tests**: recorded API responses; source failure; empty source; rate-limit 429 →
  backoff.

## M5 Tool Layer (A) · 3 h

- `POST /fetch {url, method, params, source, run_id}` → allow-list (config) → robots.txt
  (`urllib.robotparser`, cached per domain 24 h) → Redis token bucket per domain → Redis
  cache by URL → request with User-Agent `IdeaValidatorBot/1.0 (+repo url)` and
  credentials from Secret per domain → **sanitiser** → response.
- `POST /llm {role, messages, run_id}` → the Groq API with the key from the `llm-keys`
  Secret; per-run budget check, token bucket under Groq's free-tier limits, back-off on 429,
  cost and tokens into the trace. The only route to Groq, for the agents (primary at the
  demo) and for the scorer's fallback.
- Sanitiser: strip HTML/scripts, remove lines matching injection patterns ("ignore
  (all|previous) instructions", "you are now", role tags, `<|im_start|>`, "system
  prompt" …), count removals → `injections_blocked_total`, mark item `sanitised=true`.
- NetworkPolicy: only pods labelled `egress: internet` (M5) get 0.0.0.0/0.
- **Tests**: domain not on allow-list refused; robots disallow refused; rate limit;
  cache hit; poisoned page sanitised.
- **Screenshot**: netpol test (curl from `kb` pod fails, from `tools` pod works).

## M6 Knowledge Base, RAG (A) · 5 h

- `POST /search {query, k, filters: {source[], niche[], date_from, date_to}}` →
  hybrid: pgvector cosine top 50 + Postgres `ts_rank` top 50 → Reciprocal Rank Fusion →
  cross-encoder rerank top 20 → evidence items with `evidence_id = card_id#cN`.
- `GET /cards/{id}`, `GET /evidence/{id}` (for M12 claim checks and UI links),
  `GET /stats` (freshness: age percentiles per source; coverage: cards per niche/source).
- `POST /similar {text}` for duplicate gate and competitor counting.
- **Retrieval eval**: `eval/retrieval/queries.yaml` with ≥ 20 hand-written queries and
  relevant card ids (written by both members **before** tuning); metrics recall@5,
  MRR@10, nDCG@10; `pytest eval/retrieval` compares with `eval/baselines/retrieval.json`
  (CI gate). Compare vector-only, keyword-only, hybrid, hybrid+rerank for the decision
  record and report.
- **Cut if late**: rerank only top 10.

## M6i Ingestion jobs (A) · 3 h

- `raw_items` → normalise to IdeaCard (name, summary, problem, customer, niche_tags,
  stage, url, dates) → dedupe (URL canonical form + near-duplicate by embedding ≥ 0.95)
  → chunk (≈ 300 tokens, overlap 50, every chunk keeps `card_id`) → embed (fastembed) →
  upsert chunks + tsvector.
- Problem/customer extraction: heuristics first; LLM extraction only for cards missing
  them, batched and cached (budget-capped).
- Repeatable: upserts by `(source, external_id)`; second run adds 0 rows (test).
- `ingestion_runs` row per run (added, dropped, errors) → feeds the drift report.
- Snapshot: `scripts/export_snapshot.sh` → `cards.jsonl.gz` (release asset or repo if
  < 20 MB); `seed` Job loads it on a fresh cluster.
- **Done when**: ≥ 1,500 cards from ≥ 3 sources (target 2,500 for margin).

## M7 Niche and Trend Analyst (A) · 4 h

- Batch (`python -m analyst.build`): KMeans (k ≈ 40, chosen by silhouette over 20–60) on
  card embeddings → c-TF-IDF top terms → niche name (one LLM call per niche, cached,
  fallback = top 3 terms).
- Monthly series per niche from `published_at` (launches) and complaint items
  (mentions) for the last 18 months; slope by least squares on log counts →
  rising / flat / saturated (saturated = top-quartile size and slope ≤ 0).
- Gaps: clusters of complaint / feature-request chunks (Ask HN, GitHub issues) whose
  nearest product cards are few or far → `gaps` table with evidence ids.
- Service: `GET /niches?profile=…` (fit score from interests and skills), `GET
  /niches/{id}/trend`, `GET /gaps?niche=…`, `GET /features?idea=…` (trend_growth,
  n_competitors) used by M9.
- **Tests**: deterministic clustering with a fixed seed on a tiny fixture; slope labels.

## M8 Idea Generator agents (B) · 4 h

- Three prompts in `prompts/` (versioned): `ideator@v1` (proposes ideas for the profile
  that cite gap evidence ids), `gap_analyst@v1` (adds complaints and missing features
  with ids), `skeptic@v1` (objections per idea, each with evidence ids).
- Endpoints `POST /ideate`, `/gaps`, `/skeptic`; M3 runs the debate loop, max rounds from
  config (3).
- Code filters: an idea with no valid gap evidence id is dropped; ideas too similar to an
  existing card (M6 `/similar` ≥ threshold) are dropped as "renamed copy" (G§12);
  ideas whose rough effort exceeds the profile's hours are dropped.
- Skeptic objections → M12 `/check`; an idea defeated by an accepted objection on a gate
  dimension is removed.
- **Tests**: replay cassettes; an idea with invented ids is dropped; 3-round stop.

## M9 Validation agents (B) · 4 h

- Four scorers in one service: `POST /score/{scorer}` with idea, profile, evidence.
- Each: compute features in code (from M6/M7: n_sources, n_platforms, complaint_count,
  trend_growth, n_competitors, max_similarity, effort_hours, available_hours) → call M10
  `/score` with rubric + idea + evidence + features → validate → drop ids not in the
  evidence set → if no valid ids, **abstain** (score null, confidence 0).
- Feasibility scorer also returns `components[{name,size}]` for effort hours; Risk scorer
  returns `risk_flags[]`.
- Rubrics: `rubrics/<dimension>@v1.yaml` for all six, anchors 0 to 5, one example per
  level, features list, output schema (G§10). Write on Day 0/1.
- **Tests**: abstain without evidence; invented id dropped; schema-invalid output path.

## M10 Scoring Model (B) · 3 h serving + M10t 6 h

**M10t** (`jobs/finetune`):
1. `build_dataset.py`: sample ≥ 360 (idea, evidence, dimension) triples from the KB,
   spread over six dimensions and all score levels; ideas drawn from cards and generated
   variants, **excluding** labelled-set ideas.
2. `label_with_ollama.py`: draft labels with Qwen2.5 14B on Member 2's PC (resume-safe, writes as it goes) and the rubric (cassettes
   recorded).
3. Hand-check ≥ 60 (both members, 30 each, ~1.5 h): `checked_by` field; these are the test
   set. Split **by idea** 80/20 (`split.py`, asserts no idea overlap).
4. `train.py` on **Member 2's PC** (PyTorch ROCm + PEFT + TRL, plain LoRA, fp16, no
   bitsandbytes or 4-bit; Ollama stopped while it runs), Kaggle/Colab with the same script as
   fallback (Qwen2.5-1.5B-Instruct, LoRA r=16, α=32, lr 2e-4, 3 epochs, batch 4 × accum 2,
   max len 2048, gradient checkpointing): settings logged to `jobs/finetune/runs/<date>.json`.
5. Merge, convert with llama.cpp (`convert_hf_to_gguf.py`, `llama-quantize Q4_K_M`), upload as
   GitHub Release asset.
6. `evaluate.py`: base vs fine-tuned vs **Groq** (the hosted column; Ollama Qwen2.5 14B, the labelling model, as an extra column) on the hand-checked test set → MAE,
   within-1 share, valid-JSON rate, real-evidence-id share, latency, cost → table in
   `eval/results/finetune.json` + markdown; record one case where it did not help.

**M10 serving** (`services/scorer`): FastAPI, `SCORER_BACKEND=ollama|llamacpp`. Demo: Ollama
with CUDA on the demo laptop's RTX 3050 (Q8_0 GGUF, next to the 3B agent fallback model, design §2.2). Fallback: llama-cpp-python in
the pod on CPU (Q4_K_M). `POST /score` (rubric,
idea, evidence) → JSON-schema constrained generation → validate → retry once → fallback
to Groq via M5 `/llm` (the scorer's only fallback; the scorer itself is always local) → else abstain → `fallbacks_total` + trace. initContainer downloads GGUF.
`/ready` true only after the model is loaded. Requests/limits from `kubectl top`.
- **Cut if late**: serve the base model GGUF with the same API while training finishes.

## M11 Verdict Engine (B) · 5 h (Day 0, first thing)

- Pure package `verdict.engine`: `decide(scores, features, profile, config) -> Verdict`,
  `sensitivity(...)`, `what_would_make_go(...)`, `apply_challenge(scores, accepted)`.
- Config from mounted `config/verdict.yaml` (ConfigMap), versioned (`engine`, `weights`).
- What-if search: for each dimension, raise score in 0.5 steps up to +2 (cap 5); also
  lift the floor breach; pick the smallest total change that yields GO and is stable under
  sensitivity; return ordered list.
- `POST /verdict`, `POST /whatif`, `POST /challenge-apply`.
- **Tests (the bulk of the 5 h)**: each gate pass/fail; T_go, T_no, floor and confidence
  exactly at the edge; floor breach with score ≥ T_go → PIVOT; D§5.4 worked example
  (70.5 GO; 69.87 BORDERLINE; Competition 3.0 → 73.5 stable GO); challenge penalties and
  caps; determinism (byte-identical JSON twice); no model import (test greps the package).

## M12 Critic and Guardrails (B) · 3 h

- `POST /check {claims:[{text, evidence_ids}]}`: ids must exist in M6 (code); then a
  support check per (claim, quote) by the agent model (Ollama 14B in dev; Groq at the demo, local 3B fallback) with a strict JSON verdict
  `supported | unsupported | partial`; unsupported claims removed.
- `POST /input-rail {text}`: length, PII regexes (emails, phones), injection heuristics
  + LLM classifier → allow / block with reason.
- `POST /budget-gate {run_id, estimate}`: compares with the remaining budget → `ok` or
  `needs_approval` with the stated cost (U4).
- Challenge (U8): M3 calls skeptic on one claim, then `/check`; defended or removed,
  result shown on the card; accepted objections go to M11 `challenge-apply`.
- **Tests**: unknown id → unsupported; poisoned evidence text not obeyed (replay);
  injection in user input blocked.

## M13 AgenticOps (A) · 6 h

- `POST /trace` (batch) → append to `traces/YYYY-MM-DD.jsonl` on a PVC + row in
  `traces_index`; `GET /runs/{id}/trace` (tree by parent_step).
- `python -m agentops.replay <run_id>`: rebuilds the LLM and tool cassettes from the
  trace and re-runs the workflow in replay mode; diff of outputs.
- Prompt and rubric registry: `GET /registry` lists versions with file hashes; CI check
  fails if a file under `rubrics/` or `prompts/` changed without a version bump.
- Eval harness (`jobs/evaluation`, k8s Job, nightly from Jenkins): runs Validate on the
  labelled set (replay or live), confusion matrix, GO-on-human-NO-GO count, behaviour
  checks (tools used, evidence cited, budget kept, injection resisted) →
  `eval/results/<date>.json`, compared with baseline.
- Drift report after each ingestion: freshness (age percentiles), niche coverage, verdict
  distribution shift (PSI against previous) → markdown in `eval/drift/`.
- Dashboard page: cost per verdict, latency per agent, cache hit rate, fallbacks,
  approvals, blocked injections (reads Postgres + Prometheus counters).

## M14 Platform (A: GitHub, Actions, k8s · B: Jenkins) · 10 h

- **GitHub**: repo, `main` and `dev` protected (PR only, required checks, 1 review),
  issue per task, Conventional Commits, PR template. Merge conflict exercise on Day 0.
- **Actions** `pr-checks.yml`: `lint` (ruff, mypy), `unit` (pytest per service, verdict
  first), `ui` (vitest), `retrieval-gate`, `docker` (matrix over changed services: build +
  Trivy CRITICAL fails), `manifests` (kustomize build | kubeconform). All required.
- **Jenkins**: `jenkins/jenkins:lts` + docker CLI + kubectl image (Dockerfile in
  `infra/jenkins/`); kubeconfig as a credential; SCM poll `H/2 * * * *` on `main`, cron
  nightly. Stages: checkout → build + tag SHA → push to GHCR → `kustomize edit
  set image` + apply → `rollout status` → smoke test (`scripts/smoke_test.sh`: health of
  all, register, validate replay idea) → nightly eval Job + `check_eval.sh`.
- **Kubernetes**: namespace, Deployments/Services, StatefulSet Postgres + Redis with PVCs,
  CronJobs, eval Job, ConfigMaps (generator), Secrets (created by `scripts/create_secrets.sh`
  from local env, never committed), Ingress (Traefik), HPA on gateway,
  `RollingUpdate maxUnavailable: 0`, NetworkPolicies (default-deny egress, allow DNS,
  allow intra-namespace, allow internet only for `egress: internet`).
- Measure: run a load script, `kubectl top pods`, set requests ≈ p95 usage, limits ≈ 2×;
  record table in `docs/report/resources.md`.
- Demos for screenshots: rollout (new SHA), rollback (`kubectl rollout undo`), failing
  Actions run (deliberate red test PR), failing Jenkins run (broken smoke test commit on a
  throwaway change, then revert).
