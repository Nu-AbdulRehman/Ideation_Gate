from tests.conftest import make_input
from verdict.engine import VerdictConfig, evaluate

DUP = {
    "product_name": "ExampleApp",
    "card_id": "card_8f21",
    "similarity": 0.91,
    "same_customer": True,
}
LEGAL = {"flag": "legal", "evidence_ids": ["card_9#c1"], "note": "scrapes paywalled content"}


def gates(v):  # type: ignore[no-untyped-def]
    return v.gates.model_dump()


# ---- evidence gate ----


def test_evidence_gate_passes_at_exactly_3_sources_2_platforms(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(n_sources=3, n_platforms=2), cfg)
    assert v.gates.evidence == "pass"
    assert v.verdict != "INSUFFICIENT_EVIDENCE"


def test_evidence_gate_fails_with_2_sources(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(n_sources=2, n_platforms=2), cfg)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"
    assert v.gates.evidence == "fail"
    assert (
        v.missing is not None
        and "2 independent sources" in v.missing
        and "need at least 3" in v.missing
    )


def test_evidence_gate_fails_with_1_platform(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(n_sources=6, n_platforms=1), cfg)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"
    assert "1 platforms" in (v.missing or "")


def test_failed_gate_means_not_scored(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(n_sources=1, n_platforms=1), cfg)
    assert v.score is None and v.stability is None and v.weakest_dimension is None
    assert v.sensitivity.runs == 0


# ---- feasibility gate ----


def test_feasibility_passes_when_effort_equals_hours(cfg: VerdictConfig) -> None:
    assert (
        evaluate(make_input(effort_hours=240, available_hours=240), cfg).gates.feasibility == "pass"
    )


def test_feasibility_fails_and_states_hours_gap(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(effort_hours=280, available_hours=240), cfg)
    assert v.verdict == "NO-GO" and v.gates.feasibility == "fail"
    assert "40 h short" in v.gate_details["feasibility"]
    assert v.missing is None


# ---- risk gate ----


def test_risk_blocker_named_with_evidence(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(risk_flags=[LEGAL]), cfg)
    assert v.verdict == "NO-GO" and v.gates.risk == "fail"
    assert "legal blocker" in v.gate_details["risk"] and "card_9#c1" in v.gate_details["risk"]


def test_non_blocking_risk_flag_passes(cfg: VerdictConfig) -> None:
    flag = {"flag": "platform_tos", "evidence_ids": ["card_3#c0"]}
    v = evaluate(make_input(risk_flags=[flag]), cfg)
    assert v.gates.risk == "pass" and "platform_tos" in v.gate_details["risk"]


# ---- duplicate gate ----


def test_duplicate_gate_differentiation_3_passes(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({"differentiation": 3.0}, duplicate_candidate=DUP), cfg)
    assert v.gates.duplicate == "pass"


def test_duplicate_gate_differentiation_2_9_fails_and_names_product(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({"differentiation": 2.9}, duplicate_candidate=DUP), cfg)
    assert v.verdict == "NO-GO" and v.gates.duplicate == "fail"
    assert "ExampleApp" in v.gate_details["duplicate"]


def test_duplicate_gate_abstained_differentiation_fails(cfg: VerdictConfig) -> None:
    v = evaluate(make_input({"differentiation": None}, duplicate_candidate=DUP), cfg)
    assert v.gates.duplicate == "fail" and "abstained" in v.gate_details["duplicate"]


def test_duplicate_for_other_customer_passes(cfg: VerdictConfig) -> None:
    other = {**DUP, "same_customer": False}
    v = evaluate(make_input({"differentiation": 1.0}, duplicate_candidate=other), cfg)
    assert v.gates.duplicate == "pass"


# ---- order (D§5.2 Figure 4) ----


def test_evidence_failure_wins_over_feasibility(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(n_sources=1, effort_hours=999), cfg)
    assert v.verdict == "INSUFFICIENT_EVIDENCE"
    assert gates(v) == {
        "evidence": "fail",
        "feasibility": "fail",
        "risk": "pass",
        "duplicate": "pass",
    }


def test_feasibility_failure_wins_over_risk(cfg: VerdictConfig) -> None:
    v = evaluate(make_input(effort_hours=999, risk_flags=[LEGAL]), cfg)
    assert v.verdict == "NO-GO"
    assert v.missing is None
    assert v.what_would_make_go_note is not None and "feasibility gate" in v.what_would_make_go_note


def test_risk_failure_wins_over_duplicate(cfg: VerdictConfig) -> None:
    v = evaluate(
        make_input({"differentiation": 1.0}, risk_flags=[LEGAL], duplicate_candidate=DUP), cfg
    )
    assert v.what_would_make_go_note is not None and "risk gate" in v.what_would_make_go_note


def test_gate_failure_overrides_high_score(cfg: VerdictConfig) -> None:
    high = dict.fromkeys(
        ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"], 5.0
    )
    assert evaluate(make_input(high, risk_flags=[LEGAL]), cfg).verdict == "NO-GO"
