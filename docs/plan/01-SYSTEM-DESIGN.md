# System design: Idea Generator with Go / No-Go

Status: DRAFT v2 (2026-12-01). Team: Member 1 M. Abdul Rehman (24I-3001, `Nu-AbdulRehman`),
Member 2 M. Tahir Habib (24I-3087, `MTH99910`). Due Sat 5 Dec 2026, 12:00 PM PKT. Decisions marked **ASSUMED** are the plan's defaults until
the team confirms or changes them; each one becomes a record in `docs/decisions/`.
Sources: `Project.pdf` (D§), `Project_Guide.pdf` (G§), `CLAUDE.md`, `AGENTS.md`.

Companion files: `02-MODULE-PLANS.md` (per module), `03-SCHEDULE.md` (4-day plan).

---

## 1. Design principles for a 4-day build

1. **Thin everything, then deepen.** Every module exists as a deployed stub on Kubernetes
   by the end of Day 1 (G§12). Depth is added in priority order, never breadth last.
2. **One shared library, many thin services.** All Python services import
   `libs/contracts` (the G§2 schemas, defined once) and `libs/common` (config, health and
   ready, trace client, LLM client, HTTP client with timeout and retry, metrics). A new
   service is a copy of the template plus its own `services/` logic. That is what makes
   13 containers affordable for 2 people.
3. **Record and replay from the first LLM call.** The LLM client has three modes:
   `live`, `record` (live + write the response to a cassette) and `replay` (read the
   cassette, no network). Tests, CI and the demo fallback all run on `replay`. This
   delivers the G§7 behaviour tests and the M13 replay command almost for free.
4. **Code decides, models score.** M11 is a pure function with no I/O except its
   ConfigMap. Every number a gate needs is computed in code (features), not asked of a
   model.
5. **Fewest moving parts on the laptop.** One Postgres (with pgvector) serves both app data
   and the knowledge base as two databases; one Redis; a small CPU model server.

## 2. Technology choices

