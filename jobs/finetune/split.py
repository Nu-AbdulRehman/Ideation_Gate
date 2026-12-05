"""Train/test split for M10t (M10t design §2, G§6.1, CLAUDE.md §1.13).

- The test set is exactly the hand-checked rows (data/checked.jsonl, from review_cli.py),
  with the human label. Every idea in it is removed from training, all dimensions.
- Ideas in the verdict labelled set (eval/labelled/, G§10) are dropped from both sides,
  matched by card id or normalised title, because they may only be written after the
  dataset was built.
- The split is by idea and asserts no overlap. train.py makes its own validation slice from
  the training ideas, and refuses any checked row or test idea (--exclude-ideas).

Outputs: <out>/train.jsonl (chat rows for train.py) and <out>/test.jsonl (raw rows with the
human label, for evaluate.py). Prints counts and the (dimension, level) cells that training
lacks, so gaps are seen before training.

  python split.py --labelled data/labelled.jsonl \
      --checked data/checked-MTH99910.jsonl data/checked-Nu-AbdulRehman.jsonl --out data/
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from build_dataset import excluded_ideas, norm_title
from prompt import DIMENSIONS, to_chat_row

REPO = Path(__file__).resolve().parents[2]
LEVELS: tuple[str, ...] = ("0", "1", "2", "3", "4", "5", "abstain")
Row = dict[str, Any]


def read_jsonl(path: Path) -> list[Row]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def level(row: Row) -> str:
    score = row["label"]["score"]
    return "abstain" if score is None else str(math.floor(score))


def in_labelled_set(row: Row, exclude: tuple[set[str], set[str]]) -> bool:
    ids, titles = exclude
    meta = row.get("meta") or {}
    card, name = meta.get("card_id"), meta.get("card_name")
    return (
        (card is not None and card in ids)
        or norm_title(row["idea"]["title"]) in titles
        or (bool(name) and norm_title(name) in titles)
    )


def split(
    labelled: list[Row], checked: list[Row], exclude: tuple[set[str], set[str]] = (set(), set())
) -> tuple[list[Row], list[Row], dict[str, Any]]:
    # review_cli appends; if a row was checked twice, the last decision wins.
    latest = {(r["idea_id"], r["dimension"]): r for r in checked}
    test = [r for r in latest.values() if not in_labelled_set(r, exclude)]
    if any(not r.get("checked_by") for r in test):
        raise ValueError("a row in the checked file has no checked_by")
    test_ideas = {r["idea_id"] for r in test}

    train, dropped_test, dropped_set = [], 0, 0
    for r in labelled:
        if r.get("checked_by"):
            raise ValueError(
                f"{r['idea_id']}: the labelled file holds a checked row; "
                "checked rows belong in the checked file only"
            )
        if in_labelled_set(r, exclude):
            dropped_set += 1
        elif r["idea_id"] in test_ideas:
            dropped_test += 1
        else:
            train.append(r)

    overlap = {r["idea_id"] for r in train} & test_ideas
    if overlap:
        raise AssertionError(f"ideas on both sides: {sorted(overlap)[:5]} (CLAUDE.md §1.13)")

    cells = Counter((r["dimension"], level(r)) for r in train)
    report = {
        "train_rows": len(train),
        "train_ideas": len({r["idea_id"] for r in train}),
        "test_rows": len(test),
        "test_ideas": len(test_ideas),
        "test_corrected": sum(1 for r in test if r.get("corrected")),
        "dropped_same_idea_as_test": dropped_test,
        "dropped_labelled_set": dropped_set + len(latest) - len(test),
        "train_levels": {d: {lv: cells[(d, lv)] for lv in LEVELS} for d in DIMENSIONS},
        "train_missing_cells": [
            f"{d}:{lv}" for d in DIMENSIONS for lv in LEVELS if cells[(d, lv)] == 0
        ],
    }
    return train, test, report


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="split")
    p.add_argument("--labelled", type=Path, required=True)
    p.add_argument(
        "--checked", type=Path, nargs="+", required=True, help="one checked.jsonl per reviewer"
    )
    p.add_argument("--out", type=Path, required=True, help="folder for train.jsonl, test.jsonl")
    p.add_argument("--labelled-dir", type=Path, default=REPO / "eval" / "labelled")
    p.add_argument(
        "--no-labelled-set", action="store_true", help="the verdict labelled set doesn't exist yet"
    )
    p.add_argument("--min-test", type=int, default=60, help="G§6.1: at least 60 hand-checked")
    a = p.parse_args(argv)
    if a.no_labelled_set:
        exclude: tuple[set[str], set[str]] = (set(), set())
    elif not a.labelled_dir.is_dir():
        p.error(
            f"{a.labelled_dir} is missing; pass --no-labelled-set only if it doesn't "
            "exist yet (CLAUDE.md §1.13)"
        )
    else:
        exclude = excluded_ideas(a.labelled_dir)
    checked = [r for path in a.checked for r in read_jsonl(path)]
    train, test, report = split(read_jsonl(a.labelled), checked, exclude)
    print(json.dumps(report, indent=1))
    if len(test) < a.min_test:
        print(
            f"only {len(test)} hand-checked test rows; need {a.min_test} (G§6.1)", file=sys.stderr
        )
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "train.jsonl").open("w", encoding="utf-8") as f:
        for r in train:
            f.write(json.dumps(to_chat_row(r), ensure_ascii=False) + "\n")
    with (a.out / "test.jsonl").open("w", encoding="utf-8") as f:
        for r in test:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
