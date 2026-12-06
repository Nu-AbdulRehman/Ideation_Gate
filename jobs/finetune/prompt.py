"""Scorer prompt format (G§6.1), shared by training and serving.

The M10 scorer must build its prompt exactly like `build_messages` here (M10 design §4), so
the model sees the format it was trained on. `services/scorer/src/scorer/prompt.py` is a copy
(the image can't import from jobs/); `services/scorer/tests/test_score.py` fails if they drift.

Raw example (one JSON object per line):
  {"idea_id", "dimension", "rubric_version",
   "idea": {"title", "summary"}, "features": {...},
   "evidence": [{"id", "source", "quote"}],
   "label": {"score": float|None, "confidence", "evidence_ids", "reason"},
   "label_source", "checked_by"}

Usage: python prompt.py data/smoke_raw.jsonl > data/smoke.jsonl
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

RUBRICS = Path(__file__).resolve().parents[2] / "rubrics"
DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")


def system_prompt(dimension: str, rubric_version: str, anchors: str = "") -> str:
    head = (
        f"Score the idea on {dimension} using rubric {rubric_version}. Reply with JSON only: "
        '{"score": 0-5 in steps of 0.5 or null to abstain, "confidence": 0-1, '
        '"evidence_ids": [ids from EVIDENCE], "reason": "one sentence"}. '
        "Cite only evidence ids shown below. If no evidence supports a score, abstain."
    )
    return f"{head}\n\n{anchors}" if anchors else head


def rubric_text(rubric: dict[str, Any]) -> str:
    """The anchors block that goes after the system prompt head: same text in training,
    labelling and serving. Worked examples are left out to keep the prompt short."""
    lines = [f"Direction: {rubric['direction']}", "Anchors:"]
    lines += [f"{lvl}: {rubric['anchors'][lvl]}" for lvl in sorted(rubric["anchors"], reverse=True)]
    if rubric.get("guidance"):
        lines.append("Guidance:")
        lines += [f"- {g}" for g in rubric["guidance"]]
    return "\n".join(lines)


def one_line(text: str) -> str:
    """Collapse all whitespace, so fetched text can't start a fake `[id]` evidence line."""
    return " ".join(str(text).split())


def user_prompt(
    idea: dict[str, Any], features: dict[str, Any], evidence: list[dict[str, Any]]
) -> str:
    feats = json.dumps(features, sort_keys=True) if features else "{}"
    ev = (
        "\n".join(
            f"[{one_line(e['id'])}] ({one_line(e['source'])}) {one_line(e['quote'])}"
            for e in evidence
        )
        or "(none)"
    )
    idea_line = f"{one_line(idea['title'])}: {one_line(idea['summary'])}"
    return f"IDEA: {idea_line}\nFEATURES: {feats}\nEVIDENCE:\n{ev}"


def answer(label: dict[str, Any]) -> str:
    out = {
        "score": label["score"],
        "confidence": label["confidence"],
        "evidence_ids": label["evidence_ids"],
        "reason": label["reason"],
    }
    return json.dumps(out, ensure_ascii=False)


def build_messages(ex: dict[str, Any], anchors: str = "") -> list[dict[str, str]]:
    """Prompt messages for one example; the assistant turn is added only when labelled."""
    if ex["dimension"] not in DIMENSIONS:
        raise ValueError(f"unknown dimension {ex['dimension']!r}")
    msgs = [
        {
            "role": "system",
            "content": system_prompt(ex["dimension"], ex["rubric_version"], anchors),
        },
        {
            "role": "user",
            "content": user_prompt(ex["idea"], ex.get("features", {}), ex["evidence"]),
        },
    ]
    if "label" in ex:
        lab = ex["label"]
        ids = {e["id"] for e in ex["evidence"]}
        if not set(lab["evidence_ids"]) <= ids:
            raise ValueError(f"{ex['idea_id']}: label cites ids not in its evidence")
        if lab["score"] is not None and not lab["evidence_ids"]:
            raise ValueError(f"{ex['idea_id']}: a score needs evidence ids (else abstain)")
        msgs.append({"role": "assistant", "content": answer(lab)})
    return msgs


def anchors_for(rubric_version: str, folder: Path = RUBRICS) -> str:
    """Anchors text for `<dimension>@v<N>` from rubrics/, or "" when no such file exists
    (the smoke@v0 rows predate the rubrics)."""
    path = folder / f"{rubric_version}.yaml"
    if not path.is_file():
        return ""
    import yaml

    return rubric_text(yaml.safe_load(path.read_text(encoding="utf-8")))


def to_chat_row(ex: dict[str, Any]) -> dict[str, Any]:
    """One raw labelled example -> one training row, with its rubric's anchors. `label_source`
    and `checked_by` ride along so train.py can refuse hand-checked (test-set) rows
    (CLAUDE.md §1.13)."""
    return {
        "idea_id": ex["idea_id"],
        "label_source": ex.get("label_source"),
        "checked_by": ex.get("checked_by"),
        "messages": build_messages(ex, anchors=anchors_for(ex["rubric_version"])),
    }


def main(path: str) -> None:
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                print(json.dumps(to_chat_row(json.loads(line)), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
