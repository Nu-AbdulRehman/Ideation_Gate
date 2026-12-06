# Requests and limits (G§9.1)

Every request and limit in `k8s/base` comes from a measurement, not a guess
(CLAUDE.md §1.16). Method: `scripts/measure_resources.sh 8 10` (8 × `kubectl top pods
--containers`, 10 s apart) while a load loop ran 60 × (register a user, `/ready`, one
`/search`). Rule: request ≈ measured peak; memory limit ≈ 2 × peak (OOM margin); CPU limit
≈ 4 × peak (over-limit CPU is throttled, not killed). Floors: 25m CPU request, 128Mi memory
limit for a Python service.

## Measurement 1 — 2026-12-02, k3d v5.9 (k3s v1.35) on Member 1's laptop, demo overlay

| pod/container | peak CPU (m) | peak memory (Mi) | set request | set limit | note |
|---|---|---|---|---|---|
| gateway | 156 | 129 | 150m / 128Mi | 600m / 256Mi | argon2 hashing on register dominates |
| kb | 925 | 372 | (superseded, see measurement 2) | | kb was empty |
| tools | 117 | 61 | 100m / 64Mi | 500m / 128Mi | |
| scouts | 323 | 81 | 25m / 96Mi | 500m / 192Mi | CPU peak was the load generator's own `kubectl exec` in this pod, not the service |
| agentops | 5 | 63 | 25m / 64Mi | 250m / 128Mi | idle: no traces yet |
| postgres | 20 | 80 | (superseded, see measurement 2) | | empty databases |
| redis | 13 | 13 | 25m / 32Mi (kept) | 250m / 128Mi (kept) | limit must exceed `--maxmemory 96mb` |

Not yet measured (no image in the cluster at the time): `analyst`, `ui`, the `ingestion`
CronJob (2.3 GiB peak seen with `docker stats` on a 500-item batch before the chunker fix,
record 0006), and Member 2's services.

## Measurement 2 — 2026-12-02, kb and postgres with the real kb loaded (10,487 cards)

kb was **OOM-killed** at the 768 Mi limit on its first real search in k3d. Measured with
`docker stats` (kb container on the compose kb, 15 then 12 varied searches back to back):

| container | setting | peak CPU | peak memory | set request | set limit |
|---|---|---|---|---|---|
| kb | fastembed defaults | – | 1,671 MiB and growing | – | – |
| kb | rerank batch 8, 600-char inputs, 2 ONNX threads (commit `perf(kb)`) | 2.33 cores | 658 MiB (flat) | 1 CPU / 640Mi | 2500m / 1280Mi |
| postgres | 10,487 cards, 13,231 chunks, HNSW | 0.10 cores | 300 MiB | 100m / 320Mi | 1 / 768Mi |

kb's CPU request is below its peak on purpose: a search is a 1.3 s burst and the pod is
idle between them, so requesting 2.3 cores would reserve a third of the demo laptop for
nothing. The limit sits just above the measured peak.

## Measurement 3 — 2026-12-05, verdict (M11) in k3d

The `verdict:1a5cbc4` image was deployed alone into the demo cluster. The load was the
D§5.4 worked example (GO, BORDERLINE, 70.5): 1,500 `POST /verdict` calls at 8 in parallel
from the gateway pod. Each call runs the gates, the score, sensitivity (14 runs) and
what-if (up to ~270 engine evaluations). Readings are from `kubectl top`.

| container | idle | peak CPU | peak memory | latency | set request | set limit |
|---|---|---|---|---|---|---|
| verdict | 3m / 42Mi | 370m | 45Mi (flat) | p50 237 ms, p95 424 ms | 50m / 64Mi | 500m / 256Mi |

Memory doesn't grow with load (pure computation, no cache). The CPU limit sits above the
measured peak, so 8 concurrent verdicts aren't throttled.

## Measurement 4 — 2026-12-06, critic (M12) in k3d

