# M10t Fine-tuning pipeline — Design

Status: DRAFT v1 · Sources: D§4 M10/M10t, G§6.1–6.3, G§10 · Owner: **Member 2** (`MTH99910`)

## 1. Purpose
Offline: build the dataset, train, evaluate and publish the scoring model. Data, scripts
and documented commands live in the repo (`jobs/finetune`).

## 2. Dataset
- ≥ 360 examples (target 400) of (idea, evidence, dimension) covering all six dimensions and
  all score levels 0–5. Ideas from: product cards (as "the idea"), complaint-derived ideas,
  and generated variants. **Excluded**: any idea in the verdict labelled set (`eval/labelled/`).
- Evidence per example: 3–8 chunks retrieved from M6 (some deliberately weak/irrelevant to
  teach low scores and abstention).
- Draft labels by Qwen2.5 14B on Member 2's PC (Ollama) with the rubric; Groq only if ROCm
  fails (label source recorded per row).
- Hand-check ≥ 60 (target 70): both members, 30–35 each, field `checked_by`, corrections
  applied. These form the test set.
- Split **by idea** 80/20 (`split.py` asserts zero idea overlap); hand-checked rows go to test.
- Format: G§6.1 chat JSONL, prompt built by the same `prompt.py` the server uses.

## 3. Training (primary: Member 2's PC, ROCm)
PyTorch-ROCm + transformers + PEFT + TRL `SFTTrainer`; plain LoRA, fp16 mixed precision, no
bitsandbytes/4-bit; `HSA_OVERRIDE_GFX_VERSION=10.3.0`; Ollama stopped during training.
LoRA r=16, α=32, dropout 0.05, all attention + MLP projections; lr 2e-4 cosine, warmup 3 %;
3 epochs; batch 4 × accum 2; max len 2048; gradient checkpointing; loss on assistant tokens
only; eval on a 10 % validation slice of train each epoch. Settings and losses saved to
`jobs/finetune/runs/<date>.json`. Fallback: same `train.py --device cuda` on Kaggle/Colab.

## 4. Export
Merge adapter → save fp16 → `convert_hf_to_gguf.py` → `llama-quantize` Q8_0 and Q4_K_M →
SHA256 → GitHub Release `scorer-lora-v1`. Modelfile template committed.

## 5. Evaluation (G§6.3)
On the hand-checked test set, run: base Qwen2.5-1.5B, fine-tuned, Groq (hosted column),
and Ollama 14B (extra column). Report one table: MAE vs human, share within 1 point,
valid-JSON rate, share of evidence ids that are real, latency p50, cost per score. Pick one
example where fine-tuning did not help and explain why.
