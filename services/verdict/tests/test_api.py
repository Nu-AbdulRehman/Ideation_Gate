from pathlib import Path

import contracts
import pytest
from fastapi.testclient import TestClient

from tests.conftest import CONFIG_PATH, make_input, worked_input
from verdict.main import create_app

client = TestClient(create_app(str(CONFIG_PATH)))
BODY = worked_input().model_dump(mode="json")


def test_health_and_ready() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready")
    assert r.status_code == 200 and r.json() == {"status": "ready"}


def test_metrics_and_request_id_come_from_the_shared_app() -> None:
    r = client.post("/verdict", json=BODY, headers={"x-request-id": "req-1"})
    assert r.headers["x-request-id"] == "req-1"
    m = client.get("/metrics").text
    assert 'http_requests_total{route="/verdict",status="200"}' in m


@pytest.mark.parametrize(
    "inp, label",
    [
        (worked_input(), "GO"),
        (make_input(n_sources=1), "INSUFFICIENT_EVIDENCE"),  # evidence gate: stability null
        (make_input(conf=0.1), "INSUFFICIENT_EVIDENCE"),  # low confidence: stability null
        (make_input(effort_hours=1000), "NO-GO"),  # feasibility gate: score null
    ],
)
def test_every_response_validates_as_the_shared_verdict_contract(inp, label) -> None:  # type: ignore[no-untyped-def]
    # Review of #2: M3 and M1 validate against libs/contracts, so a gate-failed verdict
    # (stability null) must pass the shared model too.
    r = client.post("/verdict", json=inp.model_dump(mode="json"))
    assert r.status_code == 200 and r.json()["verdict"] == label
    shared = contracts.Verdict.model_validate(r.json())
    assert shared.verdict == label


def test_ready_fails_naming_the_config_but_health_stays_up(tmp_path: Path) -> None:
    bad = tmp_path / "verdict.yaml"
    bad.write_text("presets: {startup: [50, 50, 50, 0, 0, 0]}\n")
    c = TestClient(create_app(str(bad)))
    assert c.get("/health").status_code == 200
    r = c.get("/ready")
    assert r.status_code == 503 and r.json()["dependency"] == "verdict-config"
    assert c.post("/verdict", json=BODY).status_code == 503


def test_env_var_selects_config(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("VERDICT_CONFIG_PATH", str(CONFIG_PATH))
    assert TestClient(create_app()).get("/ready").status_code == 200


def test_post_verdict_worked_example() -> None:
    r = client.post("/verdict", json=BODY)
    assert r.status_code == 200
    v = r.json()
    assert (v["verdict"], v["stability"], v["score"]) == ("GO", "BORDERLINE", 70.5)
    assert v["gates"] == {
        "evidence": "pass",
        "feasibility": "pass",
        "risk": "pass",
        "duplicate": "pass",
    }
    assert v["versions"] == {"engine": "m11@v1", "rubrics": "r1", "profile_weights": "w1:portfolio"}


def test_score_without_evidence_is_rejected() -> None:
    body = worked_input().model_dump(mode="json")
    body["scores"][0]["evidence_ids"] = []
    r = client.post("/verdict", json=body)
    assert r.status_code == 422 and "abstain" in r.text


def test_missing_dimension_is_rejected() -> None:
    body = worked_input().model_dump(mode="json")
    body["scores"] = body["scores"][:5]
    assert client.post("/verdict", json=body).status_code == 422


def test_whatif_recomputes() -> None:
    r = client.post(
        "/whatif",
        json={"verdict_input": BODY, "change": {"dimension": "competition", "score": 3.0}},
    )
    v = r.json()
    assert (v["verdict"], v["stability"], v["score"]) == ("GO", "STABLE", 73.5)


def test_whatif_on_abstained_dimension_is_rejected() -> None:
    body = worked_input().model_dump(mode="json")
    body["scores"][5].update(score=None, evidence_ids=[])
    r = client.post(
        "/whatif", json={"verdict_input": body, "change": {"dimension": "learning", "score": 4}}
    )
    assert r.status_code == 422


def test_challenge_apply() -> None:
    objs = [
        {"objection_id": f"o{i}", "dimension": "competition", "evidence_ids": ["card_2#c1"]}
        for i in range(3)
    ]
    r = client.post("/challenge-apply", json={"verdict_input": BODY, "accepted_objections": objs})
    res = r.json()
    assert res["applied"] == ["o0", "o1"] and res["ignored"][0]["objection_id"] == "o2"
    assert res["verdict"]["verdict"] == "PIVOT"


def test_objection_without_evidence_is_rejected() -> None:
    objs = [{"objection_id": "o1", "dimension": "competition", "evidence_ids": []}]
    r = client.post("/challenge-apply", json={"verdict_input": BODY, "accepted_objections": objs})
    assert r.status_code == 422


def test_non_finite_numbers_are_rejected_not_a_500() -> None:
    for field, value in (("effort_hours", "Infinity"), ("available_hours", "NaN")):
        body = worked_input().model_dump(mode="json")
        raw = (
            __import__("json")
            .dumps(body)
            .replace(f'"{field}": {body["features"][field]}', f'"{field}": {value}')
        )
        r = client.post("/verdict", content=raw, headers={"content-type": "application/json"})
        assert r.status_code == 422, (field, r.status_code)


def test_oversized_lists_are_rejected() -> None:
    objs = [
        {"objection_id": f"o{i}", "dimension": "risk", "evidence_ids": ["card_2#c1"]}
        for i in range(51)
    ]
    r = client.post("/challenge-apply", json={"verdict_input": BODY, "accepted_objections": objs})
    assert r.status_code == 422


def test_gate_failed_flip_serialises_with_a_null_score() -> None:
    # The UI reads this JSON: a sensitivity run that fails a gate has no score ("—"), like a
    # gate-failed verdict. Pin the wire format (follow-up from the #29 review).
    dup = {
        "product_name": "Rival",
        "card_id": "card_00000000aa",
        "similarity": 0.9,
        "same_customer": True,
    }
    conf = {d: 0.9 for d in ("demand_pain", "competition", "feasibility", "risk", "learning")}
    inp = make_input(
        {
            "demand_pain": 5.0,
            "competition": 5.0,
            "feasibility": 5.0,
            "risk": 5.0,
            "learning": 5.0,
            "differentiation": 3.0,
        },
        conf={**conf, "differentiation": 0.6},
        duplicate_candidate=dup,
    )
    r = client.post("/verdict", json=inp.model_dump(mode="json"))
    assert r.status_code == 200
    flips = r.json()["sensitivity"]["flips"]
    gate = [f for f in flips if "duplicate gate fails" in f["change"]]
    assert gate and gate[0]["score"] is None and gate[0]["verdict"] == "NO-GO"
    assert all(f["score"] is not None for f in flips if "weight" in f["change"])
