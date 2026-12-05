"""Threshold edges (D§4 M11): exactly T_go, T_no, the floor and the confidence cut-off."""

import pytest

from tests.conftest import config_with, make_input
from verdict.engine import VerdictConfig, evaluate
from verdict.schemas import DIMENSIONS

ALL = dict.fromkeys(DIMENSIONS, 3.5)  # portfolio: 3.5 x 100 / 5 = 70.0


def test_score_exactly_t_go_is_go(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(ALL), cfg)
    assert v.score == 70.0 and v.verdict == "GO"


def test_score_69_9_is_pivot(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**ALL, "risk": 3.45}), cfg)  # 349.5 / 5
    assert v.score == 69.9 and v.verdict == "PIVOT"


def test_unrounded_score_just_below_t_go_is_pivot(cfg: VerdictConfig) -> None:
    # 69.99 shows as 70.0 but compares unrounded (decision record 0002).
    v = evaluate(make_input({**ALL, "risk": 3.495}), cfg)
    assert v.verdict == "PIVOT"


def test_score_exactly_t_no_is_pivot(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 2.5), conf=0.9), cfg)
    assert v.score == 50.0 and v.verdict == "PIVOT"


def test_score_49_9_is_no_go(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 2.5), "risk": 2.45}, conf=0.9), cfg)
    assert v.score == 49.9 and v.verdict == "NO-GO"


def test_floor_dim_exactly_1_5_is_no_breach(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 4.0), "demand_pain": 1.5}), cfg)
    assert v.score == 72.5 and v.verdict == "GO" and v.floor_breaches == []


def test_floor_breach_with_score_over_t_go_is_pivot(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 4.0), "demand_pain": 1.4}), cfg)
    assert v.score is not None and v.score >= 70
    assert v.verdict == "PIVOT"
    assert v.floor_breaches == ["demand_pain"] and v.weakest_dimension == "demand_pain"


def test_floor_breach_below_t_no_is_no_go(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 2.0), "risk": 1.0}, conf=0.9), cfg)
    assert v.verdict == "NO-GO"


def test_learning_below_floor_is_not_a_breach(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 4.5), "learning": 1.0}), cfg)
    assert v.verdict == "GO" and v.floor_breaches == []


def test_pivot_names_weakest_dimension(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**ALL, "differentiation": 2.0}), cfg)
    assert v.verdict == "PIVOT" and v.weakest_dimension == "differentiation"


# ---- confidence ----

HALF = {"cutoff": 0.5, "w_mean": 0.5, "w_sources": 0.5}


def test_confidence_exactly_cutoff_passes() -> None:
    # 0.5 x 0.4 + 0.5 x 3/5 = 0.5 exactly (the repo weights can't hit 0.5 exactly)
    cfg = config_with(confidence=HALF)
    v = evaluate(make_input(ALL, conf=0.4, n_sources=3), cfg)
    assert v.confidence == 0.5 and v.verdict == "GO"


def test_confidence_0_49_is_insufficient_evidence() -> None:
    cfg = config_with(confidence=HALF)
    v = evaluate(make_input(ALL, conf=0.38, n_sources=3), cfg)
    assert v.confidence == 0.49 and v.verdict == "INSUFFICIENT_EVIDENCE"
    assert v.missing is not None and "below 50 %" in v.missing
    assert v.stability is None and v.sensitivity.runs == 0


def test_confidence_formula(cfg: VerdictConfig) -> None:
    # 0.7 x 0.6 + 0.3 x min(1, 4/5) = 0.42 + 0.24
    assert evaluate(make_input(conf=0.6, n_sources=4), cfg).confidence == 0.66
    # sources above 5 are capped at 1
    assert evaluate(make_input(conf=0.6, n_sources=50), cfg).confidence == 0.72


def test_low_confidence_never_guesses(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 5.0), conf=0.1), cfg)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"
    assert v.what_would_make_go == [] and "more evidence" in (v.what_would_make_go_note or "")


# ---- abstentions ----


def test_abstention_counts_as_zero_and_is_reported(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 4.5), "learning": None}), cfg)
    assert v.abstained == ["learning"]
    assert v.score == 72.0  # 80 x 4.5 / 5
    assert v.confidence == 0.77  # 0.7 x (5 x 0.8 / 6) + 0.3


def test_abstention_on_floor_dim_is_a_breach(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 5.0), "risk": None}, conf=1.0), cfg)
    assert v.verdict == "PIVOT" and "risk" in v.floor_breaches


def test_many_abstentions_become_insufficient_evidence(cfg: VerdictConfig) -> None:
    abst = dict.fromkeys(["demand_pain", "competition", "differentiation", "risk"], None)
    v = evaluate(make_input(abst, conf=0.7), cfg)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"
    assert "demand_pain" in (v.missing or "")


@pytest.mark.parametrize("goal", ["startup", "portfolio", "course_project"])
def test_goal_selects_weights(cfg: VerdictConfig, goal: str) -> None:
    v = evaluate(make_input(goal=goal), cfg)
    assert v.weights == {d: float(w) for d, w in cfg.weights_for(goal).items()}  # type: ignore[arg-type]
    assert v.versions.profile_weights == f"w1:{goal}"