| Concern | Choice | Status | Why (one line) |
|---|---|---|---|
| Backend language | Python 3.12, FastAPI, Pydantic v2, httpx, uvicorn | fixed by guide | G§4.4 pattern |
| UI | React + Vite + TypeScript, served by nginx; API address injected at container start via `/config.js` | ASSUMED | Component tests with Vitest + Testing Library; runtime API address (D§4 M1) |
| Live progress | Server-Sent Events from gateway, fed by a Redis Stream per run | ASSUMED | One-way stream is all U3 needs; simpler than WebSocket |
| App DB (M2) | Postgres 16 + Alembic migrations | fixed | D§4 M2 |
| Vector store (M6) | **pgvector** in the same Postgres StatefulSet, separate database `kb` | ASSUMED | Hybrid search in one SQL query (vector + full-text); one fewer stateful pod |
| Embeddings / reranker | `fastembed` (ONNX, no torch): `BAAI/bge-small-en-v1.5` (384-d) + `Xenova/ms-marco-MiniLM-L-6-v2` cross-encoder | ASSUMED | Small CPU images, no GPU |
| Cache | Redis 7 (cache + run event streams + rate-limit buckets) | fixed | D§4 M2 |
| General LLM (agents: M8, M12 claim checks, intake/clarify, M7 niche names, M6i extraction) | **Development and labelling:** `qwen2.5:14b-instruct-q4_K_M` on Ollama on **Member 2's PC** (ROCm). **Demo:** Groq is allowed as the primary for these roles (`openai/gpt-oss-120b` since decision 0009, exact ids in `config/models.yaml`), through M5 `/llm` with the key only in the `llm-keys` Secret. Local `qwen2.5:3b-instruct-q4_K_M` on the demo laptop's RTX 3050 is their fallback if Groq is down or rate-limited | DECIDED 2026-12-01 | Strong 70B agents at the demo without a big GPU; the local 3B keeps the demo alive offline |
| Scoring model (M10) | The fine-tuned 1.5B GGUF (Q8_0) on the **demo laptop's RTX 3050** through Ollama-CUDA in Docker (`docker run --gpus all ollama/ollama`, imported with a Modelfile). The `scorer` pod keeps `/score`, schema validation, retry once and the fallback, and calls that Ollama via a selector-less Service (`host.k3d.internal:11434`). `SCORER_BACKEND=ollama|llamacpp` keeps an in-pod CPU mode (Q4_K_M). **The scorer is always local. Groq is a fallback for the scorer only**: retry once locally → Groq (hosted, as G§6.2 requires) → abstain | DECIDED | Model lives in 6 GB VRAM, not the 11 GB RAM; well under 1 s per score |
| M10 base model | `Qwen2.5-1.5B-Instruct` (Llama-3.2-1B as backup) | ASSUMED | Good JSON following at 1.5B, trains in minutes on a T4 |
| Fine-tuning | **Primary: Member 2's PC** (ROCm already working): plain LoRA in fp16 with PyTorch-ROCm + PEFT + TRL `SFTTrainer` on Qwen2.5-1.5B-Instruct, no bitsandbytes, no 4-bit. Merge, convert with llama.cpp to GGUF Q4_K_M. **Fallback:** Kaggle or Colab T4 with the same script | DECIDED | A 1.5B model in fp16 (≈ 3 GB) plus LoRA and activations fits in 12 GB without quantisation; no GPU quota or queue; same script runs on CUDA |
| Model serving | FastAPI + `llama-cpp-python` with JSON-schema constrained output, CPU | ASSUMED | Valid JSON by construction; one container |
| Weights storage | GitHub Release asset, pulled by an initContainer into an `emptyDir` | ASSUMED | G§6.2 forbids weights in git |
| Local cluster | **k3d** (k3s), built-in NetworkPolicy controller, metrics-server, Traefik ingress. **Dev/test cluster + Jenkins on Member 2's PC** (31 GB RAM) until Friday. **Demo cluster on the demo laptop** (Member 1's, to be confirmed), brought up from the README with images pulled from GHCR | ASSUMED | Member 2's PC is not available at the demo; the README bring-up doubles as the "new person can start it" check (D§6). Verify netpol on Day 1; fallback minikube `--cni=calico` |
| Registry | **GHCR** (`ghcr.io/<owner>/<service>:<sha>`), pushed by Jenkins with a PAT stored as a Jenkins credential; images public or pulled with an `imagePullSecret` created from the command line | ASSUMED | A local k3d registry would live on Member 2's PC and vanish at the demo; GHCR lets any laptop pull the same SHA |
| Manifests | Kustomize (`k8s/base` + `k8s/overlays/local`) | ASSUMED | Native to kubectl, easy kubeconform validation |
| CI | GitHub Actions: ruff, mypy, pytest, vitest, retrieval gate, docker build matrix, Trivy, kubeconform | fixed | G§8.1 |
| CD | Jenkins LTS in Docker with docker CLI + kubectl, SCM polling every 2 min | fixed | G§8.2 |
| Dashboard | M13 serves `/metrics` (Prometheus format) and a small HTML dashboard page reading its own summary API | ASSUMED | Grafana is optional per G§7; saves a day of setup |
| Sources (≥3) | Hacker News (Algolia + Firebase API), GitHub REST (repos + issues), Product Hunt API v2; Reddit as fallback | ASSUMED | All official APIs; Product Hunt needs a developer token today |

### 2.1 Member 2's PC (development workhorse, not at the demo)

CachyOS (Arch-based), AMD Ryzen 5 8400F (6 cores), 31 GB RAM, AMD Radeon RX 6700 XT 12 GB
(gfx1031, RDNA2).

