"""Pure verdict engine: stdlib, pydantic and yaml only.

No model client, no network (CLAUDE.md §1.3).
"""

from __future__ import annotations

from verdict.engine.challenge import apply_challenge
from verdict.engine.core import Core, evaluate_core
from verdict.engine.gates import GATE_ORDER
from verdict.engine.numbers import round_to
from verdict.engine.rules import ConfigError, VerdictConfig, load_config, parse_config
from verdict.engine.scoring import abstained
from verdict.engine.whatif import what_would_make_go
from verdict.schemas import (
    ChallengeResult,
    Flip,
    Gates,
    GateStatus,
    Objection,
    RaisedScore,
    Sensitivity,
    Thresholds,
    Verdict,
    VerdictInput,
    Versions,
    WhatIfOption,
)


def evaluate(inp: VerdictInput, cfg: VerdictConfig) -> Verdict:
    core = evaluate_core(inp, cfg)
    options, note = what_would_make_go(inp, cfg, core)
    c = core.classification
    t = cfg.thresholds
    status: dict[str, GateStatus] = {g.name: ("pass" if g.passed else "fail") for g in core.gates}
    return Verdict(
        idea_id=inp.idea_id,
        version=inp.version,
        run_id=inp.run_id,
        verdict=core.verdict,
        stability=core.stability,
        score=round_to(c.score, 1) if c is not None else None,
        confidence=round_to(core.confidence, 2),
        gates=Gates(
            evidence=status["evidence"],
            feasibility=status["feasibility"],
            risk=status["risk"],
            duplicate=status["duplicate"],
        ),
        gate_details={g.name: g.detail for g in core.gates},
        missing=core.missing,
        weights={d: float(w) for d, w in core.weights.items()},
        thresholds=Thresholds(T_go=float(t.T_go), T_no=float(t.T_no), floor=float(t.floor)),
        scores=list(inp.scores),
        abstained=abstained(inp.score_map()),
        weakest_dimension=c.weakest if c is not None else None,
        floor_breaches=list(c.breaches) if c is not None else [],
        what_would_make_go=[
            WhatIfOption(
                change=o.text,
                changes=[
                    RaisedScore(dimension=d, from_score=float(a), to_score=float(b))
                    for d, a, b in o.raises
                ],
                total_raise=float(o.total_raise),
                new_score=round_to(o.score, 1),
                new_verdict="GO",
                stable=True,
            )
            for o in options
        ],
        what_would_make_go_note=note,
        sensitivity=Sensitivity(
            runs=len(core.runs),
            flipped=len(core.flips),
            flips=[
                Flip(
                    change=r.change,
                    score=None if r.score is None else round_to(r.score, 1),
                    verdict=r.verdict,
                )
                for r in core.flips
            ],
        ),
        versions=Versions(
            engine=cfg.engine_version,
            rubrics=inp.rubrics_version,
            profile_weights=f"{cfg.weights_version}:{inp.profile.goal}",
        ),
    )


def challenge(
    inp: VerdictInput, objections: list[Objection], cfg: VerdictConfig
) -> ChallengeResult:
    new_inp, applied, ignored = apply_challenge(inp, objections, cfg)
    return ChallengeResult(verdict=evaluate(new_inp, cfg), applied=applied, ignored=ignored)


__all__ = [
    "GATE_ORDER",
    "ConfigError",
    "Core",
    "VerdictConfig",
    "challenge",
    "evaluate",
    "evaluate_core",
    "load_config",
    "parse_config",
]
