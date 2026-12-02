from tests.conftest import make_input, worked_input
from verdict.engine import VerdictConfig, challenge
from verdict.schemas import Objection


def obj(i: str, dim: str = "competition") -> Objection:
    return Objection(objection_id=i, dimension=dim, evidence_ids=["card_1#c3"])  # type: ignore[arg-type]


def score(res, dim):  # type: ignore[no-untyped-def]
    return next(s for s in res.verdict.scores if s.dimension == dim)


def test_one_objection_lowers_score_and_confidence(cfg: VerdictConfig) -> None:
    res = challenge(make_input(conf=0.8), [obj("o1")], cfg)
    assert res.applied == ["o1"] and res.ignored == []
    assert score(res, "competition").score == 1.5 and score(res, "competition").confidence == 0.7


def test_two_objections_cap_at_1_and_third_ignored(cfg: VerdictConfig) -> None:
    res = challenge(make_input(conf=0.8), [obj("o1"), obj("o2"), obj("o3")], cfg)
    s = score(res, "competition")
    assert s.score == 1.0 and abs(s.confidence - 0.6) < 1e-9
    assert res.applied == ["o1", "o2"]
    assert [i.objection_id for i in res.ignored] == ["o3"] and "maximum" in res.ignored[0].reason


def test_caps_are_per_dimension(cfg: VerdictConfig) -> None:
    res = challenge(
        make_input(), [obj("a", "risk"), obj("b", "risk"), obj("c", "demand_pain")], cfg
    )
    assert res.applied == ["a", "b", "c"]
    assert score(res, "risk").score == 2.5 and score(res, "demand_pain").score == 3.0


def test_score_and_confidence_do_not_go_below_zero(cfg: VerdictConfig) -> None:
    res = challenge(make_input({"competition": 0.3}, conf=0.05), [obj("o1"), obj("o2")], cfg)
    s = score(res, "competition")
    assert s.score == 0.0 and s.confidence == 0.0


def test_abstained_dimension_ignored(cfg: VerdictConfig) -> None:
    res = challenge(make_input({"learning": None}), [obj("o1", "learning")], cfg)
    assert res.applied == [] and "abstained" in res.ignored[0].reason


def test_duplicate_objection_id_ignored(cfg: VerdictConfig) -> None:
    res = challenge(make_input(), [obj("o1"), obj("o1")], cfg)
    assert res.applied == ["o1"] and res.ignored[0].reason == "duplicate objection id"


def test_challenge_recomputes_the_verdict(cfg: VerdictConfig) -> None:
    # worked example GO 70.5; competition 2.0 -> 1.0 breaches the floor -> PIVOT
    res = challenge(worked_input(), [obj("o1"), obj("o2")], cfg)
    assert res.verdict.verdict == "PIVOT" and res.verdict.floor_breaches == ["competition"]


def test_no_objections_changes_nothing(cfg: VerdictConfig) -> None:
    from verdict.engine import evaluate

    assert challenge(worked_input(), [], cfg).verdict == evaluate(worked_input(), cfg)
