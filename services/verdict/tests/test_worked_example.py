"""D§5.4 worked example, end to end."""

from decimal import Decimal

from tests.conftest import worked_input
from verdict.engine import VerdictConfig, evaluate
from verdict.engine.scoring import score_values, weighted_score
from verdict.engine.sensitivity import perturbed_weights


def test_step1_weighted_sum_is_70_5_go(cfg: VerdictConfig) -> None:
    v = evaluate(worked_input(), cfg)
    assert v.score == 70.5
    assert v.verdict == "GO"
    assert v.floor_breaches == []


def test_step2_feasibility_weight_25_to_20_flips_to_pivot_borderline(cfg: VerdictConfig) -> None:
    v = evaluate(worked_input(), cfg)
    assert v.verdict == "GO" and v.stability == "BORDERLINE"  # card says "GO, BORDERLINE"
    flip = next(f for f in v.sensitivity.flips if f.change == "feasibility weight 25 -> 20")
    assert flip.score == 69.9 and flip.verdict == "PIVOT"
    assert v.sensitivity.runs == 14 and v.sensitivity.flipped == len(v.sensitivity.flips) >= 1


def test_step2_exact_value(cfg: VerdictConfig) -> None:
    inp = worked_input()
    w = perturbed_weights(cfg.weights_for("portfolio"), "feasibility", Decimal("0.8"))
    s = weighted_score(score_values(inp.score_map()), w)
    assert round(s, 2) == Decimal("69.87")


def test_step3_competition_to_3_is_stable_go_73_5(cfg: VerdictConfig) -> None:
    v = evaluate(worked_input(), cfg)
    best = v.what_would_make_go[0]
    assert best.change == "raise competition from 2.0 to 3.0"
    assert best.new_score == 73.5 and best.new_verdict == "GO" and best.stable

    inp = worked_input()
    raised = inp.with_scores(
        {"competition": inp.score_map()["competition"].model_copy(update={"score": 3.0})}
    )
    v2 = evaluate(raised, cfg)
    assert v2.score == 73.5 and v2.verdict == "GO" and v2.stability == "STABLE"
    w = perturbed_weights(cfg.weights_for("portfolio"), "feasibility", Decimal("0.8"))
    s = weighted_score(score_values(raised.score_map()), w)
    assert round(s, 1) == Decimal("73.1")  # "about 73.1" under the same weight change


def test_weakest_dimension_is_competition(cfg: VerdictConfig) -> None:
    assert evaluate(worked_input(), cfg).weakest_dimension == "competition"
