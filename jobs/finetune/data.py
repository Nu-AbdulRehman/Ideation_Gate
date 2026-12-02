"""Training-data loading and the split guards (CLAUDE.md §1.13). No torch, so CI tests it.

Chat rows (from prompt.py) carry `idea_id`, `label_source`, `checked_by` and `messages`.
Hand-checked rows are the test set (G§6.1) and ideas in the verdict labelled set (G§10) are
never trained on; both are refused here, before any training starts.
"""

from __future__ import annotations

import json
import random
from collections.abc import Iterable
from pathlib import Path
from typing import Any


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


def idea_ids(paths: Iterable[Path]) -> set[str]:
    """Every `idea_id` in the given JSONL files (e.g. data/checked.jsonl, the test set)."""
    out: set[str] = set()
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.add(str(json.loads(line)["idea_id"]))
    return out


def split_by_idea(
    rows: list[dict[str, Any]],
    val_frac: float,
    seed: int,
    exclude: set[str] | None = None,
    allow_checked: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Train/validation split by idea, never by row. Refuses hand-checked rows and any idea in
    `exclude` (the test set and the verdict labelled set) instead of quietly dropping them:
    such a row in the training file means the split step upstream is wrong.
    `allow_checked` is for the smoke run only, whose 20 rows were written by hand."""
    checked = sorted({r["idea_id"] for r in rows if r.get("checked_by")})
    if checked and not allow_checked:
        raise ValueError(
            f"{len(checked)} hand-checked idea(s) in the training file, e.g. {checked[0]}: "
            "they are the test set (CLAUDE.md §1.13)"
        )
    leaked = sorted({r["idea_id"] for r in rows} & (exclude or set()))
    if leaked:
        raise ValueError(
            f"{len(leaked)} excluded idea(s) in the training file, e.g. {leaked[0]} "
            "(test set or labelled set, CLAUDE.md §1.13)"
        )
    if not 0 <= val_frac < 1:
        raise ValueError(f"--val-frac must be in [0, 1), got {val_frac}")
    ideas = sorted({r["idea_id"] for r in rows})
    random.Random(seed).shuffle(ideas)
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
