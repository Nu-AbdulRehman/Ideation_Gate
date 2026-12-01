"""One pass of Figure 4: gates -> weighted score -> confidence -> decision -> sensitivity."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from verdict.engine.gates import GateResult, check_gates, first_failure
from verdict.engine.numbers import fmt
from verdict.engine.rules import VerdictConfig
from verdict.engine.scoring import (
    Classification,
    abstained,
    classify,
    overall_confidence,
    score_values,
)
from verdict.engine.sensitivity import Run, sensitivity_runs
from verdict.schemas import Dimension, Stability, VerdictInput, VerdictLabel


@dataclass(frozen=True)
class Core:
    verdict: VerdictLabel
    stability: Stability | None
    confidence: Decimal
    gates: list[GateResult]
    failed_gate: GateResult | None
    low_confidence: bool
    classification: Classification | None  # None when a gate failed (the idea is not scored)
    weights: dict[Dimension, Decimal]
    runs: list[Run]
    flips: list[Run]
    missing: str | None

    @property
    def stable_go(self) -> bool:
        return self.verdict == "GO" and self.stability == "STABLE"


def evaluate_core(inp: VerdictInput, cfg: VerdictConfig) -> Core:
    scores = inp.score_map()
    gates = check_gates(inp, cfg)
    failed = first_failure(gates)
    confidence = overall_confidence(scores, inp.features.n_sources, cfg)
    weights = cfg.weights_for(inp.profile.goal)

    if failed is not None:
        missing = failed.detail if failed.verdict_on_fail == "INSUFFICIENT_EVIDENCE" else None
        return Core(
            failed.verdict_on_fail,
            None,
            confidence,
            gates,
            failed,
            False,
            None,
            weights,
            [],
            [],
            missing,
        )

    values = score_values(scores)
    c = classify(values, weights, cfg)

    if confidence < cfg.confidence.cutoff:
        skipped = abstained(scores)
        cut = fmt(cfg.confidence.cutoff * 100)
        missing = f"overall confidence {fmt(confidence * 100)} % is below {cut} %"
        if skipped:
            missing += f"; no evidence-backed score for: {', '.join(skipped)}"
        return Core(
            "INSUFFICIENT_EVIDENCE",
            None,
            confidence,
            gates,
            None,
            True,
            c,
            weights,
            [],
            [],
            missing,
        )

    runs = sensitivity_runs(scores, values, weights, cfg)
    flips = [r for r in runs if r.verdict != c.verdict]
    stability: Stability = "BORDERLINE" if flips else "STABLE"
    return Core(c.verdict, stability, confidence, gates, None, False, c, weights, runs, flips, None)