**Ollama on this GPU.** Install the ROCm build (`pacman -S ollama-rocm`, or the official
installer). The 6700 XT (gfx1031) isn't on ROCm's official list, so set
`HSA_OVERRIDE_GFX_VERSION=10.3.0` in the Ollama service environment (it then uses the
gfx1030 kernels, the usual working setup for this card). Check with `ollama ps` that the
model shows `100% GPU`. If ROCm misbehaves, Ollama's Vulkan backend
(`OLLAMA_VULKAN=1` on recent versions) is the fallback. Set `OLLAMA_HOST=0.0.0.0:11434` so
the k3d cluster and Member 1 (over the LAN) can reach it.

**Model: `qwen2.5:14b-instruct-q4_K_M`** (≈ 9.0 GB weights).
- KV cache at 8K context ≈ 1.6 GB (48 layers × 8 KV heads × 128 dims × 2 × fp16), so ≈ 10.6 GB
  of 12 GB with `OLLAMA_NUM_PARALLEL=1`, `num_ctx 8192`. That fits fully on the GPU with
  some headroom. That is the "comfortable" limit: a 32B model (≈ 19 GB) would spill to CPU
  and drop to a few tokens/s.
- Why Qwen2.5 14B: the strongest model that fits fully in 12 GB with good JSON/structured
  output, and the same family as the 1.5B scoring model, so labels and student model share
  a tokenizer and style. Prompts are 2–4K tokens (rubric + evidence), so 8K context is enough.
- Alternative of the same size: `qwen3:14b` (reasoning model; needs `/no_think` for JSON
  tasks). Keep Qwen2.5 as the default unless a 20-example spot check on Day 1 favours Qwen3.
- Fallback if VRAM is tight (e.g. a desktop session using > 1.5 GB):
  `qwen2.5:7b-instruct` (≈ 4.7 GB) with 16K context.
- Expected speed on this card: roughly 20–30 tokens/s generation, so one label (≈ 3K prompt,
  150 output tokens) takes ~6–10 s, and 360 labels take about 1 hour. Measure on Day 0 and
  record it.

**Fine-tuning on this GPU: the primary path.** ROCm is already set up on this PC, so the
plan trains here with **plain LoRA, no quantisation**. At 1.5B parameters 4-bit QLoRA isn't
needed, which removes bitsandbytes and Unsloth (the parts that are fragile on ROCm).
- Stack: PyTorch ROCm wheel (`pip install torch --index-url https://download.pytorch.org/whl/rocm6.x`,
  matching the installed ROCm), `transformers`, `peft`, `trl`, `accelerate`, all pinned in
  `jobs/finetune/requirements-rocm.txt`. `HSA_OVERRIDE_GFX_VERSION=10.3.0` in the shell.
- Precision: **fp16** mixed precision (base weights fp16, LoRA weights fp32, `fp16=True`).
  RDNA2 has no fast bf16 path, so bf16 is avoided. If fp16 shows NaN loss, fall back to
  fp32 base weights (≈ 6 GB, still fits).
- Settings: LoRA r=16, α=32, dropout 0.05 on all attention + MLP projections; lr 2e-4;
  3 epochs; per-device batch 4 × grad-accum 2; max length 2048; gradient checkpointing on;
  loss only on the assistant turn. Expected peak VRAM ≈ 7–9 GB and ≈ 15–30 min for ~300
  training rows. Measure both and record them.
- **Stop Ollama while training** (`systemctl stop ollama`). The 14B model holds ≈ 10.6 GB of
  the same VRAM.
- After training: `peft` merge → `convert_hf_to_gguf.py` → `llama-quantize Q4_K_M` (CPU) →
  GitHub Release asset. Keep the fp16 merged model too, for evaluation.
- **Smoke train tonight**: 20 examples, 20 steps, confirm `torch.cuda.is_available()`
  (true on ROCm), loss goes down, the adapter merges and the GGUF loads in llama-cpp-python.
- **Fallback**: the same `train.py` on Kaggle or Colab T4 (CUDA), switched by a flag. No
  code change.

