"""Weighted score, confidence and the GO / PIVOT / NO-GO decision (D§5.3, Figure 4)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from verdict.engine.numbers import ZERO, D
from verdict.engine.rules import VerdictConfig
from verdict.schemas import DIMENSIONS, Dimension, DimensionScore, VerdictLabel

Weights = Mapping[Dimension, Decimal]
Values = Mapping[Dimension, Decimal]


def score_values(scores: Mapping[Dimension, DimensionScore]) -> dict[Dimension, Decimal]:
    """An abstained dimension (score null) counts as 0 (decision record 0002, ASSUMED)."""
    out: dict[Dimension, Decimal] = {}
    for d in DIMENSIONS:
        v = scores[d].score
        out[d] = ZERO if v is None else D(v)
    return out


def abstained(scores: Mapping[Dimension, DimensionScore]) -> list[Dimension]:
    return [d for d in DIMENSIONS if scores[d].score is None]


def weighted_score(values: Values, weights: Weights) -> Decimal:
    """Sum of weight x score over 5: weights sum to 100 and scores are 0-5, so 0-100."""
    return sum((weights[d] * values[d] for d in DIMENSIONS), ZERO) / Decimal(5)


def overall_confidence(
    scores: Mapping[Dimension, DimensionScore], n_sources: int, cfg: VerdictConfig
) -> Decimal:
    """0.7 x mean confidence + 0.3 x min(1, sources / 5). An abstention has confidence 0."""
    c = cfg.confidence
    confs = [ZERO if scores[d].score is None else D(scores[d].confidence) for d in DIMENSIONS]
    mean = sum(confs, ZERO) / Decimal(len(confs))
    coverage = min(Decimal(1), Decimal(n_sources) / Decimal(c.sources_full))
    return c.w_mean * mean + c.w_sources * coverage


def floor_breaches(values: Values, cfg: VerdictConfig) -> list[Dimension]:
    t = cfg.thresholds
    return [d for d in DIMENSIONS if d in t.floor_dims and values[d] < t.floor]


def weakest_dimension(values: Values, weights: Weights, cfg: VerdictConfig) -> Dimension:
    """A breached floor dimension if any (lowest score); else the floor dimension contributing
    the fewest weighted points. Ties go to the earlier dimension in the fixed order."""
    breaches = floor_breaches(values, cfg)
    if breaches:
        return min(breaches, key=lambda d: (values[d], DIMENSIONS.index(d)))
    dims = [d for d in DIMENSIONS if d in cfg.thresholds.floor_dims] or list(DIMENSIONS)
    return min(dims, key=lambda d: (weights[d] * values[d], DIMENSIONS.index(d)))


@dataclass(frozen=True)
class Classification:
    verdict: VerdictLabel
    score: Decimal
    breaches: list[Dimension]
    weakest: Dimension


def classify(values: Values, weights: Weights, cfg: VerdictConfig) -> Classification:
    """Figure 4 after the gates and the confidence check. Compares the unrounded score."""
    t = cfg.thresholds
    score = weighted_score(values, weights)
    breaches = floor_breaches(values, cfg)
    verdict: VerdictLabel
    if score >= t.T_go and not breaches:
        verdict = "GO"
    elif score >= t.T_no:
        verdict = "PIVOT"  # includes score >= T_go with a floor breach
    else:
        verdict = "NO-GO"
    return Classification(verdict, score, breaches, weakest_dimension(values, weights, cfg))
