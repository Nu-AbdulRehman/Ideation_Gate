"""Hand-check labels in a spreadsheet instead of the terminal (same rules as review_cli.py).

  pip install openpyxl
  python check_sheet.py make --in data/labelled.jsonl --out check-sheet.xlsx \
      --reviewer <github-login> --n 30 --from-row 200
  ... open the file, fill the yellow columns, save ...
  python check_sheet.py read --in data/labelled.jsonl --sheet check-sheet.xlsx \
      --reviewer <github-login>            # writes data/checked-<github-login>.jsonl

`make` picks `--n` rows spread over the six dimensions and over the draft scores, from the
rows at or after `--from-row`, so two reviewers who start from opposite ends of the file
never check the same idea (the other member's review_cli run starts at row 0). Each row
carries the rubric anchors, the idea, the features, the evidence and the draft. The yellow
columns are yours: Decision = accept (keep the draft) or edit; the other four columns only
matter on edit, and an empty one keeps the draft value. `read` applies the rules of
review_cli.edit: a score must be 0 to 5 in half steps or "abstain", ids must be this row's own
evidence, a score needs ids, confidence is 0 to 1. A row that breaks a rule is listed and not
written; nothing is written for a row with an empty Decision. Output rows have the same
shape as review_cli's (`checked_by`, `draft_label`, `corrected`), so split.py takes them as is.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

from label_with_ollama import RUBRICS, done_keys, load_rubrics
from review_cli import parse_score

FIELDS = ["#", "idea_id", "dimension", "idea", "features", "evidence", "anchors",
          "draft score", "draft confidence", "draft ids", "draft reason"]
FILL = ["Decision", "Score", "Evidence ids", "Reason", "Confidence"]


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pick(rows: list[dict[str, Any]], n: int, start: int, seed: int = 7) -> list[dict[str, Any]]:
    """n rows from rows[start:], round-robin over dimensions, mixing draft scores and
    abstentions inside each dimension (a fixed seed, so the same call gives the same rows)."""
    rng = random.Random(seed)
    pool = rows[start:]
    by_dim: dict[str, list[dict[str, Any]]] = {}
    for r in pool:
        by_dim.setdefault(r["dimension"], []).append(r)
    for rs in by_dim.values():
        rng.shuffle(rs)
        rs.sort(key=lambda r: str(r["label"]["score"]))  # then take every k-th: a spread of scores
    out: list[dict[str, Any]] = []
    dims = sorted(by_dim)
    want = {d: n // len(dims) + (1 if i < n % len(dims) else 0) for i, d in enumerate(dims)}
    for d in dims:
        rs = by_dim[d]
        k = want[d]
        step = max(1, len(rs) // k) if k else 1
        out += rs[::step][:k]
    return out[:n]


def anchors_text(rubric: dict[str, Any]) -> str:
    return "\n".join(f"{lvl}: {rubric['anchors'][lvl]}"
                     for lvl in sorted(rubric["anchors"], reverse=True))


def text_cell(value: Any) -> Any:
    """A string that starts with = + - @ would be stored as a formula, and evidence is fetched
    web text (CLAUDE.md §1.6): prefix an apostrophe-free guard so it stays plain text."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "\u2060" + value  # a zero-width word joiner in front: text, not a formula
    return value


