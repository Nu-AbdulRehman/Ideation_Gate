"""LoRA fine-tuning of the M10 scoring model (M10t design §3, G§6.2).

Plain LoRA in fp16 (no bitsandbytes, no 4-bit) with PEFT + TRL SFTTrainer. The same script
runs on ROCm (Member 2's PC) and CUDA (Kaggle/Colab fallback): PyTorch exposes both as "cuda".

Loss is on the assistant turn only (prompt/completion format). A validation slice is split by
idea, never by row, so no idea is in both train and validation (CLAUDE.md §1.13).

Writes the adapter to <out>/adapter and a run record (settings, losses, VRAM, time) to
<out>.json, which is committed; the weights in <out>/ are not.

  HSA_OVERRIDE_GFX_VERSION=10.3.0 python train.py --base <model> --data data/train.jsonl \
      --out runs/2026-12-03
  smoke: add --max-steps 20 --val-frac 0
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import random
import time
from pathlib import Path
from typing import Any

import peft
import torch
import transformers
import trl
from datasets import Dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, TrainerCallback
from trl import SFTConfig, SFTTrainer

TARGET_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    for r in rows:
        roles = [m["role"] for m in r["messages"]]
        if roles != ["system", "user", "assistant"]:
            raise ValueError(f"{r.get('idea_id')}: expected system/user/assistant, got {roles}")
        json.loads(r["messages"][-1]["content"])  # the target must itself be valid JSON
    return rows


def split_by_idea(
    rows: list[dict[str, Any]], val_frac: float, seed: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    ideas = sorted({r["idea_id"] for r in rows})
    random.Random(seed).shuffle(ideas)
    if not 0 <= val_frac < 1:
        raise ValueError(f"--val-frac must be in [0, 1), got {val_frac}")
    n_val = round(len(ideas) * val_frac)
    val_ideas = set(ideas[:n_val])
    train = [r for r in rows if r["idea_id"] not in val_ideas]
    val = [r for r in rows if r["idea_id"] in val_ideas]
    if not train:
        raise ValueError("no training rows left after the validation split")
    if {r["idea_id"] for r in train} & {r["idea_id"] for r in val}:
        raise AssertionError("an idea is in both train and validation (CLAUDE.md §1.13)")
    return train, val


def check_lengths(rows: list[dict[str, Any]], tok: Any, max_len: int) -> None:
    """Fail rather than let truncation cut the JSON answer off a training target."""
    too_long = []
    for r in rows:
        text = tok.apply_chat_template(r["messages"], tokenize=False)
        n = len(tok(text, add_special_tokens=False).input_ids)
        if n > max_len:
            too_long.append(f"{r['idea_id']} ({n} tokens)")
    if too_long:
        raise SystemExit(f"rows longer than --max-len {max_len}: {', '.join(too_long)}")


def to_prompt_completion(rows: list[dict[str, Any]]) -> Dataset:
    return Dataset.from_list(
        [{"prompt": r["messages"][:-1], "completion": r["messages"][-1:]} for r in rows]
    )


class LossLog(TrainerCallback):  # type: ignore[misc]
    def __init__(self) -> None:
        self.history: list[dict[str, float]] = []

    def on_log(
        self, args: Any, state: Any, control: Any, logs: dict[str, float] | None = None, **kw: Any
    ) -> None:
        if logs:
            self.history.append({"step": state.global_step, **logs})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="HF model id or local path")
    ap.add_argument("--data", required=True, type=Path, help="chat JSONL (G§6.1)")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--max-steps", type=int, default=-1, help="> 0 overrides epochs (smoke run)")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--accum", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--val-frac", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fp32", action="store_true", help="fp32 base weights if fp16 gives NaN loss")
    args = ap.parse_args()

    if torch.version.hip:
        # TRL's fused Triton log-prob kernel fails to compile for gfx1030 ("PassManager::run
        # failed"); its plain PyTorch path computes the same loss. CUDA keeps the kernel.
        import trl.kernels.chunked_logprob as chunked

        if not hasattr(chunked, "_TRITON_AVAILABLE"):
            raise SystemExit("TRL changed: _TRITON_AVAILABLE is gone; re-check the ROCm workaround")
        chunked._TRITON_AVAILABLE = False
    if not torch.cuda.is_available():
        raise SystemExit("no GPU visible to torch (on ROCm: is HSA_OVERRIDE_GFX_VERSION set?)")
    gpu = torch.cuda.get_device_name(0)
    transformers.set_seed(args.seed)

    rows = load_rows(args.data)
    train_rows, val_rows = split_by_idea(rows, args.val_frac, args.seed)
    train_ds = to_prompt_completion(train_rows)
    val_ds = to_prompt_completion(val_rows) if val_rows else None

    tok = AutoTokenizer.from_pretrained(args.base)
    check_lengths(rows, tok, args.max_len)
    dtype = torch.float32 if args.fp32 else torch.float16
    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=dtype, device_map={"": 0})

    lora = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=TARGET_MODULES,
        bias="none",
        task_type="CAUSAL_LM",
    )
    cfg = SFTConfig(
        output_dir=str(args.out / "checkpoints"),
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        per_device_train_batch_size=args.batch,
        per_device_eval_batch_size=args.batch,
        gradient_accumulation_steps=args.accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_steps=0.03,  # transformers 5: a value < 1 is a ratio of the total steps
        max_length=args.max_len,
        completion_only_loss=True,
        gradient_checkpointing=True,
        fp16=not args.fp32,
        bf16=False,  # RDNA2 has no fast bf16 path (design §2.1)
        logging_steps=1,
        eval_strategy="epoch" if val_ds is not None and args.max_steps <= 0 else "no",
        save_strategy="no",
        report_to=[],
        seed=args.seed,
    )
    log = LossLog()
    trainer = SFTTrainer(
        model=model,
        args=cfg,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        processing_class=tok,
        peft_config=lora,
        callbacks=[log],
    )

    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    result = trainer.train()
    seconds = time.time() - t0
    final_eval = trainer.evaluate() if val_ds is not None else None

    trainer.model.save_pretrained(args.out / "adapter")
    tok.save_pretrained(args.out / "adapter")

    losses = [h["loss"] for h in log.history if "loss" in h]
    if any(math.isnan(x) for x in losses):
        raise SystemExit("NaN loss: rerun with --fp32")
    record = {
        "base": args.base,
        "data": str(args.data),
        "n_train_rows": len(train_rows),
        "n_val_rows": len(val_rows),
        "n_train_ideas": len({r["idea_id"] for r in train_rows}),
        "n_val_ideas": len({r["idea_id"] for r in val_rows}),
        "settings": {
            "lora_r": lora.r,
            "lora_alpha": lora.lora_alpha,
            "lora_dropout": lora.lora_dropout,
            "target_modules": TARGET_MODULES,
            "lr": args.lr,
            "scheduler": "cosine",
            "warmup_ratio": 0.03,
            "epochs": args.epochs,
            "max_steps": args.max_steps,
            "batch": args.batch,
            "grad_accum": args.accum,
            "max_len": args.max_len,
            "precision": "fp32" if args.fp32 else "fp16",
            "seed": args.seed,
            "gradient_checkpointing": True,
            "loss": "completion only",
        },
        "first_loss": losses[0] if losses else None,
        "last_loss": losses[-1] if losses else None,
        "train_loss_mean": result.training_loss,
        "final_eval": final_eval,
        "history": log.history,
        "steps": result.global_step,
        "seconds": round(seconds, 1),
        "peak_vram_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2),
        "gpu": gpu,
        "versions": {
            "python": platform.python_version(),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "peft": peft.__version__,
            "trl": trl.__version__,
            "hip": getattr(torch.version, "hip", None),
            "cuda": torch.version.cuda,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{args.out}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(
        f"loss {record['first_loss']} -> {record['last_loss']} in {record['steps']} steps, "
        f"{record['seconds']} s, peak {record['peak_vram_gib']} GiB on {gpu}"
    )


if __name__ == "__main__":
    main()
