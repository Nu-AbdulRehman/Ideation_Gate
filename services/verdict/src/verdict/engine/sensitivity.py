"""Sensitivity check (D§5.3): each weight +/-20 % and the least confident score +/-1.

A changed score can also change a gate (the duplicate gate reads differentiation), so the
score runs go through the gates again; a weight change can't touch a gate."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from verdict.engine.gates import check_gates, first_failure
from verdict.engine.numbers import ZERO, clamp, fmt, fmt_score
from verdict.engine.rules import VerdictConfig
from verdict.engine.scoring import Values, Weights, classify
from verdict.schemas import DIMENSIONS, Dimension, DimensionScore, VerdictInput, VerdictLabel


def perturbed_weights(
    weights: Weights, dim: Dimension, factor: Decimal
) -> dict[Dimension, Decimal]:
    """Scale one weight; share the difference among the others in proportion (sum stays 100)."""
    others = sum((w for d, w in weights.items() if d != dim), ZERO)
    if others == 0:
        return dict(weights)  # a single 100 weight has nobody to share with
    new = weights[dim] * factor
    delta = new - weights[dim]
    return {d: new if d == dim else w - delta * w / others for d, w in weights.items()}


def least_confident(scores: Mapping[Dimension, DimensionScore]) -> Dimension | None:
    scored = [d for d in DIMENSIONS if scores[d].score is not None]
    if not scored:
        return None
    return min(scored, key=lambda d: (scores[d].confidence, DIMENSIONS.index(d)))


@dataclass(frozen=True)
class Run:
    change: str
    verdict: VerdictLabel
    score: Decimal | None  # None when the run fails a gate: a gate-failed idea is not scored


def sensitivity_runs(
    inp: VerdictInput,
    values: Values,
    weights: Weights,
    cfg: VerdictConfig,
) -> list[Run]:
    s = cfg.sensitivity
    scores = inp.score_map()
    runs: list[Run] = []
    for d in DIMENSIONS:
        for factor in (1 + s.weight_delta, 1 - s.weight_delta):
            w2 = perturbed_weights(weights, d, factor)
            c = classify(values, w2, cfg)
            runs.append(Run(f"{d} weight {fmt(weights[d])} -> {fmt(w2[d])}", c.verdict, c.score))
    lc = least_confident(scores)
    if lc is not None:
        for sign in (1, -1):
            moved = clamp(values[lc] + sign * s.score_delta)
            v2 = {**values, lc: moved}
            c = classify(v2, weights, cfg)
            changed = inp.with_scores({lc: scores[lc].model_copy(update={"score": float(moved)})})
            failed = first_failure(check_gates(changed, cfg))
            label = failed.verdict_on_fail if failed is not None else c.verdict
            note = f", {failed.name} gate fails" if failed is not None else ""
            runs.append(
                Run(
                    f"{lc} score {fmt_score(values[lc])} -> {fmt_score(moved)} "
                    f"(least confident{note})",
                    label,
                    None if failed is not None else c.score,
                )
            )
    return runs
