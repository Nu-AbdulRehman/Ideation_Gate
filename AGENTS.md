# AGENTS.md — Idea Generator with Go / No-Go (CS4032 SCD Semester Project)

Operational reference for any coding agent working in this repo (Claude Code, Codex,
Cursor, etc.). For the non-negotiable rules, read `CLAUDE.md` first. This file assumes
you have, doesn't restate the "never" list, and tells you how to move.

`D§N` = `docs/planning/Project.pdf` (what to build). `G§N` = `docs/planning/Project_Guide.pdf`
(how to build it). Where this file and the PDFs disagree, the PDFs win.

## Project

Two-member build (D§1.2) of an interactive multi-agent system that helps a student choose
a project: **Discover** proposes ideas and niches that fit a profile, **Validate** returns
GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE with evidence, confidence, stability and "what
would make this GO" (D§1.1). Required technology (D§1.2): GitHub, GitHub Actions,
Jenkins, Docker, Kubernetes, RAG, fine-tuning, AgenticOps. The whole system runs on
Kubernetes, one container per module.

Stack named by the guide: Python 3.12 (`python:3.12-slim` multi-stage images), FastAPI
on uvicorn, Pydantic (or JSON Schema) for every contract, Postgres (app data), Redis
(cache only), a vector store (KB chunks), `ruff` + `mypy` + `pytest`, Trivy image scan,
LoRA/QLoRA on a 1B–3B open model with Hugging Face PEFT + TRL (team: plain fp16 LoRA on Member 2's ROCm GPU, Colab/Kaggle as fallback),
served by llama.cpp, Ollama or a small FastAPI app. **Team decision on models: the fine-tuned scorer
(M10) is always local, and the hosted model is the scorer's only fallback** (local → retry
once → hosted via M5 `/llm` → abstain). The hosted model is Gemini, with Groq as M5's backup
(decision 0015). Other LLM roles (agents, critic, intake, niche names): Ollama
Qwen2.5 14B on Member 2's PC (ROCm) in development and labelling; at the demo they may use
the hosted model as primary, with local Qwen2.5 3B on the RTX 3050 as their fallback. The
Gemini and Groq keys live only in a Secret on M5. Groq is also the "hosted" column of the fine-tuning comparison. **Demo machine:** Member 1's Windows
laptop (11 GB RAM, RTX 3050 6 GB), WSL2 capped at 7 GB, running the trimmed
`k8s/overlays/demo`. Details: `plan/01-SYSTEM-DESIGN.md` §2–3.
Metrics on `/metrics` (Prometheus + Grafana, or a page reading it). Local cluster: kind,
minikube or k3d with a NetworkPolicy-enforcing CNI (Calico or Cilium). Dev: docker-compose.
Choices the guide leaves open are listed under "Open items" below.

**Deadline:** Saturday 5 Dec 2026, **12:00 PM PKT** (submission on GCR). Day-by-day plan in `plan/03-SCHEDULE.md`.

**Status:** no repository yet. Create it on day 1 with `main` protected (G§4.2) and a
`dev` integration branch protected the same way.

