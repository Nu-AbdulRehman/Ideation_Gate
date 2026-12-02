# AI-usage log (D§6 item 4, G§11.2)

Every AI-assisted step is logged here as it happens. "What you changed" is mandatory even when the output was accepted as-is.

| Date | Tool | What you asked for | What you changed | Why |
|---|---|---|---|---|
| 2026-12-01 | Claude Code (no branch) | Review PR #1 (harness, plan, design docs) before merging | Approved with 6 follow-ups (dev unprotected, missing decisions/AI-usage/skills, Q8_0 vs Q4_K_M, stale serving row, path typo, ROCm state) | G§4.2: one review from the other member |
| 2026-12-01 | Claude Code (no branch) | Set up Member 2's PC: Ollama-ROCm, a system-wide `HSA_OVERRIDE_GFX_VERSION=10.3.0`, and a Python 3.12 PyTorch-ROCm venv | Ran the sudo script myself. torch sees the GPU (fp16 13.6 TFLOPS); Ollama 0.40.19 on ROCm (gfx1030, 12 GiB). The system HIP runtime (hip-runtime-amd 10.1) segfaulted on model load, so the service now loads the pip ROCm 7.14 runtime from /opt/rocm-ollama-7.14. Measured: qwen2.5:14b-instruct-q4_K_M 100% GPU, 36.4 tok/s; qwen2.5:7b-instruct 100% GPU, 69.5 tok/s | Design §2.1 |
| 2026-12-01 | Claude Code, task list in `caveman` format (feat/m11-verdict-engine) | Strip M11 into ≤90-min tasks. The `caveman` skill is not in the repo yet, so the list was written by hand in its format: write config/verdict.yaml (M11, D§5.3) · write config loader + validation (M11, G§12) · implement 4 gates in order (M11, D§5.2) · implement weighted score + confidence + decision (M11, D§5.3) · implement sensitivity 14 runs (M11, D§5.3) · implement what-if search (M11, D§5.3) · implement challenge apply (M11, D§5.3) · expose /verdict /whatif /challenge-apply /health /ready (M11, G§3) · write unit + property + API tests (M11, D§4 M11) · build Dockerfile (M11, G§4.4) | Accepted as-is | CLAUDE.md §6: `caveman` is mandatory at the start of a phase |
| 2026-12-01 | Claude Code, `ponytail` format (feat/m11-verdict-engine) | Decide the edge rules for abstentions, rounding, weakest dimension and what-if | Recorded as ASSUMED in `docs/decisions/0002`, waiting for Member 1's review | D§5 leaves these open |
| 2026-12-01 | Claude Code (feat/m11-verdict-engine) | Pre-PR hardening review | 4 findings: infinite/NaN input caused a 500 (fixed, tested); unbounded lists (capped, tested); config read only at startup (WONTFIX: the Kustomize configMapGenerator hash triggers a rollout, so there's no rebuild); `available_hours` trusted from M9 (WONTFIX: M9 owns that feature; raise it with M9) | CLAUDE.md §6 rule 4 |

## Task log

- 2026-12-01 · main · Reviewed and merged PR #1 (harness and plan docs).
- 2026-12-01 · (local) · Set up Member 2's environment: Ollama-ROCm with the gfx1031→10.3.0 override, a `.venv-rocm` with torch 2.15+rocm7.14 / transformers / peft / trl, and k3d 5.9 (design §2.1).
- 2026-12-02 · (local) · Debugged Ollama crashing on model load: traced the segfault into the system HIP runtime, tried a ROCm 10.1 rollback (did not help), then pointed the service at the ROCm 7.14 runtime via a systemd LD_LIBRARY_PATH drop-in. Both models at 100% GPU (14B 36.4 tok/s, 7B 69.5 tok/s).
- 2026-12-01 · feat/m11-verdict-engine · M11 Verdict Engine: config/verdict.yaml, the pure engine (gates, score, confidence, decision, sensitivity, what-if, challenge), FastAPI routes, Dockerfile, and 131 tests at 99 % coverage. Reproduces D§5.4 (M11, D§5, G§2.3).