**Cluster and Jenkins.** With 31 GB RAM this PC comfortably runs the full dev/test cluster
(≈ 15 pods), Jenkins and Ollama (Ollama lives in VRAM) at the same time. It is the
Jenkins deploy target from Wednesday to Friday afternoon. Every screenshot that needs Jenkins
(green and failing runs, rollout/rollback) is taken here before Friday 20:00.

**Demo day without this PC.** See §2.2.

### 2.2 Demo machine: Member 1's laptop (Windows)

Windows, 11 GB DDR5 RAM, NVIDIA RTX 3050 with 6 GB VRAM. Recorded as the demo machine on
2026-12-01.

**Two local models on the 6 GB GPU (demo).** Ollama keeps both loaded
(`OLLAMA_MAX_LOADED_MODELS=2`, `OLLAMA_KEEP_ALIVE=-1`):

| Model | Role | Weights | KV cache | Total VRAM |
|---|---|---|---|---|
| fine-tuned Qwen2.5-1.5B, Q8_0 | M10 scorer | ≈ 1.65 GB | 4K ctx × 4 parallel ≈ 0.45 GB | ≈ 2.1 GB |
| `qwen2.5:3b-instruct-q4_K_M` | agents' local fallback when Groq fails | ≈ 1.9 GB | 8K ctx × 1 ≈ 0.3 GB | ≈ 2.2 GB |
| CUDA context + Windows display | | | | ≈ 0.5–0.8 GB |
| **Sum** | | | | **≈ 4.8–5.1 GB of 6 GB** |

KV sizes: 1.5B has 28 layers × 2 KV heads × 128 dims; 3B has 36 layers × 2 KV heads × 128
dims, both fp16. The 3B is only the agents' fallback at the demo (Groq is their primary),
so it can stay loaded without competing with the scorer.

**Prompt portability.** The agents' prompts are tuned against Qwen2.5 14B on Member 2's PC
but the demo runs them on Groq's Llama 3.3 70B (a stronger model), with the 3B as fallback.
Mitigations: short, strict JSON prompts; every output validated with one retry; and a
**demo smoke run** (Friday 18–19) running Validate, Discover, challenge and what-if on Groq,
then once more with Groq blocked to exercise the 3B fallback. Fix prompts where either
falters.

**What the fine-tuned model needs (for reference).** Q4_K_M ≈ 1.0 GB, Q8_0 ≈ 1.65 GB on disk.
On the CPU it needs ≈ 1.2–2 GB RAM and takes ≈ 2–6 s per score. On the RTX 3050 it takes
well under 1 s.

**Windows setup (Day 0, Member 1).**
1. Latest NVIDIA Game Ready / Studio driver for Windows (this provides CUDA inside WSL2; do
   **not** install a Linux NVIDIA driver inside WSL).
2. `wsl --install` (Ubuntu), then `wsl --update`.
3. Docker Desktop with the WSL2 backend; enable integration for the Ubuntu distro. GPU
   support in Docker Desktop on WSL2 works out of the box with a recent driver. Check with
   `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi`.
