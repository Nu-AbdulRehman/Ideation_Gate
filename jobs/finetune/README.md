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
| `libs/scoring/features.py` | Code-computed FEATURES per dimension; the M9 validators import the same module |
| `build_dataset.py` | Unlabelled rows: idea, evidence from M6, dimension, features |
| `label_with_ollama.py` | Draft labels with Qwen2.5 14B, checked in code, resume-safe |
| `libs/scoring/components.py` | Feasibility component step: model lists parts + sizes, code gives effort_hours and hours_margin (decision 0008) |
| `review_cli.py` | Hand-check in the terminal; writes `checked_by` |
| `check_sheet.py` | The same hand-check in a spreadsheet: `make` writes N rows with the anchors, evidence and draft; `read` turns the filled sheet into `checked-<login>.jsonl` with review_cli's rules |
| `split.py` | Test set = the checked rows; their ideas and labelled-set ideas leave training |
| `../../prompts/labeller@v1.yaml`, `components@v1.yaml` | The versioned labeller and component-step prompts |
| `test_labelling.py` | Tests for the five files above: `python -m pytest jobs/finetune` |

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

## Dataset and labels (Wed night → Thu 13:00)

Needs the kb loaded (Postgres + the M6 kb service; the M7 analyst is optional and adds the
competition features). Ollama must be serving `qwen2.5:14b-instruct-q4_K_M`.

```
cd jobs/finetune
export KB_DATABASE_URL=...          # read from the environment, never passed as an argument
python build_dataset.py --kb-url http://localhost:8002 --analyst-url http://localhost:8004 \
  --n 400 --out data/raw.jsonl      # --no-labelled-set only while eval/labelled/ doesn't exist
python label_with_ollama.py --in data/raw.jsonl --out data/labelled.jsonl   # ≈ 6 s/row
python review_cli.py --in data/labelled.jsonl --reviewer <github-login> --limit 35
python split.py --labelled data/labelled.jsonl --checked data/checked-*.jsonl --out data/
```

- `build_dataset.py`: ideas from kb cards (product pitches and complaint-derived ideas),
  3–8 evidence chunks from M6 `/search` with the idea's own card removed, about 15 % of rows
  with evidence retrieved for another idea (to teach low scores and abstention), dimensions
  spread evenly. Ideas in `eval/labelled/` are excluded by card id or normalised title (the
  run stops if the folder is missing, unless `--no-labelled-set`), and cards with the same
  normalised title become one idea. Feasibility rows first call the component step on the
  14B (`--ollama-url`, `--components-model`; ≈ 5 s each): a card whose step fails is skipped,
  and the plan is stored in `meta.components`. Features come from `features.py`, which the M9
  scorers must use too; keywords match whole words (`go` is not `google`), `*` marks a stem.
- `label_with_ollama.py`: the student's prompt plus the anchors of the row's own
  `rubric_version` and the versioned labeller prompt (`prompts/labeller@v1.yaml`, stored on
  each row as `labeller_prompt_version`). Ollama's JSON schema limits `evidence_ids` to the
  row's own ids; code then rounds the score to 0.5 and turns a score without ids into an
  abstention (recorded in `label_fixes`). An invalid answer is retried once with the error
  added to the conversation; rows that fail twice go to `labelled.errors.jsonl` (delete
  that file to retry them). Timeouts and HTTP errors are not written, so a rerun retries
  those rows; 5 in a row stop the run. Resume-safe. Checked on the rubrics' own worked
  examples (levels 0, 1, 3, 4, not shown to it): MAE 0.17, 24/24 within one point. On 12
  real kb rows: 12/12 labelled, 5.6 s/row mean.
- `review_cli.py`: shows anchors, idea, features, evidence and the draft; `a` accepts, `e`
  edits (it refuses ids outside the row's evidence and a score without ids). Writes
  `data/checked-<reviewer>.jsonl` with `checked_by`, `draft_label` and `corrected`. Both members check
  30–35 rows each.
- `split.py`: the test set is exactly the checked rows (raw, human label) in `data/test.jsonl`;
  every idea in it leaves training, all dimensions, and labelled-set ideas leave both sides.
  Writes `data/train.jsonl` as chat rows, asserts no idea overlap, fails under 60 test rows
  (G§6.1), and lists the (dimension, level) cells training has none of. Train with
  `--exclude-ideas data/test.jsonl` as a second guard.
- `python prompt.py data/<labelled>.jsonl` renders training rows with the anchors of each
  row's rubric (the smoke rows, `smoke@v0`, have none).

## Evaluation (G§6.3)

```
python evaluate.py --test data/test.jsonl \
  --model base=ollama:qwen2.5:1.5b-instruct --model finetuned=ollama:scorer-lora \
  --model hosted=m5:openai/gpt-oss-120b --m5-url http://localhost:18084 --out runs/eval-<date>
```

One table on the hand-checked rows: MAE and share within 1 point (where both human and model
scored), valid-JSON rate (the raw answer with no repair; `usable` is after the validator's
repairs), `errors` (timeouts and rate limits, kept out of every rate), share of cited ids that
exist, abstention agreement, latency and cost per score (answered calls only), plus the worst misses (one of them is the "fine-tuning did not
help" case for the report). No model sees the gold label or a decoder constraint the others
lack. Add `--train data/train.jsonl` to fail if any test idea is also in training. Hosted models
go through M5 `/llm` (port-forward `svc/tools`).

## Real run (Thu)

See `docs/plan/modules/M10t-fine-tuning/IMPLEMENTATION.md` for the split step. Training uses
the same command without `--max-steps` and `--allow-checked`, and with
`--exclude-ideas data/test.jsonl` so the test set can't be trained on.
If the loss is NaN in fp16, rerun with `--fp32`. On Kaggle/Colab the same script runs on CUDA.