The `critic:a6f983b` image (the #44 merge) was deployed alone, and the readings are from `kubectl top`. Two loads were run:
- 1,000 `POST /input-rail` calls at 8 in parallel, with a 2 KB text containing a phone number and an injection phrase;
- 5 real `POST /check` calls, citing kb evidence and calling Groq `gpt-oss-120b` through M5.

| container | idle | peak CPU | peak memory | latency | set request | set limit |
|---|---|---|---|---|---|---|
| critic | 6m / 45Mi | 136m (rail load) | 47Mi (flat) | rail p50 281 ms, p95 402 ms; /check about 1.2 s each | 50m / 64Mi | 500m / 192Mi |

`/check` spends its time waiting on M5 and Groq, so its CPU stays near idle. Each call reported `usage` of 613–1,125 tokens, about $0.0002–0.0004.

## Measurement 5 — 2026-12-06, scorer, validators, orchestrator and agents in k3d

Images built at `dev` 9c770f6, deployed with the `demo` overlay next to the real kb (11,532 cards),
analyst, Postgres and Redis. Load came from a python client inside the gateway pod; `kubectl top`
was sampled every 3 s. **What this does not cover:** there is no `scorer-lora` model and no Groq
key on this machine yet, so the scorer, agents and validators ran their error and abstention paths,
and no full Validate run was done. Re-measure after a real run (below).

| container | load | idle | peak CPU | peak memory | latency | set request | set limit |
|---|---|---|---|---|---|---|---|
| scorer | 120 `/score` at 8 in parallel (no model: hosted fallback refused) | 1m / 40Mi | 6m | 47Mi | 3.5 s each (waiting on upstream) | 50m / 64Mi | 500m / 192Mi |
| validators | 40 `/score/demand` at 4 in parallel (real kb and analyst, scorer abstains) | 1m / 39Mi | 10m | 41Mi | p50 2.3 s | 50m / 64Mi | 500m / 192Mi |
| agents | 150 `/gaps` at 8 in parallel (kb complaints search, model call refused: 502) | 2m / 40Mi | 45m | 43Mi | 1.0 s each | 50m / 64Mi | 500m / 192Mi |
| orchestrator | 3,000 `GET /runs/<unknown>` at 16 in parallel (a Postgres read each) | 1m / 55Mi | 86m | 56Mi | p50 22 ms, p95 79 ms | 100m / 96Mi | 500m / 192Mi |

Memory is flat in all four (no cache, no model in the process); limits are about 3-4x the peak
for memory and 5x for CPU, which throttles but never kills.

## Measurement 6 — 2026-12-06, a real end-to-end run in k3d (dev overlay)

All 14 images were built at `9c770f6`. `scripts/e2e_check.py` ran twice through the Ingress (register, profile, Validate, trace, Challenge, Discover with 1 fintech idea), with Groq live through M5, while `scripts/measure_resources.sh 36 10` sampled `kubectl top`. No Ollama was reachable, so every scorer call fell back to Groq `gpt-oss-120b`. For this run only, the scorer's readiness probe was pointed at `/health` on the live cluster (not committed; issue #65).

Peaks under real load: scorer 6m / 45Mi, validators 10m / 45Mi, orchestrator 14m / 60Mi, agents 7m / 45Mi. These fit within the measurement-5 values, so nothing changes.

Groq tokens per run, from the M13 traces (decision 0013):

| run | LLM calls | tokens | cost |
|---|---|---|---|
| Validate (intake + scorer fallback, 3 of 10 scorer calls succeeded) | 4 | 5,757 | $0.0022 |
| Challenge | 2 | 3,497 | $0.0013 |
| Discover, 1 idea, 1 round | 13 | 15,413 | $0.0058 |

With the scorer on the fallback, one Validate sends its dimension calls together and goes over the free tier's 8k tokens/min. M5 `/llm` answered 429 and 502, 4 of 6 dimensions abstained, and the verdict was INSUFFICIENT_EVIDENCE, as §1.5 requires. A full Validate needs the local scorer; on the fallback it needs about 11k tokens. Discover fits about 13 runs in the 200k tokens/day. (Feasibility's `no component plan` in this run was the Groq 400 fixed in #66.)

## Measurement 7 — 2026-12-06, the evaluation Job (M13) in k3d

One full run (`evaluation-2565c43`, 32 labelled ideas plus the injection probe, 24 minutes). There were 46 `kubectl top` samples, with the Job pod mostly waiting on the gateway. Peak: 53m CPU, 23Mi. Set to 53m / 32Mi requests and 212m / 64Mi limits (4× CPU, 2× memory, as for the services) in `k8s/jobs/evaluation.yaml` (#61).

Hosted calls in the same run, from the M5 metrics:
- Gemini: 257 calls.
- Limiter queue: 43 calls waited past 15 s and moved to the Groq backup, and 12 of those got Groq 429s.

M5's Gemini bucket now takes a burst of 5 per 20 s, still 15 a minute (#80).

## To do before the report

Re-run on the dev cluster with the snapshot loaded and a few real Validate runs, then update
this table and the manifests in one commit.
