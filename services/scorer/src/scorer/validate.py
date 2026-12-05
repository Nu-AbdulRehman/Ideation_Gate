"""Validate a model answer against the schema and the evidence set (CLAUDE.md §1.4)."""

from __future__ import annotations

import json
from typing import Any


class BadAnswer(ValueError):
    """The answer can't be used as a score; the message goes back to the model on the retry."""


def schema(evidence_ids: list[str]) -> dict[str, Any]:
    """JSON schema passed to Ollama as `format`; ids are limited to the evidence given."""
    return {
        "type": "object",
        "properties": {
            "score": {"type": ["number", "null"], "minimum": 0, "maximum": 5},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "evidence_ids": {"type": "array", "items": {"type": "string", "enum": evidence_ids}},
            "reason": {"type": "string"},
        },
        "required": ["score", "confidence", "evidence_ids", "reason"],
    }


def check(raw: str, evidence_ids: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Parse and repair one answer. Returns (label, fixes). Raises BadAnswer if unusable."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BadAnswer(f"not valid JSON ({exc.msg})") from exc
    if not isinstance(data, dict):
        raise BadAnswer("answer is not a JSON object")
    fixes: list[str] = []
    allowed = set(evidence_ids)
    ids = [i for i in dict.fromkeys(data.get("evidence_ids") or []) if isinstance(i, str)]
    kept = [i for i in ids if i in allowed]
    if len(kept) != len(ids):
        fixes.append("dropped_unknown_ids")
    score = data.get("score")
    if score is not None:
        if isinstance(score, bool) or not isinstance(score, int | float):
            raise BadAnswer(f"score is not a number: {score!r}")
        rounded = min(5.0, max(0.0, round(float(score) * 2) / 2))
        if rounded != score:
            fixes.append("rounded_score")
        score = rounded
    if score is not None and not kept:
        fixes.append("score_without_ids_to_abstain")
        score = None
    conf = data.get("confidence")
    if isinstance(conf, bool) or not isinstance(conf, int | float):
        raise BadAnswer(f"confidence is not a number: {conf!r}")
    reason = " ".join(str(data.get("reason") or "").split())
    if not reason:
        raise BadAnswer("empty reason")
    label = {
        "score": score,
        "confidence": 0.0 if score is None else round(min(1.0, max(0.0, float(conf))), 2),
        "evidence_ids": kept if score is not None else [],
        "reason": reason[:300],
    }
    return label, fixes
