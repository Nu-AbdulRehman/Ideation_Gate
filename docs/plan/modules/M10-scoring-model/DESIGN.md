# M10 Scoring Model — Design

Status: DRAFT v1 · Sources: D§4 M10, G§6.2 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
A fine-tuned 1.5B model in its own service that applies the rubrics and returns a strict
DimensionScore JSON. **It always runs locally. Groq is its only fallback.**

## 2. Model
Qwen2.5-1.5B-Instruct + LoRA (M10t), merged, GGUF: Q8_0 for GPU, Q4_K_M for CPU. Stored as a
GitHub Release asset (never in git). Name `scorer-lora@vN`.

## 3. Serving
`services/scorer` (FastAPI) is M10's container. Backend by `SCORER_BACKEND`:
- `ollama` (default): calls Ollama with the imported model (`ollama create scorer-lora -f Modelfile`).
  Dev: Member 2's PC; demo: Ollama-CUDA container on Member 1's laptop (RTX 3050), reached via
  Service `ollama-host` → `host.k3d.internal:11434`. JSON schema passed as Ollama `format`.
- `llamacpp`: llama-cpp-python in the pod with the Q4 GGUF (initContainer downloads it; memory
  limit ≈ 2 Gi). Used if the GPU path fails.

## 4. API
`POST /score` `{dimension, rubric_version, idea, profile_summary, features, evidence[{id, source, quote}], run_id}`
→ DimensionScore `{dimension, score, confidence, evidence_ids, reason, rubric_version, model}`.

Flow: build prompt in the exact training format (system: "Score the idea on {dimension} using
rubric {version}. Reply with JSON only." + rubric anchors; user: IDEA / FEATURES / EVIDENCE
blocks) → local model → validate against schema and evidence set → on failure **retry once**
locally with the error appended → on failure **Groq via M5 `/llm`** with the same prompt →
validate → on failure return abstain. Every fallback: `fallbacks_total{reason}` + trace
`fallback: true`.

## 5. Readiness and resources
`/ready` true only after a warm-up call succeeds. Requests/limits from `kubectl top`.
Latency target: < 1 s per score on the RTX 3050 (Q8), < 6 s on CPU (Q4).

## 6. Metrics
`score_requests_total{dimension,backend}`, `score_latency_seconds{backend}`,
`score_invalid_json_total`, `fallbacks_total{reason}`.
