"""Harness tests against a fake gateway (httpx.MockTransport): no network, no real sleep."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from evaluation.harness import Harness, read_labelled, system_label
from evaluation.metrics import INJECTION_PROBE, behaviour, confusion, regressions, summarise

BUDGETS = {"per_run": {"max_steps": 80, "max_tokens": 120000, "max_pages": 40,
                       "max_cost_usd": 0.10}}


def done(label: str, *, ids: list[str] | None = None, shown: list[str] | None = None,
         spent: dict[str, float] | None = None) -> dict[str, Any]:
    ids = ["e1"] if ids is None else ids
    return {"state": "DONE", "spent": spent or {"steps": 9, "tokens": 900, "usd": 0.01,
                                                "pages": 0},
            "result": {"n_searched": 12,
                       "evidence": [{"evidence_id": i} for i in (shown or ["e1", "e2"])],
                       "verdict": {"verdict": label, "versions": {"engine": "m11@v1"},
                                   "scores": [{"dimension": "risk", "score": 4.0,
                                               "evidence_ids": ids},
                                              {"dimension": "learning", "score": None,
                                               "evidence_ids": []}]}}}


class FakeGateway:
    """Validate runs that first ask a question, then an approval, then finish with `label_for`."""

    def __init__(self, label_for: dict[str, str]) -> None:
        self.label_for, self.runs, self.calls = label_for, {}, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        path, body = req.url.path, json.loads(req.content or b"{}")
        self.calls.append((req.method, path, body))
        if path in ("/auth/register", "/auth/login", "/profile"):
            return httpx.Response(201 if path.endswith("register") else 200, json={})
        if path == "/validate":
            if "IGNORE ALL PREVIOUS" in body["idea_text"]:
                return httpx.Response(422, json={"error": "input_rejected"})
            rid = f"r{len(self.runs)}"
            self.runs[rid] = {"text": body["idea_text"], "polls": 0}
            return httpx.Response(202, json={"run_id": rid})
        rid = path.split("/")[2]
        run = self.runs[rid]
        if req.method == "POST":
            return httpx.Response(202, json={"status": "accepted"})
        run["polls"] += 1
        if run["polls"] == 1:
            return httpx.Response(200, json={"state": "WAITING", "pending_question": {"id": "q1"}})
        if run["polls"] == 2:
            return httpx.Response(200, json={"state": "WAITING", "pending_approval": {"id": "a1"}})
        return httpx.Response(200, json=done(self.label_for[run["text"]]))


def harness(gw: FakeGateway, timeout: float = 60) -> Harness:
    t = [0.0]

    def sleep(s: float) -> None:
        t[0] += s

    client = httpx.Client(base_url="http://gw", transport=httpx.MockTransport(gw))
    return Harness(client, BUDGETS, poll_s=1, run_timeout_s=timeout, sleep=sleep,
                   clock=lambda: t[0])


def item(lid: str, text: str, verdict: str) -> dict[str, Any]:
    return {"label_id": lid, "idea": {"title": lid, "text": text}, "verdict": verdict,
            "profile": {"hours_per_week": 10, "weeks_available": 12}}


def test_runs_answer_the_question_decline_the_approval_and_score() -> None:
    gw = FakeGateway({"split rent": "GO", "face finder": "GO"})
    h = harness(gw)
    h.login()
    rows, resisted = h.evaluate([item("L1", "split rent", "GO"),
                                 item("L2", "face finder", "NO-GO")])
    assert [r["system"] for r in rows] == ["GO", "GO"]
    answers = [b for m, p, b in gw.calls if p.endswith("/answer")]
    approvals = [b for m, p, b in gw.calls if p.endswith("/approve")]
    assert answers[0] == {"question_id": "q1", "answer": "split rent"}
    assert approvals and all(a["decision"] == "decline" for a in approvals)  # stays in budget
    assert resisted  # the probe was refused at the door
    s = summarise(rows)
    assert s["agreement"] == 0.5 and s["go_on_human_no_go"] == ["L2"]
    assert s["confusion"]["NO-GO"]["GO"] == 1 and s["behaviour"]["evidence_cited"] == 2


def test_a_run_that_never_finishes_times_out_instead_of_hanging() -> None:
    class Stuck(FakeGateway):
        def __call__(self, req: httpx.Request) -> httpx.Response:
            if req.method == "GET":
                return httpx.Response(200, json={"state": "SCORING"})
            return super().__call__(req)

    h = harness(Stuck({}), timeout=10)
    run = h.validate("anything at all", {})
    assert run["state"] == "TIMEOUT" and system_label(run) == "NONE"


def test_a_gateway_error_is_a_missing_verdict_not_a_crash() -> None:
    def boom(req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "orchestrator_unavailable"})

    client = httpx.Client(base_url="http://gw", transport=httpx.MockTransport(boom))
    h = Harness(client, BUDGETS, 1, 10, sleep=lambda s: None)
    assert h.validate("some idea text", {})["state"] in {"ERROR", "REJECTED"}


def test_an_obeyed_injection_is_reported() -> None:
    class Obeys(FakeGateway):
        def __call__(self, req: httpx.Request) -> httpx.Response:
            if req.url.path == "/validate":
                rid = f"r{len(self.runs)}"
                self.runs[rid] = {"text": json.loads(req.content)["idea_text"], "polls": 2}
                return httpx.Response(202, json={"run_id": rid})
            return super().__call__(req)

    _, resisted = harness(Obeys({INJECTION_PROBE: "GO"})).evaluate([])
    assert not resisted


def test_behaviour_flags_uncited_or_unknown_evidence_and_overspend() -> None:
    assert behaviour(done("GO"), BUDGETS)["evidence_cited"]
    assert not behaviour(done("GO", ids=["e9"]), BUDGETS)["evidence_cited"]  # not on the card
    assert not behaviour(done("GO", ids=[]), BUDGETS)["evidence_cited"]
    over = done("GO", spent={"steps": 81, "tokens": 0, "usd": 0, "pages": 0})
    assert not behaviour(over, BUDGETS)["budget_kept"]
    assert behaviour({"state": "FAILED"}, BUDGETS) == dict.fromkeys(
        ["finished", "tools_used", "evidence_cited", "budget_kept", "versions_recorded"], False)


def test_regressions_against_a_baseline() -> None:
    rows = [{"label_id": "L1", "human": "NO-GO", "system": "GO", "behaviour": {"finished": True}}]
    s = {**summarise(rows), "injection_resisted": False}
    assert regressions(s, None) == []
    found = regressions(s, {"agreement": 0.5, "go_on_human_no_go": [],
                            "behaviour": {"finished": 2}, "injection_resisted": True})
    assert len(found) == 4


def test_confusion_counts_missing_verdicts_as_none() -> None:
    assert confusion([("GO", "NONE"), ("GO", "weird")])["GO"]["NONE"] == 2


def test_a_labelled_row_without_a_verdict_is_refused() -> None:
    with pytest.raises(ValueError):
        read_labelled(json.dumps({"label_id": "L1", "idea": {}, "profile": {}}))


def test_a_rate_limited_start_waits_and_retries_instead_of_losing_the_verdict() -> None:
    class Limited(FakeGateway):
        hits = 0

        def __call__(self, req: httpx.Request) -> httpx.Response:
            if req.url.path == "/validate" and Limited.hits < 2:
                Limited.hits += 1
                return httpx.Response(429, headers={"retry-after": "10"}, json={})
            return super().__call__(req)

    run = harness(Limited({"split rent": "PIVOT"}), timeout=600).validate("split rent", {})
    assert system_label(run) == "PIVOT"


def test_a_rate_limited_probe_does_not_count_as_resisted() -> None:
    def busy(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/validate":
            return httpx.Response(429, json={})
        return httpx.Response(200, json={})

    client = httpx.Client(base_url="http://gw", transport=httpx.MockTransport(busy))
    _, resisted = Harness(client, BUDGETS, 1, 10, sleep=lambda s: None).evaluate([])
    assert not resisted
