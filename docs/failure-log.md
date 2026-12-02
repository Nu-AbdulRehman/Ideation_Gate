# Failure log

Breakages, appended as they happen (CLAUDE.md §5). Feeds the report's "known limits".

| Date | What broke | Cause | Fix / status |
|---|---|---|---|
| 2026-12-02 | Member 2's PC, Ollama (M10 serving): every model load segfaulted (`llama-server ... signal: segmentation fault`) | The system HIP runtime (`hip-runtime-amd` 10.1, HIP 7.16) crashes in `hipStreamCreate`/`hipMemcpyAsync` on the RX 6700 XT; rolling the rest of ROCm back to 10.1 did not help | Fixed: the Ollama service loads the pip ROCm 7.14 runtime from `/opt/rocm-ollama-7.14` via an `LD_LIBRARY_PATH` systemd drop-in. 14B: 36.4 tok/s, 100% GPU |
| 2026-12-02 | `jobs/finetune/train.py` (M10t): `SFTConfig.__init__() got an unexpected keyword argument 'warmup_ratio'` | transformers 5 folded `warmup_ratio` into `warmup_steps` (a value < 1 is a ratio) | Fixed: `warmup_steps=0.03` |
| 2026-12-02 | `jobs/finetune/train.py` (M10t): training crashed with `triton ... make_llir: PassManager::run failed` | TRL 1.19's fused Triton log-prob kernel does not compile for gfx1030 | Fixed: on ROCm only, `train.py` turns that kernel off (TRL's PyTorch path computes the same loss) and fails loudly if TRL renames the switch. CUDA keeps it |
| 2026-12-02 | Smoke model (M10t, 20 steps on 20 examples): scored a webcam-surveillance idea `risk: 4.5` (5 = safest) through Ollama, and `score: 0.5` with `evidence_ids: []` when given no evidence | Expected for a smoke run: no rubric anchors in the prompt and almost no data. The format was learned (valid JSON, real ids); the scale direction and the abstain rule were not | Open: the real run puts the rubric anchors in the system prompt and trains on 300+ rows; M9 must still turn a score without ids into an abstention (CLAUDE.md §1.4). Re-check both cases in `evaluate.py` |
