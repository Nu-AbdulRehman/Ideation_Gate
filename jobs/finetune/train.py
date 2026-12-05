"""LoRA fine-tuning of the M10 scoring model (M10t design §3, G§6.2).

Plain LoRA in fp16 (no bitsandbytes, no 4-bit) with PEFT + TRL SFTTrainer. The same script
runs on ROCm (Member 2's PC) and CUDA (Kaggle/Colab fallback): PyTorch exposes both as "cuda".

Loss is on the assistant turn only (prompt/completion format). A validation slice is split by
idea, never by row, so no idea is in both train and validation. Hand-checked rows and every
idea in --exclude-ideas (the test set, the labelled set) are refused (data.py, CLAUDE.md §1.13).

Writes the adapter to <out>/adapter and a run record (settings, losses, VRAM, time) to
<out>.json, which is committed; the weights in <out>/ are not.

  HSA_OVERRIDE_GFX_VERSION=10.3.0 python train.py --base <model> --data data/train.jsonl \
      --out runs/2026-12-03 --exclude-ideas data/test.jsonl
  smoke: add --max-steps 20 --val-frac 0 --allow-checked
"""

from __future__ import annotations

import argparse
import json
import math
import platform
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

from data import check_lengths, idea_ids, load_rows, split_by_idea

TARGET_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def to_prompt_completion(rows: list[dict[str, Any]]) -> Dataset:
    return Dataset.from_list(
        [{"prompt": r["messages"][:-1], "completion": r["messages"][-1:]} for r in rows]
    )


def local_revision(base: Path) -> str | None:
    """The HF commit of a `hf download --local-dir` copy, from its download metadata."""
    meta = base / ".cache" / "huggingface" / "download" / "config.json.metadata"
    if not meta.is_file():
        return None
    return meta.read_text(encoding="utf-8").splitlines()[0].strip() or None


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
    ap.add_argument("--base-id", help="HF id to record when --base is a local path")
    ap.add_argument("--base-revision", help="HF commit to record (read from a local download)")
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
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--lora-alpha", type=int, default=32)
    ap.add_argument("--lora-dropout", type=float, default=0.05)
    ap.add_argument("--warmup-ratio", type=float, default=0.03)
    ap.add_argument(
        "--exclude-ideas",
        type=Path,
        nargs="+",
        help="JSONL files whose idea_ids must not be trained on (data/test.jsonl). Required "
        "unless --allow-checked (smoke run), so the test set can't be forgotten",
    )
    ap.add_argument(
        "--allow-checked",
        action="store_true",
        help="smoke run only: train on hand-written rows that carry checked_by",
    )
    ap.add_argument("--fp32", action="store_true", help="fp32 base weights if fp16 gives NaN loss")
    args = ap.parse_args()
    if not args.exclude_ideas and not args.allow_checked:
        raise SystemExit("--exclude-ideas data/test.jsonl is required (CLAUDE.md §1.13)")
    if Path(args.base).is_dir() and not args.base_id:
        raise SystemExit("--base is a local path: pass --base-id (the HF id) for the run record")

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
    excluded = idea_ids(args.exclude_ideas or [])
    train_rows, val_rows = split_by_idea(
        rows, args.val_frac, args.seed, excluded, allow_checked=args.allow_checked
    )
    train_ds = to_prompt_completion(train_rows)
    val_ds = to_prompt_completion(val_rows) if val_rows else None

    tok = AutoTokenizer.from_pretrained(args.base)
    check_lengths(rows, tok, args.max_len)
    dtype = torch.float32 if args.fp32 else torch.float16
    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=dtype, device_map={"": 0})

    lora = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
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
        warmup_steps=args.warmup_ratio,  # transformers 5: a value < 1 is a ratio of the steps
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

    losses = [h["loss"] for h in log.history if "loss" in h]
    if any(math.isnan(x) for x in losses):  # before saving: a NaN adapter must not be exported
        raise SystemExit("NaN loss: rerun with --fp32")
    trainer.model.save_pretrained(args.out / "adapter")
    tok.save_pretrained(args.out / "adapter")
    record = {
        # The HF id and commit, never a local path (it would leak a home directory).
        "base": args.base_id or args.base,
        "base_revision": args.base_revision or local_revision(Path(args.base)),
        "excluded_ideas": len(excluded),
        "allow_checked": args.allow_checked,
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
            "warmup_ratio": args.warmup_ratio,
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
