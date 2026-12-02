from tests.conftest import make_input, worked_input
from verdict.engine import VerdictConfig, evaluate
from verdict.schemas import DIMENSIONS

DUP = {
    "product_name": "ExampleApp",
    "card_id": "card_8f21",
    "similarity": 0.9,
    "same_customer": True,
}


def apply(inp, option):  # type: ignore[no-untyped-def]
    cur = inp.score_map()
    return inp.with_scores(
        {
            c.dimension: cur[c.dimension].model_copy(update={"score": c.to_score})
            for c in option.changes
        }
    )


def test_every_option_really_gives_a_stable_go(cfg: VerdictConfig) -> None:
    inp = worked_input()
    v = evaluate(inp, cfg)
    assert 1 <= len(v.what_would_make_go) <= cfg.whatif.max_results
    for opt in v.what_would_make_go:
        v2 = evaluate(apply(inp, opt), cfg)
        assert (v2.verdict, v2.stability, v2.score) == ("GO", "STABLE", opt.new_score)


def test_options_sorted_smallest_raise_first(cfg: VerdictConfig) -> None:
    v = evaluate(worked_input(), cfg)
    raises = [o.total_raise for o in v.what_would_make_go]
    assert raises == sorted(raises)


def test_no_smaller_single_raise_exists(cfg: VerdictConfig) -> None:
    inp = worked_input()
    best = evaluate(inp, cfg).what_would_make_go[0]
    for d in DIMENSIONS:
        s = inp.score_map()[d].score
        assert s is not None
        for step in (0.5, 1.0, 1.5, 2.0):
            if step >= best.total_raise:
                break
            raised = inp.with_scores(
                {d: inp.score_map()[d].model_copy(update={"score": min(5.0, s + step)})}
            )
            v = evaluate(raised, cfg)
            assert not (v.verdict == "GO" and v.stability == "STABLE")


def test_pivot_gets_options(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({"competition": 1.0}), cfg)
    assert v.verdict == "PIVOT"
    assert v.what_would_make_go and v.what_would_make_go[0].changes[0].dimension == "competition"


def test_pairs_used_when_no_single_raise_works(cfg: VerdictConfig) -> None:
    # 57.0: no single +2 reaches a stable 70, two raises do
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 2.85), conf=0.9), cfg)
    assert v.verdict == "PIVOT"
    assert v.what_would_make_go, v.what_would_make_go_note
    assert all(len(o.changes) == 2 for o in v.what_would_make_go)


def test_nothing_possible_returns_reason(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 0.5), conf=0.9), cfg)
    assert v.verdict == "NO-GO"
    assert v.what_would_make_go == []
    assert "no raise of up to 2" in (v.what_would_make_go_note or "")


def test_gate_failure_gives_no_options(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(effort_hours=500), cfg)
    assert v.what_would_make_go == [] and "feasibility gate" in (v.what_would_make_go_note or "")


def test_duplicate_gate_fixed_by_differentiation(cfg: VerdictConfig) -> None:
    v = evaluate(
        make_input(
            {**dict.fromkeys(DIMENSIONS, 4.5), "differentiation": 2.0}, duplicate_candidate=DUP
        ),
        cfg,
    )
    assert v.verdict == "NO-GO" and v.gates.duplicate == "fail"
    best = v.what_would_make_go[0]
    assert best.changes[0].dimension == "differentiation" and best.changes[0].to_score == 3.0


def test_abstained_dimension_is_not_raised(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({"learning": None}), cfg)
    for o in v.what_would_make_go:
        assert all(c.dimension != "learning" for c in o.changes)


def test_raise_capped_at_5(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({**dict.fromkeys(DIMENSIONS, 3.0), "feasibility": 4.5}), cfg)
    for o in v.what_would_make_go:
        assert all(c.to_score <= 5.0 for c in o.changes)


def test_one_option_per_dimension_set(cfg: VerdictConfig) -> None:
    # Each option is the smallest raise for its dimension(s); a bigger raise of the same
    # dimension is never listed as a separate option.
    v = evaluate(make_input(dict.fromkeys(DIMENSIONS, 3.4), conf=0.9), cfg)  # 68.0 PIVOT
    keys = [tuple(c.dimension for c in o.changes) for o in v.what_would_make_go]
    assert len(v.what_would_make_go) >= 2
    assert len(keys) == len(set(keys))
