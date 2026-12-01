# M10t Fine-tuning pipeline — Implementation

Owner: **Member 2** (hand-checking shared with Member 1) · Branch `feat/m10t-*`

## Files
```
jobs/finetune/{build_dataset.py, label_with_ollama.py, review_cli.py, split.py, train.py, export.sh, evaluate.py, requirements-rocm.txt, requirements-cuda.txt, README.md}
jobs/finetune/data/{raw.jsonl, labelled.jsonl, train.jsonl, test.jsonl}   jobs/finetune/runs/*.json
eval/results/finetune.{json,md}
```

## Tasks
| # | Task | When |
|---|---|---|
| 1 | ROCm env + smoke train (20 hand-written examples, 20 steps, merge, GGUF, load) | Tue night |
| 2 | `build_dataset.py` (sampling over dimensions and levels, exclusions) | Wed 16–17 |
| 3 | `label_with_ollama.py` (resume-safe, writes per row) → run ≈ 1 h | Wed 17–20 |
| 4 | `review_cli.py` for hand-checking (shows rubric, evidence, draft; accept/edit) | Wed 20 |
| 5 | Hand-check 60+ (both members) | Thu 13–15 |
| 6 | `split.py` + train on Member 2's PC | Thu 14–15:30 |
| 7 | Export + Release | Thu 15:30–16 |
| 8 | `evaluate.py` 4 columns → table + "didn't help" case | Thu 19–23 |

## Commands (documented in jobs/finetune/README.md)
```
python build_dataset.py --n 400 --out data/raw.jsonl
python label_with_ollama.py --model qwen2.5:14b-instruct-q4_K_M --in data/raw.jsonl --out data/labelled.jsonl
python review_cli.py --in data/labelled.jsonl --reviewer <github-login>
python split.py --by idea --test-from-checked --out data/
HSA_OVERRIDE_GFX_VERSION=10.3.0 python train.py --base Qwen/Qwen2.5-1.5B-Instruct --data data/ --out runs/<date>
./export.sh runs/<date>
python evaluate.py --test data/test.jsonl --models base,finetuned,groq,ollama14b
```

## Tests
`split.py` asserts no idea overlap; dataset covers every (dimension, level); labelled-set
ideas absent; prompt format matches `services/scorer/prompt.py`.

## Done when
- [ ] ≥ 300 examples, ≥ 60 hand-checked and marked; split by idea.
- [ ] Weights on a Release (not git); comparison table and "didn't help" case in `eval/results/`.
- [ ] Fine-tuning comparison screenshot.

## Cut if late
2 epochs; evaluate base + fine-tuned + Groq only.