4. Ollama with GPU: `docker run -d --gpus all -p 11434:11434 -v ollama:/root/.ollama
   -e OLLAMA_MAX_LOADED_MODELS=2 -e OLLAMA_KEEP_ALIVE=-1 --name ollama ollama/ollama`; check
   with `docker exec ollama ollama ps` that the models show `100% GPU`. (Native Ollama for
   Windows on port 11434 is the fallback if the container can't see the GPU.)
5. Memory cap: `%UserProfile%\.wslconfig` with
   ```
   [wsl2]
   memory=7GB
   swap=4GB
   processors=6
   ```
   then `wsl --shutdown`. This leaves ≈ 4 GB for Windows and the browser.
6. k3d and kubectl inside WSL (or Windows binaries talking to Docker Desktop); `k3d cluster
   create` from the README with the demo overlay.

**Fitting in 11 GB RAM: the demo overlay (`k8s/overlays/demo`).**
- 1 replica of everything (verdict 1, not 2). HPA kept with `minReplicas: 1, maxReplicas: 2`
  so it can still be shown.
- No Jenkins, no 14B model, scouts and ingestion CronJobs suspended (`spec.suspend: true`).
  The `seed` Job loads the snapshot once and finishes. The eval Job is not run live (its
  results come from the dev cluster).
- Tight limits from `kubectl top` on the dev cluster under the demo script. Starting guesses:
  Python services 64–128 Mi request / 256 Mi limit; `kb` (fastembed models) 512 Mi limit;
  Postgres 512 Mi; Redis 64 Mi; UI 32 Mi.
- Budget inside the 7 GB WSL2 cap: k3s ≈ 0.6 GB, Postgres ≈ 0.4 GB, `kb` ≈ 0.4 GB,
  ~11 small services ≈ 1.2 GB, Redis + UI + Traefik ≈ 0.2 GB, Ollama container ≈ 0.8 GB
  host RAM (the models sit in VRAM), Docker ≈ 0.5 GB, so ≈ 4–4.5 GB. The browser runs on the
  Windows side.
- Close other apps during the demo.
- The Friday 20:00 rehearsal brings it up from the README on that laptop and records
  `kubectl top`, `nvidia-smi` and `ollama ps` as the demo numbers for the report.

## 3. Architecture

```
                         Browser (React UI)            only talks to the gateway
                                │  HTTPS via Ingress
                    ┌───────────▼────────────┐
                    │ M1 gateway (HPA)       │  auth, rate limit, validation, SSE
                    │  + M2 layered data API │──── Postgres (app db) ── Redis
                    └───────────┬────────────┘
                                │ start run / answer / approve / challenge / whatif
                    ┌───────────▼────────────┐
                    │ M3 orchestrator        │  state machines, budgets, approvals,
                    │                        │  run events → Redis Stream
                    └──┬────┬────┬────┬────┬─┘
        ┌──────────────┘    │    │    │    └─────────────────┐
   M8 ideation        M9 validators  M11 verdict        M12 critic
   (ideator, gap,     (4 scorers,    (pure code,        (claim check,
    skeptic)           features)      ConfigMap)         input rail, budget gate)
        │                  │
        │            M10 scorer ──► Ollama, always local (fine-tuned 1.5B) ──fallback only──► Groq via M5
        │            agents ──────► dev: Ollama 14B (Member 2's PC) │ demo: Groq via M5 ──fallback──► local 3B
        │                  │
   M7 analyst ◄──── M6 kb (/search, pgvector + FTS + rerank) ◄── M6i ingestion (CronJob)
                                                                     ▲
                                              M4 scouts (CronJob + /scout) ──► M5 tools /fetch ──► Internet
   M13 agentops: every service → POST /trace; /metrics; dashboard; eval Job; drift report
```

Internet egress: **only M5** (NetworkPolicy by label `egress: internet`). Ollama always
runs on a host (Member 2's PC in dev, the demo laptop in the demo), so the model clients
(label `llm-client: "true"`) get one extra egress rule: an `ipBlock` for that host on port
11434 only. That is not the internet. Every Groq call goes through M5 `POST /llm`, a
passthrough that adds the API key from the Secret, enforces the run budget and Groq's rate
limits, counts cost and writes a trace. No other pod holds the key or reaches the internet.

**Provider policy, stated once** (team decision 2026-12-01; hosted provider changed by
decision 0015: "hosted" below means Gemini `gemini-3.5-flash-lite` through M5, with Groq as
M5's automatic backup):

| Role | Primary | Fallback |
|---|---|---|
| **M10 scorer** (fine-tuned) | **Always local**: Ollama (demo laptop RTX 3050; Member 2's PC in dev) | retry once locally → **hosted (scorer's only fallback)** → abstain |
| Agents (M8, M12, intake, M7, M6i extraction), dev | Ollama 14B on Member 2's PC | hosted |
| Agents, demo | **Hosted** (Gemini, Groq backup) via M5 | local Qwen2.5 3B on the RTX 3050 → fail the step cleanly |
| Labelling M10t data | Ollama 14B on Member 2's PC | Groq only if ROCm fails (labels marked with source) |
| Fine-tuning comparison (G§6.3) | Groq is the "hosted" column | – |

`LLMClient` reads per-role `primary` and `fallback` providers and model names from
`config/models.yaml` (overlay-specific: `dev` and `demo`). Every output is validated, with
one retry before the fallback. `replay` mode replaces all providers in tests. Cache keys
and trace records include provider and model. The dashboard shows the scorer's fallback
rate separately, since a scorer fallback means the fine-tuned model failed.

### 3.1 Service inventory (one image each)

| # | Image | Module | Kind | Port |
|---|---|---|---|---|
| 1 | `ui` | M1 UI | Deployment | 8080 |
| 2 | `gateway` | M1 API + M2 data layer | Deployment + HPA | 8000 |
| 3 | `orchestrator` | M3 | Deployment | 8000 |
| 4 | `scouts` | M4 | CronJob ×3 + Deployment (`/scout` on demand) | 8000 |
| 5 | `tools` | M5 | Deployment (only internet egress) | 8000 |
| 6 | `kb` | M6 | Deployment | 8000 |
| 7 | `ingestion` | M6i | CronJob + seed Job | – |
| 8 | `analyst` | M7 | Deployment + CronJob (recompute niches) | 8000 |
| 9 | `ideation` | M8 | Deployment | 8000 |
| 10 | `validators` | M9 | Deployment | 8000 |
| 11 | `scorer` | M10 | Deployment (initContainer pulls GGUF) | 8000 |
| 12 | `verdict` | M11 | Deployment ×2 | 8000 |
| 13 | `critic` | M12 | Deployment | 8000 |
| 14 | `agentops` | M13 | Deployment + eval Job | 8000 |
| – | `postgres` (pgvector/pgvector:pg16), `redis:7` | M2/M6 storage | StatefulSet + PVC | – |

M2 decision (**ASSUMED**): the M2 routes → services → repositories layering lives inside
the gateway image (it is the only writer of app data); Postgres and Redis are M2's own
pods. The other options (a separate `profile` service) cost one more hop and image for no
marks.

## 4. Data model

App database (`app`), from G§2 Figure 1, Alembic-managed:
`users, profiles (+ version), ideas, idea_versions, runs (state, budget, spent),
run_steps, verdicts, dimension_scores, approvals, conversations, traces_index`.

Knowledge database (`kb`):
`cards, card_sources, chunks (chunk_id, card_id, text, embedding vector(384),
tsv tsvector, published_at, source, niche_id), niches, niche_stats (niche_id, month,
launches, mentions), gaps, ingestion_runs, raw_items`.

Redis keys (all with TTL):
- `verdict:{idea_version_id}:{profile_ver}:{rubric_set_ver}:{weights_ver}:{engine_ver}`
- `score:{dimension}:{hash(idea_text, evidence_ids)}:{rubric_ver}:{model}` (lets what-if re-run only changed scorers)
- `search:{hash(query, filters)}:{index_ver}`
- `fetch:{sha(url)}` (M5 cache), `rl:{domain}` (token bucket), `run:{id}:events` (Stream)

Files: `rubrics/<dimension>@vN.yaml`, `prompts/<agent>@vN.txt`, `config/*.yaml`
(→ ConfigMaps), `traces/*.jsonl` (M13 volume), `eval/` (queries, labelled set, results,
baselines), `data/snapshot/cards.jsonl.gz` (card snapshot, G§5).

## 5. The two workflows as state machines (M3)

States are an `Enum`, transitions a table, each transition writes a `decision` trace and
persists `runs.state` so a paused run can resume after `/answer` or `/approve`.

**Validate** (D§3.2):
`INTAKE → (CLARIFY ⇄ WAIT_ANSWER) → EVIDENCE → (WAIT_APPROVAL if deep search over budget)
→ SCORING (4 in parallel) → FEATURES → VERDICT → CHALLENGE → STABILITY → CARD → DONE`
plus `FAILED`, `STOPPED_BUDGET`.

- INTAKE: an LLM call extracts structured fields (problem, customer, components with
  sizes). CLARIFY asks a question only if the missing field is an input to a gate or a
  feature (deterministic rule, U5).
- EVIDENCE: M6 `/search` with filters; if fewer than 3 sources / 2 platforms, offer an
  on-demand scout (`/scout`) after estimating its cost; above the per-run budget the run
  pauses in WAIT_APPROVAL (U4).
- SCORING: `asyncio.gather` over the four M9 scorers, each with timeout and one retry.
- VERDICT: M11 `/verdict`. CHALLENGE: M8 skeptic objects, M12 checks, accepted objections
  are applied by M11 (code, D§5.3). STABILITY: M11 sensitivity + what-would-make-GO.

**Discover** (D§3.1):
`REQUEST → NICHES (M7 + M6) → loop[round ≤ 3]: IDEATE → GAP_ANALYSE → SKEPTIC → CRITIC
→ prune ideas defeated with evidence → VALIDATE each survivor (sub-run of Validate,
bounded to top N) → RANK → DONE`.

**Budgets** per run (ConfigMap): max steps, tokens, fetched pages, cost USD. Checked
before every LLM call and fetch in M3, and pages again in M5. Breach → `STOPPED_BUDGET`
or `WAIT_APPROVAL` with the estimate.

**Re-run only what changed**: what-if creates `idea_version n+1`; scorer results are
cached by `score:` key, so only dimensions whose inputs changed are recomputed.

## 6. Verdict engine contract (M11)

Input: six dimension scores, profile, feature bundle (n_sources, n_platforms,
effort_hours, available_hours, risk_flags, duplicate_candidate), config.
Order fixed by D§5.2 Figure 4 (see `CLAUDE.md` §3). Gate inputs are all code-computed:

| Gate | Computed from |
|---|---|
| Evidence | distinct `card_id` and distinct `source` across all cited evidence ids |
| Feasibility | `effort_hours` = Σ component size hours (S/M/L/XL table in ConfigMap) × team overhead; `available_hours` = hours_per_week × weeks_available × team_size |
| Risk | Risk scorer returns flags from a fixed taxonomy (legal, privacy, safety, platform-ToS, regulated domain), each with evidence; flags in `blocker_flags` config fail the gate |
| Duplicate | M6 nearest launched-product card with cosine ≥ `dup_similarity` (config, ~0.88) **and** same customer tag; fails unless Differentiation ≥ 3; product named |

Four scorers, six dimensions (**ASSUMED**, needs a decision record):
Demand & Pain → `demand_pain`; Competition & Differentiation → `competition`,
`differentiation`; Feasibility for this student → `feasibility`, `learning`;
Risk → `risk` (+ risk flags).

## 7. Cross-cutting

- **Security / guardrails**: JWT (httpOnly cookie) + argon2 hashes; rate limits per user
  and IP in Redis; input rail in M12 (length, PII patterns, injection heuristics + LLM
  classifier); M5 sanitiser strips model-directed instructions before storage; prompts put
  evidence in `<evidence id="...">` blocks after instructions; invented ids are dropped by
  code.
- **Observability**: JSON logs with `run_id`; trace record per step to M13; Prometheus
  metrics `cost_per_verdict`, `agent_latency_seconds{agent}`, `cache_hits_total{cache}`,
  `fallbacks_total`, `approvals_total{decision}`, `injections_blocked_total`.
- **Config**: `config/verdict.yaml` (weights presets, thresholds, floor, confidence
  cut-off, challenge penalties, sensitivity), `config/budgets.yaml`,
  `config/sources.yaml` (allow-list, rate limits), `config/models.yaml`. Each becomes a
  ConfigMap via Kustomize `configMapGenerator`.

## 8. Decision records to write (≥3 required, D§6)

1. Git flow feature → dev → main (already decided).
2. pgvector + Postgres FTS hybrid with cross-encoder rerank (with recall@5 numbers).
3. Four scorers mapped to six dimensions; effort-hours model for the feasibility gate.
4. Base model and serving runtime for M10 (with the comparison table).
5. k3d as local cluster (netpol enforced by k3s controller; test result), dev cluster on
   Member 2's PC vs demo cluster on the demo laptop, and GHCR as registry.
6. LLM providers: the fine-tuned scorer is always local, with Groq as its only fallback;
   agents use Ollama 14B in dev and Groq at the demo with a local 3B fallback; Groq is the
   "hosted" column of the fine-tuning comparison; all Groq traffic goes through M5.
7. Any change to weight presets or thresholds after tuning (G§10).

## 9. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Product Hunt token or Reddit approval slow | < 3 sources | Request tokens tonight; GitHub issues + HN cover 2 platforms; Reddit as third fallback |
| Local ROCm training fails (NaN, OOM, driver crash) | No fine-tuned model | Smoke train tonight; fp32 base weights if fp16 NaNs; batch 2 if OOM; Kaggle/Colab with the same script as fallback; dataset ready by Thursday noon |
| ROCm doesn't pick up the 6700 XT | Ollama on CPU, labelling ~10× slower | `HSA_OVERRIDE_GFX_VERSION=10.3.0`; Vulkan backend; else label with Groq's free tier and record the source of labels |
| Demo laptop can't start the system | No live demo | Friday rehearsal on that laptop from the README; images on GHCR; snapshot from the Release |
| RAM on the cluster host (≈ 15 pods + CPU scorer model + Jenkins) | Pods OOM / evicted | Cluster lives on Member 2's larger machine; requests sized from `kubectl top`; scale verdict to 1 replica if tight |
| Everything depends on Member 2's machine being on | Member 1 blocked on LLM calls | Replay cassettes for all tests; record cassettes early; Member 1 can run Ollama 3B on CPU as a stopgap |
| Ollama throughput for labelling 360 examples | Labels late for training | 14B on the 6700 XT ≈ 6–10 s per label, ≈ 1 h total; start Wed 16:00; resume-safe script |
| Groq free-tier rate limits during the demo (agents use it as primary) | 429s mid-demo | M5 token bucket set just under Groq's published limits; concurrency cap of 2–4 in M3; back-off on 429 honouring `retry-after`; Redis cache of LLM answers by prompt hash; the small `8b-instant` model for cheap roles; rehearse the demo with the exact ideas and keep their cassettes as a last-resort `replay` profile |
| Groq model ids change or are retired | Calls fail | Ids only in `config/models.yaml`; check them on Day 0 and again at the Friday smoke run |
| Demo laptop RAM (11 GB) | Pods evicted mid-demo | Demo overlay (1 replica, CronJobs suspended, no Jenkins/14B), models in VRAM, WSL2 cap 7 GB, rehearsal Friday |
| Prompts tuned on 14B behave differently on Groq 70B or the 3B fallback | Invalid or weak agent output | Friday demo smoke run on Groq and on 3B (Groq blocked); validation + retry |
| Docker Desktop can't see the GPU on Windows | No GPU models | Test tonight with `nvidia-smi` in a container; else native Ollama for Windows (same port); else `SCORER_BACKEND=llamacpp` on CPU and Groq fallback for agents |
| k3d netpol not enforced | Fails G§9.3 | Test it on Day 1 morning; fallback minikube + Calico |
| Scope | Unfinished modules | Cut list in `03-SCHEDULE.md`; thin versions already deployed |