def make(rows: list[dict[str, Any]], out: Path, n: int, start: int,
         rubrics: dict[str, dict[str, Any]], skip: set[tuple[str, str]]) -> int:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    chosen = pick([r for r in rows if (r["idea_id"], r["dimension"]) not in skip], n, start)
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Check"
    ws.append(FIELDS + FILL)
    yellow = PatternFill("solid", fgColor="FFF2CC")
    for c in ws[1]:
        c.font = Font(bold=True)
    for c in ws[1][len(FIELDS):]:
        c.fill = yellow
    for i, r in enumerate(chosen, 1):
        lab = r["label"]
        ev = "\n".join(f"[{e['id']}] ({e['source']}) {e['quote']}" for e in r["evidence"])
        ws.append([text_cell(v) for v in [
            i, r["idea_id"], r["dimension"], f"{r['idea']['title']}: {r['idea']['summary']}",
            json.dumps(r.get("features", {}), sort_keys=True), ev,
            anchors_text(rubrics[r["rubric_version"]]),
            "abstain" if lab["score"] is None else lab["score"], lab["confidence"],
            ",".join(lab["evidence_ids"]), lab["reason"], None, None, None, None, None]])
    widths = [4, 20, 14, 40, 30, 80, 60, 9, 9, 28, 40, 11, 9, 28, 40, 11]
    for col, w in zip("ABCDEFGHIJKLMNOP", widths, strict=True):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if c.column > len(FIELDS):
                c.fill = yellow
        ws.row_dimensions[row[0].row].height = 230
    dv = DataValidation(type="list", formula1='"accept,edit"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(f"L2:L{len(chosen) + 1}")
    ws.freeze_panes = "D2"
    how = wb.create_sheet("How")
    for line in [
        "For each row: read the idea, the evidence and the anchors, then look at the draft.",
        "Draft is right -> Decision = accept (leave the rest empty).",
        "Draft is wrong -> Decision = edit, then fill only what you change:",
        "  Score: 0 to 5 in steps of 0.5, or the word abstain (no score).",
        "  Evidence ids: comma-separated ids from THIS row's evidence, or - for none.",
        "  A score needs at least one id; abstain needs none.",
        "  Reason: one sentence. Confidence: 0 to 1.",
        "Judge from the evidence shown, not from what you know about the idea (CLAUDE.md 1.13).",
        "Save, then run: python check_sheet.py read --in data/labelled.jsonl --sheet <file> "
        "--reviewer <your github login>",
    ]:
        how.append([line])
    how.column_dimensions["A"].width = 120
    wb.save(out)
    return len(chosen)


def apply_sheet(rows: list[dict[str, Any]], sheet_rows: list[dict[str, Any]],
                reviewer: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Turn the filled sheet rows into checked records. Returns (records, problems)."""
    index = {(r["idea_id"], r["dimension"]): r for r in rows}
    records: list[dict[str, Any]] = []
    problems: list[str] = []
    for sr in sheet_rows:
        key = (str(sr["idea_id"]), str(sr["dimension"]))
        decision = str(sr.get("Decision") or "").strip().lower()
        if not decision:
            continue
        row = index.get(key)
        if row is None:
            problems.append(f"{key[0]}: not in the labelled file")
            continue
        try:
            label = (dict(row["label"]) if decision == "accept"
                     else edited(row, sr) if decision == "edit"
                     else fail(f"Decision must be accept or edit, got {decision!r}"))
        except ValueError as exc:
            problems.append(f"#{sr.get('#')} {key[0]}: {exc}")
            continue
        records.append({**row, "label": label, "draft_label": row["label"],
                        "checked_by": reviewer, "corrected": label != row["label"]})
    return records, problems


def fail(msg: str) -> dict[str, Any]:
    raise ValueError(msg)


def blank(v: Any) -> bool:
    return v is None or str(v).strip() == ""


def edited(row: dict[str, Any], sr: dict[str, Any]) -> dict[str, Any]:
    lab = dict(row["label"])
    allowed = [e["id"] for e in row["evidence"]]
    score = lab["score"] if blank(sr.get("Score")) else parse_score(str(sr["Score"]))
    if blank(sr.get("Evidence ids")):
        ids = lab["evidence_ids"]
    elif str(sr["Evidence ids"]).strip() == "-":
        ids = []
    else:
        ids = [x.strip() for x in str(sr["Evidence ids"]).split(",") if x.strip()]
    bad = [x for x in ids if x not in allowed]
    if bad:
        raise ValueError(f"not in this row's evidence: {bad}")
    if score is not None and not ids:
        raise ValueError("a score needs evidence ids; use abstain for no score")
    conf = lab["confidence"] if blank(sr.get("Confidence")) else float(sr["Confidence"])
    if not 0 <= conf <= 1:
        raise ValueError("confidence must be 0 to 1")
    reason = " ".join(str(sr["Reason"]).split()) if not blank(sr.get("Reason")) else lab["reason"]
    return {"score": score, "confidence": conf, "evidence_ids": ids if score is not None else [],
            "reason": reason}


def read_sheet(path: Path) -> list[dict[str, Any]]:
    from openpyxl import load_workbook

    ws = load_workbook(path, data_only=True)["Check"]
    head = [c.value for c in ws[1]]
    return [dict(zip(head, [c.value for c in row], strict=True))
            for row in ws.iter_rows(min_row=2) if row[1].value]


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="check_sheet")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    r = sub.add_parser("read")
    for s in (m, r):
        s.add_argument("--in", dest="inp", type=Path, required=True)
        s.add_argument("--reviewer", required=True, help="your GitHub login")
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--n", type=int, default=30)
    m.add_argument("--from-row", type=int, default=200)
    r.add_argument("--sheet", type=Path, required=True)
    r.add_argument("--out", type=Path, help="default: data/checked-<reviewer>.jsonl")
    a = p.parse_args(argv)
    rows = read_rows(a.inp)
    if a.cmd == "make":
        out_jsonl = Path(f"data/checked-{a.reviewer}.jsonl")
        skip = done_keys(out_jsonl) if out_jsonl.exists() else set()
        n = make(rows, a.out, a.n, a.from_row, load_rubrics(RUBRICS), skip)
        print(f"{n} rows -> {a.out}")
        return 0
    out = a.out or Path(f"data/checked-{a.reviewer}.jsonl")
    records, problems = apply_sheet(rows, read_sheet(a.sheet), a.reviewer)
    done = done_keys(out) if out.exists() else set()
    fresh = [x for x in records if (x["idea_id"], x["dimension"]) not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as f:
        for x in fresh:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(f"{len(fresh)} rows written to {out} ({len(records) - len(fresh)} already there)")
    for pr in problems:
        print(f"  ! not written: {pr}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
