"""The scorer prompt, identical to the training format (M10 design §4, G§6.1).

This is a copy of `jobs/finetune/prompt.py` (build_messages, rubric_text); a snapshot test
fails if the two drift, because the model must see exactly the text it was trained on.
"""

from __future__ import annotations

import json
from typing import Any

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


def build_messages(ex: dict[str, Any], anchors: str = "") -> list[dict[str, str]]:
    if ex["dimension"] not in DIMENSIONS:
        raise ValueError(f"unknown dimension {ex['dimension']!r}")
    return [
        {
            "role": "system",
            "content": system_prompt(ex["dimension"], ex["rubric_version"], anchors),
        },
        {
            "role": "user",
            "content": user_prompt(ex["idea"], ex.get("features", {}), ex["evidence"]),
        },
    ]
