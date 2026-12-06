"""Validate a model answer against the schema and the evidence set (CLAUDE.md §1.4)."""

from __future__ import annotations

import json
import math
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


def _finite(x: Any, name: str) -> float:
    try:
        value = float(x)
    except OverflowError as exc:
        raise BadAnswer(f"{name} is out of range") from exc
    if not math.isfinite(value):
        raise BadAnswer(f"{name} is not a finite number")
    return value


def check(raw: str, evidence_ids: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Parse and repair one answer. Returns (label, fixes). Raises BadAnswer if unusable."""
    def _no_constant(name: str) -> Any:
        raise BadAnswer(f"{name} is not allowed in the answer")

    try:
        data = json.loads(raw, parse_constant=_no_constant)
    except json.JSONDecodeError as exc:
        raise BadAnswer(f"not valid JSON ({exc.msg})") from exc
    except RecursionError as exc:  # [[[...]]] a thousand levels deep
        raise BadAnswer("answer is nested too deeply") from exc
    if not isinstance(data, dict):
        raise BadAnswer("answer is not a JSON object")
    fixes: list[str] = []
    allowed = set(evidence_ids)
    raw_ids = data.get("evidence_ids")
    if raw_ids is None:
        raw_ids = []
    if not isinstance(raw_ids, list) or not all(isinstance(i, str) for i in raw_ids):
        raise BadAnswer("evidence_ids must be a list of strings")
    ids = list(dict.fromkeys(raw_ids))
    kept = [i for i in ids if i in allowed]
    if len(kept) != len(ids):
        fixes.append("dropped_unknown_ids")
    score = data.get("score")
    if score is not None:
        if isinstance(score, bool) or not isinstance(score, int | float):
            raise BadAnswer(f"score is not a number: {str(score)[:60]!r}")
        value = _finite(score, "score")
        rounded = min(5.0, max(0.0, round(value * 2) / 2))
        if rounded != score:
            fixes.append("rounded_score")
        score = rounded
    if score is not None and not kept:
        fixes.append("score_without_ids_to_abstain")
        score = None
    conf = data.get("confidence")
    if isinstance(conf, bool) or not isinstance(conf, int | float):
        raise BadAnswer(f"confidence is not a number: {str(conf)[:60]!r}")
    conf = _finite(conf, "confidence")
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