**Order of work** (G§12): get a thin version of everything running end to end on
Kubernetes early, with stub agents and recorded model responses, then improve each part.
Never leave Docker, Jenkins and Kubernetes to the last days. A reasonable sequence:
1. Repo, branch protection, issue board, CI skeleton, the planned merge conflict (G§4.2).
2. Shared contracts (G§2), M11 Verdict Engine with its unit tests (pure code, no
   dependencies, and the core of the grade's logic).
3. Every module as a stub service with `/health` and `/ready`, docker-compose, then the
   same on Kubernetes with NetworkPolicy, probes and Jenkins delivering it.
4. M5 + M4 + M6i + M6: real data, ≥1,500 cards from ≥3 sources, retrieval gate.
5. M9 + M10 (hosted first, fine-tuned later), M3 workflows, M12, M8, M7.
6. M13 tracing, budgets, eval harness, drift, dashboard. Verdict tuning (G§10).
7. Report, screenshots, decision records, AI-usage log, contribution table (D§6).

## Modules → directories

| Module | Directory (G§4.1) | k8s kind (G§9) | Internal endpoint (G§3) |
|---|---|---|---|
| M1 Web UI and API Gateway | `services/ui`, `services/gateway` | Deployment (gateway autoscaled) | public API below |
| M2 Profile, Session and Cache | Postgres + Redis; migrations and the routes/services/repositories layering (see Open items) | StatefulSet / PVC | — |
| M3 Orchestrator | `services/orchestrator` | Deployment | — |
| M4 Scout agents | `services/scouts` | CronJobs + on demand | — |
| M5 Tool Layer | `services/tools` | Deployment (only internet egress) | `POST /fetch` |
| M6 Knowledge Base (RAG) | `services/kb` | Deployment + vector store StatefulSet | `POST /search` |
| M6i Ingestion jobs | `jobs/ingestion` | CronJob | — |
| M7 Niche and Trend Analyst | `services/analyst` | Deployment | — |
| M8 Idea Generator agents | `services/ideation` | Deployment | — |
| M9 Validation agents | `services/validators` | Deployment | — |
| M10 Scoring Model | `services/scorer` | Deployment | `POST /score` |
| M10t Fine-tuning pipeline | `jobs/finetune` | offline (Member 2's ROCm PC; Colab/Kaggle fallback) | — |
| M11 Verdict Engine | `services/verdict` | Deployment | `POST /verdict`, `/whatif` |
| M12 Critic and Guardrails | `services/critic` | Deployment | `POST /check` |
| M13 AgenticOps | `services/agentops`, `jobs/evaluation` | Deployment + eval Job | `POST /trace`, `GET /runs/{id}/trace` |
| M14 Platform | `k8s/`, `.github/workflows/`, `Jenkinsfile`, `docker-compose.yml` | — | — |

Services may be grouped differently, but each module stays its own deployable unit with
its own Dockerfile (G§4.1). At least 6 distinct images (G§4.4).

## Repo layout

```
README.md                  how to run everything, step by step (a new person, short command list)
docs/
  planning/                Project.pdf, Project_Guide.pdf (never edited)
  decisions/               ≥3 decision records, G§11.1 format, NNNN-<title>.md
  AI-USAGE.md              AI-usage log (G§11.2 table) + ## Task log
  CONTRIBUTION.md          contribution table, signed by both members (G§11.2)
  report/                  the ≤10-page report and screenshots/ (D§6)
  failure-log.md           breakages, appended as they happen
  handover/                HANDOVER-<branch>.md for unmerged branches
services/                  gateway, ui, orchestrator, scouts, tools, kb, analyst,
                           ideation, validators, scorer, verdict, critic, agentops
  <svc>/src/ · tests/ · Dockerfile · .dockerignore · requirements.txt
jobs/                      ingestion, finetune, evaluation
rubrics/                   one versioned file per dimension (G§10)
config/                    weights, thresholds, floors, budgets (source for ConfigMaps)
eval/                      retrieval queries (≥20), labelled verdict set, results/*.json, baselines
k8s/                       manifests (or Helm / Kustomize), namespace idea-validator
.github/workflows/         pull request checks
Jenkinsfile                delivery pipeline
docker-compose.yml         local development only
.env.example               names, no values
```

Large model weights never go in git: release asset or registry (G§6.2). A card-data
snapshot is kept so the system doesn't depend on a website being up (G§5). Where it is
stored is an open item.

## Contracts (G§2, G§3)

All modules exchange JSON validated against one schema per record. Minimum fields:

- **Idea card** (M6): `id, name, summary, problem, customer, niche_tags, stage,
  funding_usd, source, url, published_at, fetched_at, text`.
- **Student profile** (M2): `user_id, skills, hours_per_week, weeks_available,
  team_size, compute (laptop|free_gpu|paid), goal (startup|portfolio|course_project),
  interests`.
- **Evidence item** (M6): `evidence_id (card_id#chunk), card_id, quote, source, url,
  retrieved_at`.
- **Dimension score** (M9/M10): `dimension, score 0–5, confidence 0–1, evidence_ids,
  features, reason, rubric_version, model`. Dimensions: `demand_pain, competition,
  differentiation, feasibility, risk, learning`.
- **Verdict** (M11): `idea_id, version, run_id, verdict, stability, score, confidence,
  gates, weights, thresholds, scores, weakest_dimension, what_would_make_go,
  sensitivity, versions {engine, rubrics, profile_weights}`.
- **Trace record** (M13): `run_id, step_id, parent_step, agent, kind
  (tool_call|llm_call|decision), tool, input, output, tokens_in, tokens_out, cost_usd,
  latency_ms, retries, model, cache_hit, error, ts`.

Postgres tables (G§2 Figure 1): `users, profiles, ideas, idea_versions, verdicts,
dimension_scores, approvals, traces_index, conversations, cards, card_sources, niches,
niche_stats, ingestion_runs`. Redis holds only cache entries, with TTL.

Public API on M1 (G§3): `POST /auth/register`, `/auth/login`; `GET, PUT /profile`;
`POST /discover`, `/validate` (returns a run id); `GET /runs/{id}`, `/runs/{id}/events`
(SSE or WebSocket); `POST /runs/{id}/answer`, `/approve`; `POST /ideas/{id}/challenge`,
`/whatif`; `GET /ideas`, `/ideas/{id}/versions`, `/compare`; `GET /metrics`. Every
service also exposes `/health` and `/ready`. Renamed endpoints must be documented.

## Commands

Only commands the guide names, plus ones we add. Add new ones (Makefile targets,
scripts) here in the same PR that creates them.

```bash
docker compose up                         # local dev: Postgres, Redis, vector store, services (G§4.3)

ruff check . && mypy services             # lint + types (G§8.1)
pytest services/verdict -q                # Verdict Engine unit tests
pytest eval/retrieval -q                  # retrieval quality gate
docker build -t <svc>:$(git rev-parse --short HEAD) services/<svc>

kubectl get pods -n idea-validator
kubectl describe pod <name> -n idea-validator
kubectl logs deploy/<svc> -n idea-validator [--previous]
kubectl top pods -n idea-validator        # source of every request and limit
kubectl rollout status deploy/gateway -n idea-validator
kubectl rollout undo   deploy/gateway -n idea-validator
kubectl apply -f k8s/eval-job.yaml        # evaluation Job (also nightly from Jenkins)

./scripts/push_images.sh <TAG>            # to be written (G§8.2)
./scripts/smoke_test.sh                   # to be written
./scripts/check_eval.sh                   # to be written: compare eval with baseline
```

A replay command for stored runs (G§7) and the fine-tuning commands (M10t) are required
and get listed here when they exist.

When a cluster breaks: `kubectl get pods` → `kubectl describe pod` (Events) →
`kubectl logs [--previous]`. Usual causes: the CNI doesn't enforce NetworkPolicy (switch
to Calico or Cilium), DNS dead after default-deny (allow kube-dns 53 UDP+TCP), HPA
reading `<unknown>` (no `requests.cpu` or no metrics-server), OOMKilled model server
(raise memory from `kubectl top`), image pull failures with local images (load the
image into the cluster and use `IfNotPresent`).

## CI/CD shape (G§8)

- **GitHub Actions, every pull request** (`.github/workflows/`): lint and type checks,
  unit tests (including the Verdict Engine), UI component tests, the retrieval quality
  gate (fails below baseline), Docker build and image scan (Trivy), and Kubernetes
  manifest validation. It runs on PRs into `dev` and PRs from `dev` into `main`. All are
  **required checks on `main` and `dev`**. Nothing is pushed to a
  registry from a PR. Every workflow has a least-privilege `permissions:` block.
- **Jenkins, after merge to `main` and nightly** (`Jenkinsfile`): checkout → build and tag by
  commit SHA → push to registry → deploy to the test cluster → smoke test → (nightly)
  full evaluation compared with the stored baseline. A failure stops the pipeline and
  nothing is deployed. Rollback is `kubectl rollout undo`.
- Jenkins runs in a container with Docker access and the cluster kubeconfig as a Jenkins
  credential (never in the repo). A GitHub webhook can't reach Jenkins on a laptop: use
  SCM polling (for example every 2 minutes) or a tunnel such as ngrok.
- Waits poll readiness (`kubectl rollout status`, `kubectl wait`), never `sleep`.

## Kubernetes shape (G§9)

Namespace `idea-validator`. One Ingress as the single entry point; the UI reaches the API
only. Deployments + Services for M1, M3, M5, M6, M7, M8, M9, M10, M11, M12, M13.
StatefulSets or PVCs for Postgres, the vector store, and Redis if persistent. CronJobs for
scouts and ingestion (with a freshness check); a Job for evaluation runs. ConfigMaps for
weights, thresholds, floors, rubric versions, budgets; Secrets for API keys and the DB
password. Liveness + readiness on every service, requests and limits from `kubectl top`,
non-root pinned images. HPA on the gateway. RollingUpdate with `maxUnavailable: 0`, and a
rollout + `rollout undo` demonstrated. NetworkPolicy: default-deny egress, allow DNS and
service-to-service traffic, internet egress only for M5 pods by label, tested from a
non-M5 pod (fails) and from M5 (works).

## Environment

All settings are environment variables from ConfigMaps and Secrets on the cluster, and
from `.env` (not committed) in compose. One image runs everywhere. `.env.example` lists
every name with no value (G§4.3).

Values the PDFs fix as starting points, kept in `config/` → ConfigMap: goal weight
presets (D§5.3: startup 25/20/20/15/15/5, portfolio 15/15/15/25/10/20, course project
10/10/15/35/10/20, in the order demand, competition, differentiation, feasibility, risk,
learning), `T_go=70`, `T_no=50`, `floor=1.5`, confidence cut-off `0.5`, challenge penalty
`0.5` score (max `1.0`) and `0.1` confidence, sensitivity `±20 %` weights and `±1` on the
least confident score, debate rounds `3`. Tuned values replace these only with the G§10
before/after evidence.

Keys we add (budgets per run for tokens, pages, steps and cost; per-domain rate limits;
the domain allow-list; rubric and prompt versions; model names and the hosted fallback
endpoint; service addresses) go through each service's `config.py`, with a comment in
the ConfigMap saying where the value came from. Never require a secret on the default
dev path: tests run with recorded responses and no keys.

## Conventions

- **Git (G§4.2 + team rule):** feature branch → PR into `dev` → PR from `dev` into
  `main`. Feature branches are cut from `dev`. `main` only receives merges from `dev`
  (release PRs), and both branches are protected. One issue per task, linked to its PR.
  Small branches with one purpose, named `<type>/m<N>-<desc>` (e.g.
  `feat/m11-duplicate-gate`), type one of `feat|fix|docs|test|ci|refactor|chore`.
  Conventional Commits with the module as scope: `feat(verdict): add duplicate gate`,
  `fix(kb): dedupe by url`, `test(scouts): add source failure case`. One review from the
  other member on every PR. Create one merge conflict on purpose (two branches edit the
  same lines), resolve it in a PR, and keep the screenshot.
- **Identity:** commit and push only as the user's own configured account. Claude never
  appears as a contributor. Never change the author or committer, never push with a
  Claude, bot, or App identity, and never add `Co-Authored-By: Claude`,
  `Claude-Session:`, or "Generated with Claude Code" lines to commits, PRs, or comments.
  If the identity is missing or looks like a bot, stop and ask. AI use is disclosed only
  in `docs/AI-USAGE.md`. Full rule: `CLAUDE.md` §1.22.
- **Accounts and ownership:** Member 1 (M. Abdul Rehman, 24I-3001, GitHub `Nu-AbdulRehman`) owns Data and Platform: M1 API gateway (plus the UI shell pages), M2, M4, M5, M6, M6i, M7, M13, and M14's GitHub repo, Actions workflows and Kubernetes manifests. Member 2 (M. Tahir Habib, 24I-3087, GitHub `MTH99910`) owns Agents and Decision: M1 UI (run, verdict, challenge and what-if screens), M3, M8, M9, M10, M10t, M11, M12, and M14's Jenkins pipeline. Member 2 has the GPU and more RAM, so they also host the Ollama server, run the labelling and fine-tuning, and host the shared test cluster that Jenkins deploys to.
  Both members commit code, review each other's PRs, and must be able to explain the
  whole system (D§1.3). The contribution table must match the git history. If the
  configured account doesn't match the owner of the work, stop and ask.
- **Handover:** a session that ends with an unmerged branch leaves
  `docs/handover/HANDOVER-<branch>.md`: position, what's green, what's half-done, the
  literal next command, and what will bite. Write it at close, read it at open, delete it
  in the merge commit.
- **Decisions:** a decision the PDFs don't dictate becomes a record in `docs/decisions/`
  (G§11.1 format). Never re-decide a resolved record.
- **Logs and traces:** structured JSON to stdout (G§9 Figure 3), plus the trace volume
  (`traces/*.jsonl`). Every agent step, tool call and model call writes a trace record
  under one `run_id`. Every line carries the `run_id`.
- **Metrics / dashboard (G§7):** cost per verdict, latency per agent, cache hit rate,
  fallbacks, approvals, blocked injections. Labels are bounded.
- **Data (G§5):** official APIs first, `robots.txt`, per-domain limits, clear
  User-Agent, caching, back-off, no logins or private data, source and URL on every
  card, a snapshot of card data.
- **Failures:** append to `docs/failure-log.md` when something breaks, not afterwards.

## Skill cadence

Two Claude Code skills are mandatory at fixed points in every session, and one is
recommended:
- `caveman` (**mandatory**): at phase start, produces a stripped task list tagged with
  modules and sections (`M#`, `D§`/`G§`).
- `ponytail` (**mandatory**): at every design fork, produces a decision stub (G§11.1
  format) with its rejected alternatives.
- `grilling` (**recommended**): whenever you need requirements or details from the user
  that the PDFs and `docs/decisions/` don't already answer. Ask instead of guessing, and
  record the answers in `docs/decisions/`.

Separately, a **pre-PR hardening review** is mandatory before every PR (no skill): at
least 3 findings with `file:line` on the diff against the target branch (`dev`, or
`main` for a release PR), each fixed or marked
`WONTFIX`.

Full trigger conditions and acceptance tests are in `CLAUDE.md` §6. That is the
authority. Log every skill invocation in `docs/AI-USAGE.md` when it happens, in the
G§11.2 table (Date, Tool, What you asked for, What you changed, Why).

## Task log

After you complete any task, append a 1–2 line entry to the `## Task log` section of
`docs/AI-USAGE.md` before reporting completion:
`- <date> · <branch> · <what was done>`. This is separate from the skill rows above.
Full rule: `CLAUDE.md` §8.

## Definition of done for a phase

"The code runs" is not enough. A phase is done when:
1. Every item on the phase's `caveman` task list is demonstrably true, and the module's
   "Must have" column in D§4 is met for what the phase touched.
2. Lint, types, unit tests, UI component tests, the retrieval gate, image scan and
   manifest validation are green on the PR, and Jenkins delivered it to the test cluster
   with a passing smoke test.
3. The user stories the phase delivers (U1–U10, D§2) meet their "Done when" column.
4. Module minimums hold where touched: ≥1,500 cards from ≥3 sources, ingestion
   repeatable without duplicates (M6i); ≥20 hand-written retrieval queries (M6);
   ≥300 fine-tuning examples with ≥60 hand-checked and the base / fine-tuned / hosted
   comparison (M10); unit tests for every gate, threshold edge, sensitivity check and
   what-if (M11); the four behaviour tests (G§7).
5. Any tuned number has its measurement: requests and limits from `kubectl top`,
   thresholds and weights with before/after confusion matrices (G§10), retrieval
   results, model comparison table.
6. The phase's screenshots are captured into `docs/report/screenshots/` with one-line
   captions (D§6 item 3): protected `main` and a PR with required checks; the
   merge-conflict PR; a green and a failing GitHub Actions run; a green and a failing
   Jenkins run; all pods running; a rollout and a rollback; the NetworkPolicy test; the
   UI (profile, Discover results, verdict card, challenge, what-if version 2,
   INSUFFICIENT EVIDENCE); a trace, the dashboard and a drift report; the retrieval
   result and the fine-tuning comparison.
7. The README still starts the system from a clean clone with a short list of commands.
8. A handover file exists if the branch isn't merging immediately.
9. `caveman` and `ponytail` (if a fork occurred) fired at their required points, the
   pre-PR hardening review ran, `grilling` was used wherever user input was needed, and
   all of it plus the task entry is logged in `docs/AI-USAGE.md`.

## Submission (D§6)

Through GCR: (1) the GitHub repo link, openable by the markers, with code, Dockerfiles,
workflows, Jenkinsfile, `k8s/`, fine-tuning data and scripts, rubrics, evaluation sets
and README; (2) the report PDF, ≤10 pages excluding screenshots, with the sections
listed in D§6; (3) the screenshots above; (4) the AI-usage log and ≥3 decision records;
(5) the contribution table signed by both members, matching the git history.

## Open items only the team can settle

Record each answer in `docs/decisions/` (or fill the `<TBD>`s above) before code depends
on it.

- ~~Member names, roll numbers, GitHub logins, and the module split~~ settled 2026-12-01 (see Conventions).
- ~~The project deadline~~ settled: Sat 5 Dec 2026, 12:00 PM PKT. Any marking rubric is still unknown.
- Which ≥3 sources (YC directory, Hacker News, GitHub, Product Hunt, Reddit), and who
  holds the API keys.
- Vector store, hybrid search and reranker; local cluster (kind, minikube or k3d) and
  CNI; container registry; UI framework; SSE vs WebSocket; base model for M10 and its
  serving runtime (proposed defaults in `plan/01-SYSTEM-DESIGN.md`); LLM provider settled:
  scorer always local with the hosted model as its only fallback; agents on Ollama 14B in
  dev and the hosted model at the demo (local 3B fallback). Hosted = Gemini, Groq as backup
  (decision 0015).
- Where M2's data-access layer lives (inside the gateway, or its own service), and where
  the shared schema package and the card-data snapshot live.
- Whether to keep the D§5.3 weight presets and starting thresholds, or change them with
  a justification.

## Where to look when stuck

| Question | File |
|---|---|
| What must the system do? | D§2 user stories, D§4 module "Must have" column |
| What must never break? | `CLAUDE.md` §1–§2, G§12 |
| How is the verdict computed? | D§5, `CLAUDE.md` §3, `services/verdict` tests |
| What does a record or endpoint look like? | G§2, G§3, the shared schemas |
| Was this already decided? | `docs/decisions/` |
| Which env var, threshold or budget? | `config/`, the ConfigMaps in `k8s/` |
| Why is my pod not ready / crashing? | the order in "Commands", `docs/failure-log.md` |
| How are rubrics written? | G§10, `rubrics/` |
| How is fine-tuning done and evaluated? | G§6 |
| How is the CI/CD meant to look? | G§8 |
| Is this a trap someone already hit? | `docs/failure-log.md`, any `docs/handover/*` |
