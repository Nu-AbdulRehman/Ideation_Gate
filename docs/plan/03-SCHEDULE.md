# Schedule: Tue 1 Dec evening → **Sat 5 Dec, 12:00 PM PKT** (submission)

Status: DRAFT v2. Times are Pakistan time (PKT). Assumes ~12 focused hours per person per
full day. Saturday is only a morning, so the report is written on Friday night and
Saturday is for final screenshots, the PDF and submitting by **11:00** (one hour buffer).

- **A = Member 1**, M. Abdul Rehman (24I-3001, `Nu-AbdulRehman`): Data and Platform.
- **B = Member 2**, M. Tahir Habib (24I-3087, `MTH99910`): Agents and Decision, plus the
  work that needs Member 2's PC (31 GB RAM, RX 6700 XT 12 GB): Ollama, labelling, the
  dev/test cluster and Jenkins until Friday. Fine-tuning also runs on that PC (ROCm, plain
  LoRA), with Kaggle/Colab as fallback. That PC is
  **not available at the demo**. The demo runs on Member 1's Windows laptop (RTX 3050 6 GB):
  the fine-tuned scorer runs locally on its GPU (Groq is the scorer's only fallback); the
  agents use Groq, with local Qwen2.5 3B on the same GPU as their fallback.

Rule for every day: nothing is "done" until it is merged into `dev` through a PR reviewed
by the other member and running on the shared cluster. Each evening, a `dev → main`
release PR so Jenkins deploys. Take each screenshot the moment the thing exists (list at
the bottom). Write each decision record when the decision is made (~20 min each).

## Day 0 · Tue 1 Dec, evening (≈ 4–5 h each)

| A (Member 1) | B (Member 2) |
|---|---|
| Create repo, `main` + `dev` protected, labels, one issue per task below | Install `ollama-rocm` with `HSA_OVERRIDE_GFX_VERSION=10.3.0` and `OLLAMA_HOST=0.0.0.0`; `ollama pull qwen2.5:14b-instruct-q4_K_M` (+ `qwen2.5:7b-instruct` as fallback); confirm `100% GPU` in `ollama ps` and measure tokens/s; **smoke train**: PyTorch-ROCm + PEFT + TRL, 20 examples, 20 steps, fp16 LoRA on Qwen2.5-1.5B, merge, convert to GGUF, load it (≈ 45 min) |
| Demo laptop (Windows): NVIDIA driver, WSL2, Docker Desktop (WSL2 backend), `.wslconfig` memory=7GB; `nvidia-smi` in a container; Ollama container with `--gpus all`; `ollama pull qwen2.5:3b-instruct-q4_K_M` (design §2.2) | |
| Request a Product Hunt developer token, a read-only GitHub PAT and a **Groq API key** now; note Groq's current free-tier limits and model ids into `config/models.yaml` | `config/verdict.yaml` (presets, thresholds, penalties) |
| Monorepo skeleton: `libs/contracts`, `libs/common`, service template, Dockerfile template, compose with postgres(pgvector) + redis | **M11 engine + all unit tests** (pure Python; nothing blocks it) |
| Both (20 min): merge-conflict exercise, each member authors one side → screenshot | Draft six rubric files `@v1` (anchors 0–5, one example per level) |

Exit: repo exists with protection; M11 PR open with green tests; Ollama answering on B's
machine.

## Day 1 · Wed 2 Dec: thin slice everywhere + real data

| Slot | A (Member 1) | B (Member 2) |
|---|---|---|
| 09–12 | `pr-checks.yml` (all jobs); Kustomize base for every service stub on a small local k3d; NetworkPolicy (default deny, M5 internet, `llm-client` → Ollama host:11434) | `LLMClient` with per-role primary/fallback from `config/models.yaml` (scorer: local → Groq; agents: dev Ollama 14B, demo Groq → local 3B), plus record/replay; M10 stub with `/score`, validation, retry, fallback |
| 12–16 | M5 tools (allow-list, robots, rate limit, cache, sanitiser), M4 scouts for HN + GitHub + PH, start full scrape | M9 four scorers with code features (stub M7 values), abstain rule; M3 Validate machine on stubs |
| 16–20 | M6i ingestion (normalise, dedupe, chunk, embed), load cards; **≥ 1,500 cards** | M10t `build_dataset.py` + `label_with_ollama.py` on the first cards; labelling 360 examples with Qwen2.5 14B in the background (≈ 1 h); prepare the Kaggle fallback (same `train.py`, account verified) |
| 20–22 | Card snapshot export + seed Job | **Dev/test k3d cluster on B's PC**; Jenkins in Docker, Jenkinsfile, pushing to GHCR; first deploy of all stubs → **all pods running**, green Jenkins run |
| 22–23 (both) | **NetworkPolicy test screenshot** on the shared cluster; write 10 retrieval queries by hand | Write 10 retrieval queries by hand |

Exit: every module deployed as at least a stub; CI required checks on; ≥ 1,500 cards;
labelling under way; a Validate run produces a verdict end to end.

## Day 2 · Thu 3 Dec: real Validate path + fine-tuning

| Slot | A (Member 1) | B (Member 2) |
|---|---|---|
| 09–13 | M6 hybrid search + rerank + filters + `/evidence`, `/similar`, `/stats`; retrieval eval of 4 variants; CI retrieval gate + baseline → **retrieval screenshot** | M3 Validate full: clarify (U5), evidence + on-demand scout + approval pause (U4), parallel scorers, challenge, stability; budgets |
| 13–15 (both) | Hand-check 30 labels | Hand-check 30 labels; split by idea; stop Ollama, **start training on B's PC** (≈ 15–30 min), restart Ollama |
| 15–19 | M7 niches, monthly series, rising/flat/saturated, gaps; `/features` wired into M9 | M12 critic (`/check`, input rail, budget gate); M10 serving with llama-cpp-python + GGUF from the Release |
| 19–23 | Gateway: auth, profile, runs, SSE, rate limits, M2 migrations + versioned cache | `evaluate.py`: base vs fine-tuned vs Groq (+ Ollama 14B) table → **fine-tuning screenshot**; record the "didn't help" case |

Exit: a real Validate run on the shared cluster from the API with evidence-cited scores from
the fine-tuned model; INSUFFICIENT EVIDENCE reproducible; retrieval gate green.

## Day 3 · Fri 4 Dec: Discover, UI, AgenticOps, report

| Slot | A (Member 1) | B (Member 2) |
|---|---|---|
| 09–13 | M13 trace collector, run trace tree, replay command, metrics, dashboard page | M8 ideator / gap analyst / skeptic + Discover machine (≤ 3 rounds, prune) |
| 13–17 | UI pages: login, profile, Discover form + results, history, compare, live run panel | UI: Validate + clarify, verdict card, challenge, what-if → v2, approval modal; component tests |
| 17–20 | Eval harness Job, drift report, registry check in CI; HPA; `kubectl top` → requests/limits; **rollout + rollback** and **failing Actions** screenshots | What-if reruns only changed scorers; behaviour tests (invalid JSON, timeout, empty source, poisoned page); **failing Jenkins** screenshot; **Demo smoke run** (18–19): demo config, run Validate + Discover + challenge + what-if with agents on Groq, then again with Groq blocked (agents on local 3B); force one scorer fallback to Groq; check JSON validity, latency, 429s; fix prompts |
| 20:00 | **Feature freeze** | **Feature freeze** |
| 20–21 (both) | **Demo-laptop rehearsal** on Member 1's laptop (11 GB RAM, RTX 3050 6 GB): bring the system up from the README with the demo overlay (k3d, GHCR images, snapshot, Groq key Secret, Ollama-CUDA container with the fine-tuned Q8 GGUF and the 3B agent fallback; `nvidia-smi` + `ollama ps`); record `kubectl top`; fix anything the README missed | same |
| 21–23 (both) | Label the 32-idea verdict set (8 clear GO, 8 clear NO-GO, 8 borderline, 8 thin evidence) independently, resolve differences | same; run harness → **before** matrix; tune T_go / T_no / floor → **after** matrix |
| 23–02 | Report: knowledge base, AgenticOps, platform + resources, known limits; UI / trace / dashboard / drift screenshots | Report: summary, architecture, verdict design + worked example, fine-tuning; decision records complete (≥ 3) |

Exit: U1–U10 work in the browser on the cluster; report draft complete.

## Day 4 · Sat 5 Dec: submit by 11:00

| Slot | A (Member 1) | B (Member 2) |
|---|---|---|
| 08–09:30 | Final `dev → main` release; demo laptop pulls the final SHA; all-pods screenshot | Read the whole report against D§6; fix gaps; missing screenshots |
| 09:30–10:30 | AI-usage log complete; contribution table (matches git history) | Export report PDF (≤ 10 pages + screenshots) |
| 10:30–11:00 (both) | Sign contribution table; check the repo is openable by markers; **submit on GCR** | same |
| 11:00–12:00 | Buffer | Buffer |

## Critical path and wall-clock waits

1. PH token + GitHub PAT (tonight) → scouts (Wed noon) → cards (Wed evening) → dataset +
   labels with Ollama 14B on B's PC (Wed night) → hand-check (Thu 13:00) → training (Thu 15:00) → model
   serving (Thu night).
2. M11 (Tue night) has no dependencies; it is the spine for every later test.
3. B's PC hosts Ollama, the dev/test cluster and Jenkins until Friday. It must stay on during
   work hours; A uses replay cassettes when it's off. Every Jenkins screenshot is taken before
   Friday 20:00, because that PC is not at the demo.
4. From the Friday demo rehearsal, the demo laptop runs the demo overlay (fine-tuned scorer
   local on its GPU, agents on Groq with the 3B fallback). All Saturday screenshots are taken there.
5. Retrieval queries are written before tuning (Wed night), never from system output.

## Cut list (apply in this order if a day's exit is missed)

1. Dashboard as a single HTML page with fewer charts.
2. Discover validates only the top 3 survivors; 2 debate rounds in demo config (cap stays 3).
3. M7 niche names from top terms instead of the LLM.
4. Compare view as a plain table; minimal styling.
5. Reranker only on top 10.
6. Serve the base GGUF if training fails, and report it honestly.
Never cut: M11 tests, evidence ids, netpol, CI checks, the 1,500 cards, the 60 hand-checked
labels, the report sections, any required screenshot.

## Screenshot checklist (D§6 item 3)

| Screenshot | When | Who |
|---|---|---|
| Merge-conflict PR | Tue | A |
| Protected `main` + a PR with required checks | Wed | A |
| Green and failing GitHub Actions run | Wed / Fri | A |
| Green and failing Jenkins run | Wed / Fri | B |
| All pods running | Wed (again Sat) | B / A |
| NetworkPolicy test | Wed | A |
| Retrieval result | Thu | A |
| Fine-tuning comparison | Thu | B |
| Rollout and rollback | Fri | A |
| Trace, dashboard, drift report | Fri | A |
| UI: profile, Discover, verdict card, challenge, what-if v2, INSUFFICIENT EVIDENCE | Fri | B |
