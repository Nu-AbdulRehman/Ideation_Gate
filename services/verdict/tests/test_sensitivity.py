from decimal import Decimal
from itertools import pairwise

import pytest

from tests.conftest import make_input, worked_input
from verdict.engine import VerdictConfig, evaluate
from verdict.engine.scoring import score_values
from verdict.engine.sensitivity import least_confident, perturbed_weights, sensitivity_runs
from verdict.schemas import DIMENSIONS


@pytest.mark.parametrize("goal", ["startup", "portfolio", "course_project"])
@pytest.mark.parametrize("dim", DIMENSIONS)
@pytest.mark.parametrize("factor", [Decimal("1.2"), Decimal("0.8")])
def test_perturbed_weights_still_sum_to_100(
    cfg: VerdictConfig, goal: str, dim: str, factor: Decimal
) -> None:
    base = cfg.weights_for(goal)  # type: ignore[arg-type]
    w = perturbed_weights(base, dim, factor)  # type: ignore[arg-type]
    assert abs(sum(w.values()) - 100) < Decimal("1e-20")
    assert w[dim] == base[dim] * factor  # type: ignore[index]
    # the others move in proportion: their ratios are unchanged
    others = [d for d in DIMENSIONS if d != dim]
    for a, b in pairwise(others):
        assert abs(w[a] * base[b] - w[b] * base[a]) < Decimal("1e-20")  # type: ignore[index]


def test_single_weight_of_100_is_left_alone() -> None:
    w = {d: Decimal(0) for d in DIMENSIONS} | {"feasibility": Decimal(100)}
    assert perturbed_weights(w, "feasibility", Decimal("1.2")) == w  # type: ignore[arg-type]


def test_always_14_runs(cfg: VerdictConfig) -> None:
    inp = worked_input()
    runs = sensitivity_runs(inp, score_values(inp.score_map()), cfg.weights_for("portfolio"), cfg)
    assert len(runs) == 14
    assert sum("weight" in r.change for r in runs) == 12
    assert sum("least confident" in r.change for r in runs) == 2


def test_far_from_thresholds_is_stable(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 4.5)), cfg)
    assert v.verdict == "GO" and v.stability == "STABLE" and v.sensitivity.flipped == 0
    assert v.what_would_make_go == [] and v.what_would_make_go_note == "already a stable GO"


def test_least_confident_score_move_can_flip(cfg: VerdictConfig) -> None:
    # 72.5, weights robust, but demand_pain (least confident) at 2.0 -> 1.0 breaches the floor
    v = evaluate(
        make_input(
            {**dict.fromkeys(DIMENSIONS, 4.0), "demand_pain": 2.0, "learning": 4.5},
            conf={**dict.fromkeys(DIMENSIONS, 0.9), "demand_pain": 0.5},
        ),
        cfg,
    )
    changes = [f.change for f in v.sensitivity.flips]
    assert "demand_pain score 2.0 -> 1.0 (least confident)" in changes
    assert v.stability == "BORDERLINE"


def test_score_move_is_clamped_to_0_5(cfg: VerdictConfig) -> None:
    inp = make_input({"learning": 4.5}, conf={**dict.fromkeys(DIMENSIONS, 0.9), "learning": 0.2})
    runs = sensitivity_runs(inp, score_values(inp.score_map()), cfg.weights_for("portfolio"), cfg)
    assert "learning score 4.5 -> 5.0 (least confident)" in [r.change for r in runs]


def test_least_confident_skips_abstained_and_breaks_ties_by_order() -> None:
    inp = make_input({"demand_pain": None}, conf=0.5)
    assert least_confident(inp.score_map()) == "competition"


DUP = {
    "product_name": "Rival",
    "card_id": "card_00000000aa",
    "similarity": 0.9,
    "same_customer": True,
}


def test_score_run_that_fails_the_duplicate_gate_counts_as_a_flip(cfg: VerdictConfig) -> None:
    # Review of #2: differentiation 3.0 passes the duplicate gate, 2.0 fails it. When it is the
    # least confident score, the -1 run must report NO-GO, so the card can't say GO STABLE.
    conf = {**dict.fromkeys(DIMENSIONS, 0.9), "differentiation": 0.6}
    high = {
        "demand_pain": 5.0,
        "competition": 5.0,
        "feasibility": 5.0,
        "risk": 5.0,
        "learning": 5.0,
        "differentiation": 3.0,
    }
    v = evaluate(make_input(high, conf=conf, duplicate_candidate=DUP), cfg)
    assert v.gates.duplicate == "pass" and v.verdict == "GO"
    down = [f for f in v.sensitivity.flips if "differentiation score 3.0 -> 2.0" in f.change]
    assert down and down[0].verdict == "NO-GO" and "duplicate gate fails" in down[0].change
    assert down[0].score is None  # a gate-failed run has no score, like a gate-failed verdict
    assert v.stability == "BORDERLINE"


def test_score_run_that_keeps_the_gate_has_no_gate_note(cfg: VerdictConfig) -> None:
    conf = {**dict.fromkeys(DIMENSIONS, 0.9), "differentiation": 0.6}
    inp = make_input({"differentiation": 4.0}, conf=conf, duplicate_candidate=DUP)
    runs = sensitivity_runs(inp, score_values(inp.score_map()), cfg.weights_for("portfolio"), cfg)
    moved = [r for r in runs if "least confident" in r.change]
    assert len(moved) == 2 and all("gate fails" not in r.change for r in moved)
