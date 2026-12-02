"""Hand-check draft labels in the terminal (M10t design §2: ≥ 60 checked, both members).

Shows the rubric anchors, the idea, features, evidence and the draft label; you accept it or
correct it. Each decision is appended to --out at once (resume-safe), with `checked_by`, the
draft kept under `draft_label`, and `corrected` true when anything changed. Checked rows
become the test set, and split.py removes their ideas from training (CLAUDE.md §1.13).

Usage: python review_cli.py --in data/labelled.jsonl --reviewer <github-login> [--limit 35]
       [--dimension risk] [--out data/checked-<github-login>.jsonl]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from label_with_ollama import RUBRICS, done_keys, load_rubrics

Ask = Callable[[str], str]


def show(row: dict[str, Any], rubric: dict[str, Any]) -> str:
    lab = row["label"]
    lines = [f"=== {row['idea_id']} · {row['dimension']} ({row['rubric_version']})", "Anchors:"]
    lines += [
        f"  {lvl}: {rubric['anchors'][lvl]}" for lvl in sorted(rubric["anchors"], reverse=True)
    ]
    lines += [
        f"IDEA: {row['idea']['title']}: {row['idea']['summary']}",
        f"FEATURES: {json.dumps(row.get('features', {}), sort_keys=True)}",
        "EVIDENCE:",
    ]
    lines += [f"  [{e['id']}] ({e['source']}) {e['quote']}" for e in row["evidence"]]
    lines.append(
        f"DRAFT: score={lab['score']} conf={lab['confidence']} "
        f"ids={lab['evidence_ids']}\n       reason: {lab['reason']}"
    )
    return "\n".join(lines)


def parse_score(text: str) -> float | None:
    if text.strip().lower() in ("null", "none", "abstain", "-"):
        return None
    v = float(text)
    if not 0 <= v <= 5 or v * 2 != int(v * 2):
        raise ValueError("score must be 0-5 in steps of 0.5, or 'abstain'")
    return v


def edit(row: dict[str, Any], ask: Ask) -> dict[str, Any]:
    """Ask for each field; Enter keeps the draft value. Re-asks until the label is valid."""
    lab = dict(row["label"])
    allowed = [e["id"] for e in row["evidence"]]
    while True:
        try:
            s = ask(f"score [{lab['score']}]: ").strip()
            score = lab["score"] if not s else parse_score(s)
            i = ask(
                f"evidence ids, comma-separated, '-' for none [{','.join(lab['evidence_ids'])}]: "
            ).strip()
            ids: list[str]
            if i == "-":
                ids = []
            else:
                parts = [x.strip() for x in i.split(",")]
                ids = lab["evidence_ids"] if not i else [x for x in parts if x]
            bad = [x for x in ids if x not in allowed]
            if bad:
                raise ValueError(f"not in this row's evidence: {bad}")
            if score is not None and not ids:
                raise ValueError("a score needs evidence ids; type 'abstain' for no score")
            r = ask("reason [keep]: ").strip()
            c = ask(f"confidence [{lab['confidence']}]: ").strip()
            conf = lab["confidence"] if not c else float(c)
            if not 0 <= conf <= 1:
                raise ValueError("confidence must be 0-1")
        except ValueError as exc:
            print(f"  ! {exc}")
            continue
        return {
            "score": score,
            "confidence": conf,
            "evidence_ids": ids,
            "reason": r or lab["reason"],
        }


def review(
    rows: list[dict[str, Any]],
    rubrics: dict[str, dict[str, Any]],
    reviewer: str,
    out: Path,
    ask: Ask = input,
    say: Callable[[str], None] = print,
    limit: int | None = None,
) -> int:
    done = done_keys(out)
    todo = [r for r in rows if (r["idea_id"], r["dimension"]) not in done]
    n = 0
    with out.open("a", encoding="utf-8") as f:
        for row in todo:
            if limit is not None and n >= limit:
                break
            say(show(row, rubrics[row["rubric_version"]]))
            choice = ask("[a]ccept  [e]dit  [s]kip  [q]uit > ").strip().lower()
            if choice == "q":
                break
            if choice not in ("a", "e"):
                continue
            new = row["label"] if choice == "a" else edit(row, ask)
            rec = {
                **row,
                "label": new,
                "draft_label": row["label"],
                "checked_by": reviewer,
                "corrected": new != row["label"],
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
            say(f"-- {n} checked by {reviewer}")
    return n


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="review_cli")
    p.add_argument("--in", dest="inp", type=Path, required=True)
    p.add_argument("--out", type=Path, help="default: data/checked-<reviewer>.jsonl")
    p.add_argument("--reviewer", required=True, help="your GitHub login")
    p.add_argument("--limit", type=int)
    p.add_argument("--dimension")
    a = p.parse_args(argv)
    rows = [json.loads(x) for x in a.inp.read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.dimension:
        rows = [r for r in rows if r["dimension"] == a.dimension]
    out = a.out or Path(f"data/checked-{a.reviewer}.jsonl")
    n = review(rows, load_rubrics(RUBRICS), a.reviewer, out, limit=a.limit)
    print(f"{n} rows checked this session -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
