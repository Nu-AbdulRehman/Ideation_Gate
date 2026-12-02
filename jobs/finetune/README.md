# jobs/finetune — M10t scoring-model fine-tuning

Builds, trains and exports the M10 scoring model: Qwen2.5-1.5B-Instruct + LoRA, plain fp16
(M10t design, G§6). Weights never go into git: `runs/*/` is ignored, and the GGUFs are
published as a GitHub Release asset (G§6.2). The small run record `runs/<name>.json`
(settings, losses, VRAM, time) is committed.

## Files

| File | What it does |
|---|---|
| `prompt.py` | The chat format (G§6.1). The M10 scorer must build prompts with the same `build_messages` |
| `train.py` | LoRA training with PEFT + TRL, loss on the answer only, validation split by idea |
| `data.py` | Row loading and the split guards (no torch): refuses hand-checked rows and `--exclude-ideas` |
| `merge.py` | Merges the adapter into the base model (fp16 safetensors) |
| `export.sh` | merge → GGUF f16 → Q8_0 + Q4_K_M → `SHA256SUMS` |
| `Modelfile.template` | Ollama import of the GGUF |
| `smoke_check.py` | Loads a GGUF in Ollama and llama-cpp-python; writes `runs/<name>-check.json` |
| `runs/<name>.json`, `.SHA256SUMS`, `-check.json` | Committed run record, GGUF checksums and load-check transcript |
| `data/smoke_raw.jsonl` | 20 hand-written smoke examples (`smoke@v0`), **not** training data |
| `test_finetune.py` | Tests for the prompt format and data guards: `python -m pytest jobs/finetune` (no GPU needed; CI runs them through `pyproject.toml`) |

## Setup (Member 2's PC: ROCm, RX 6700 XT)

```
python3.12 -m venv .venv-rocm && . .venv-rocm/bin/activate
pip install torch==2.15.0+rocm7.14 --index-url https://download.pytorch.org/whl/rocm7.14
pip install -r jobs/finetune/requirements-rocm.txt
export HSA_OVERRIDE_GFX_VERSION=10.3.0     # gfx1031 runs the gfx1030 kernels
git clone --depth 1 https://github.com/ggml-org/llama.cpp && \
  cmake -S llama.cpp -B llama.cpp/build && cmake --build llama.cpp/build --target llama-quantize
```

Free the GPU before training: unload Ollama's models
(`curl localhost:11434/api/generate -d '{"model":"<m>","keep_alive":0}'`) or stop the service.

## Smoke run (Day 0)

```
cd jobs/finetune
python prompt.py data/smoke_raw.jsonl > data/smoke.jsonl
python train.py --base Qwen/Qwen2.5-1.5B-Instruct --data data/smoke.jsonl \
  --out runs/smoke --max-steps 20 --val-frac 0 --allow-checked
LLAMA_CPP=../../../tools/llama.cpp ./export.sh runs/smoke
ollama create scorer-smoke -f runs/smoke/Modelfile
python smoke_check.py --run runs/smoke --ollama-model scorer-smoke
```

With a local copy of the base model, pass `--base <path> --base-id Qwen/Qwen2.5-1.5B-Instruct`
(the run record stores the HF id and revision, never the path) and give the same path to
`export.sh` as its second argument. `--allow-checked` is for the smoke rows only: they were
written by hand and carry `checked_by`, which a real run refuses (they would be test rows).

Passes when: torch sees the GPU, the loss goes down, the adapter merges, and the GGUF loads
in Ollama and llama-cpp-python and answers with valid JSON.

## Real run (Thu)

See `docs/plan/modules/M10t-fine-tuning/IMPLEMENTATION.md` for the dataset, labelling,
hand-check and split steps. Training uses the same command without `--max-steps` and
`--allow-checked`, and with `--exclude-ideas data/test.jsonl` so the test set can't be trained on.
If the loss is NaN in fp16, rerun with `--fp32`. On Kaggle/Colab the same script runs on CUDA.
