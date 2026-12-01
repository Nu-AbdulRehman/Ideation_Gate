"""Challenge (D§5.3): each accepted, evidence-backed objection lowers its score by 0.5 (at most
1.0 per dimension) and its confidence by 0.1. Code applies this, never a model."""

from __future__ import annotations

from verdict.engine.numbers import ZERO, D
from verdict.engine.rules import VerdictConfig
from verdict.schemas import Dimension, DimensionScore, IgnoredObjection, Objection, VerdictInput


def apply_challenge(
    inp: VerdictInput, objections: list[Objection], cfg: VerdictConfig
) -> tuple[VerdictInput, list[str], list[IgnoredObjection]]:
    rule = cfg.challenge
    scores: dict[Dimension, DimensionScore] = inp.score_map()
    used = {d: ZERO for d in scores}
    seen: set[str] = set()
    applied: list[str] = []
    ignored: list[IgnoredObjection] = []

    for obj in objections:
        cur = scores[obj.dimension]
        if obj.objection_id in seen:
            ignored.append(
                IgnoredObjection(objection_id=obj.objection_id, reason="duplicate objection id")
            )
            continue
        seen.add(obj.objection_id)
        if cur.score is None:
            ignored.append(
                IgnoredObjection(
                    objection_id=obj.objection_id,
                    reason=f"{obj.dimension} abstained; nothing to lower",
                )
            )
            continue
        if used[obj.dimension] + rule.score_penalty > rule.max_penalty:
            ignored.append(
                IgnoredObjection(
                    objection_id=obj.objection_id,
                    reason=f"{obj.dimension} already lowered by the maximum {rule.max_penalty}",
                )
            )
            continue
        used[obj.dimension] += rule.score_penalty
        scores[obj.dimension] = cur.model_copy(
            update={
                "score": float(max(ZERO, D(cur.score) - rule.score_penalty)),
                "confidence": float(max(ZERO, D(cur.confidence) - rule.conf_penalty)),
            }
        )
        applied.append(obj.objection_id)

    return inp.with_scores(scores), applied, ignored
