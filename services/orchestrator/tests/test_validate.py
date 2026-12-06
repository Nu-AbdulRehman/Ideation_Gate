from __future__ import annotations

import asyncio

from conftest import PROFILE, START, E, finish


async def start(api, **kw):
    r = await api.post("/runs", json={**START, **kw})
    assert r.status_code == 202, r.text
    return r


async def wait_for(store, event, runs=1):
    while len(store.names(event)) < runs:
        store.changed.clear()
        try:
            await asyncio.wait_for(store.changed.wait(), 5)
        except TimeoutError:
            raise AssertionError(
                f"no {event} event; saw {[e for _, e, _ in store.events]}") from None


async def test_happy_path_runs_every_state_in_order_and_saves_the_card(api, net, store):
    await start(api)
    await finish(api)
    run = store.runs["run_1"]
    assert run["state"] == "DONE" and run["pending_question"] is None
    states = [s for s, st in store.steps if st == "running"]
    assert states == ["INTAKE", "EVIDENCE", "SCORING", "FEATURES", "VERDICT", "CARD"]
    assert all(st in ("running", "ok") for _, st in store.steps)
    # the verdict engine got six scores and features computed in code
    vin = next(b for h, p, b in net.calls if h == "verdict")
    assert [s["dimension"] for s in vin["scores"]] == [
        "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
    f = vin["features"]
    assert (f["n_sources"], f["n_platforms"]) == (2, 2)
    assert f["effort_hours"] == 84.5 and f["available_hours"] == 200.0
    assert f["duplicate_candidate"]["product_name"] == "LabBook"
    assert f["risk_flags"][0]["evidence_ids"] == [E[0]]  # the invented id was dropped
    assert vin["profile"] == {k: PROFILE[k] for k in
                              ("hours_per_week", "weeks_available", "team_size", "goal")}
    assert vin["rubrics_version"] == "r1" and vin["idea_id"] == "idea_1"
    # persisted: verdict rows, version context, run result, events
    assert store.verdicts[0][0:2] == ("idea_1", 1)
    assert "verdict_input" in store.struct[("idea_1", 1)]
    assert run["result"]["verdict"]["verdict"] == "GO"
    assert [e["quote"] for e in run["result"]["evidence"]] == ["a quote"]
    assert all(e["evidence_id"] == e["id"] for e in run["result"]["evidence"])  # contract name
    assert [e for _, e, _ in store.events][-1] == "done"
    assert run["spent"]["steps"] == 6 and run["spent"]["tokens"] == 15
    cost = store.names("cost")[0]  # the live panel shows spend against the budget (U3)
    assert cost["spent_usd"] == 0.0001 and cost["budget_usd"] == 0.1


async def test_evidence_counts_come_from_the_kb_not_the_validators(api, net, store):
    net.search_items = [net.search_items[0]]  # M9 will cite E[0], E[1]; kb knows only E[0]
    await start(api)
    await finish(api)
    vin = next(b for h, p, b in net.calls if h == "verdict")
    assert vin["features"]["n_sources"] == 1 and vin["features"]["n_platforms"] == 1


async def test_missing_customer_pauses_in_wait_answer_and_resumes(api, net, store):
    net.intake = {"problem": "booking is slow", "customer": ""}
    await start(api)
    await wait_for(store, "question")
    q = store.names("question")[0]
    assert q["field"] == "customer" and store.runs["run_1"]["state"] == "WAIT_ANSWER"
    assert store.runs["run_1"]["pending_question"]["id"] == q["id"]
    bad = await api.post("/runs/run_1/answer", json={"question_id": "nope", "answer": "x"})
    assert bad.status_code == 409
    ok = await api.post("/runs/run_1/answer", json={"question_id": q["id"],
                                                    "answer": "  university\nlab staff "})
    assert ok.status_code == 202
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE"
    body = next(b for h, p, b in net.calls if h == "validators")
    assert body["customer"] == "university lab staff"
    # an exact repeat (the gateway retries) is accepted again; a different answer is not
    same = await api.post("/runs/run_1/answer", json={"question_id": q["id"],
                                                      "answer": "  university\nlab staff "})
    assert same.status_code == 202
    other = await api.post("/runs/run_1/answer", json={"question_id": q["id"], "answer": "x"})
    assert other.status_code == 409


async def test_at_most_two_questions_and_only_for_missing_fields(api, net, store):
    net.intake = {"problem": "", "customer": ""}
    await start(api)
    await wait_for(store, "question")
    await api.post("/runs/run_1/answer",
                   json={"question_id": store.names("question")[0]["id"], "answer": "students"})
    await wait_for(store, "question", 2)
    await api.post("/runs/run_1/answer",
                   json={"question_id": store.names("question")[1]["id"], "answer": "slow booking"})
    await finish(api)
    assert len(store.names("question")) == 2
    body = next(b for h, p, b in net.calls if h == "validators")
    assert body["idea"]["summary"] == "slow booking" and body["customer"] == "students"


async def test_complete_intake_asks_nothing(api, net, store):
    await start(api)
    await finish(api)
    assert store.names("question") == []


async def test_intake_model_down_asks_the_user_instead_of_guessing(api, net, store):
    net.down.add("tools")
    await start(api)
    await wait_for(store, "question")
    assert store.names("question")[0]["field"] == "customer"
    for n in (0, 1):
        await wait_for(store, "question", n + 1)
        await api.post("/runs/run_1/answer",
                       json={"question_id": store.names("question")[n]["id"], "answer": "x"})
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE"


async def test_thin_evidence_asks_m12_then_scouts_when_ok(api, net, store):
    net.search_items = [net.search_items[0]]
    await start(api)
    await finish(api)
    hosts = [(h, p) for h, p, _ in net.calls]
    assert ("critic", "/budget-gate") in hosts and ("scouts", "/scout") in hosts
    assert store.runs["run_1"]["spent"]["pages"] == 6


async def test_over_budget_deep_search_waits_for_approval_and_obeys_decline(api, net, store):
    net.search_items = [net.search_items[0]]
    net.gate = {"decision": "needs_approval", "remaining": {"pages": 40}, "reason": "big"}
    await start(api)
    await wait_for(store, "approval")
    a = store.names("approval")[0]
    assert a["action"] == "deep_search" and store.runs["run_1"]["state"] == "WAIT_APPROVAL"
    r = await api.post("/runs/run_1/approve", json={"approval_id": a["id"], "decision": "decline"})
    assert r.status_code == 202
    await finish(api)
    assert ("scouts", "/scout") not in [(h, p) for h, p, _ in net.calls]
    assert store.runs["run_1"]["state"] == "DONE"


async def test_approval_runs_the_scout(api, net, store):
    net.search_items = [net.search_items[0]]
    net.gate = {"decision": "needs_approval", "remaining": {}, "reason": "big"}
    await start(api)
    await wait_for(store, "approval")
    await api.post("/runs/run_1/approve",
                   json={"approval_id": store.names("approval")[0]["id"], "decision": "approve"})
    await finish(api)
    assert ("scouts", "/scout") in [(h, p) for h, p, _ in net.calls]


async def test_a_scorer_that_is_down_abstains_and_the_run_still_finishes(api, net, store):
    net.down.add("validators")
    await start(api)
    await finish(api)
    vin = next(b for h, p, b in net.calls if h == "verdict")
    assert all(s["score"] is None and s["model"] == "none" for s in vin["scores"])
    assert store.runs["run_1"]["state"] == "DONE"


async def test_verdict_engine_down_fails_the_run_with_a_readable_message(api, net, store):
    net.down.add("verdict")
    await start(api)
    await finish(api)
    run = store.runs["run_1"]
    assert run["state"] == "FAILED"
    assert run["result"]["dependency"] == "verdict" and "Traceback" not in str(run["result"])
    assert [e for _, e, _ in store.events][-1] == "error"
    assert store.verdicts == []


async def test_step_budget_asks_and_a_decline_stops_the_run(api, net, store):
    api.runner.budgets["per_run"]["max_steps"] = 2
    await start(api)
    await wait_for(store, "approval")
    a = store.names("approval")[0]
    assert a["action"] == "continue_over_budget" and "steps" in a["reason"]
    await api.post("/runs/run_1/approve", json={"approval_id": a["id"], "decision": "decline"})
    await finish(api)
    assert store.runs["run_1"]["state"] == "STOPPED_BUDGET"
    assert "CARD" not in [s for s, _ in store.steps] and store.verdicts == []
    assert "steps budget" in store.runs["run_1"]["result"]["error"]


async def test_scorer_spend_is_charged_and_over_budget_asks_the_user(api, net, store):
    """Spend the scorers report counts toward max_tokens / max_cost_usd (CLAUDE.md §1.10)."""
    net.usage = {"tokens": 70000, "usd": 0.02}  # each of the four scorers: 280k tokens in total
    await start(api)
    await wait_for(store, "approval")
    a = store.names("approval")[0]
    assert a["action"] == "continue_over_budget" and "token or cost" in a["reason"]
    assert store.runs["run_1"]["spent"]["tokens"] > 120000
    await api.post("/runs/run_1/approve", json={"approval_id": a["id"], "decision": "decline"})
    await finish(api)
    assert store.runs["run_1"]["state"] == "STOPPED_BUDGET" and store.verdicts == []


async def test_approving_going_over_budget_adds_one_budget_and_the_run_continues(api, net, store):
    net.usage = {"tokens": 70000, "usd": 0.0}  # 280k tokens: over 120k once, under 240k... twice
    api.runner.budgets["per_run"]["max_tokens"] = 150000
    await start(api)
    await wait_for(store, "approval")
    await api.post("/runs/run_1/approve", json={
        "approval_id": store.names("approval")[0]["id"], "decision": "approve"})
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE" and len(store.verdicts) == 1
    assert len(store.names("approval")) == 1  # 280k + intake fits in two budgets


async def test_missing_or_garbled_usage_costs_nothing_and_never_breaks_the_run(api, net, store):
    net.usage = {"tokens": "lots", "usd": None}
    await start(api)
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE"


async def test_a_run_degraded_by_an_outage_carries_the_flags_the_cache_reads(api, net, store):
    net.down.add("validators")
    await start(api)
    await finish(api)
    assert store.runs["run_1"]["result"]["fallback_errored"] is True


async def test_a_failed_deep_search_marks_the_result_as_a_source_outage(api, net, store):
    net.search_items = [net.search_items[0]]
    net.down.add("scouts")
    await start(api)
    await finish(api)
    assert store.runs["run_1"]["result"]["source_outage"] is True


async def test_a_healthy_run_carries_no_degraded_flag(api, net, store):
    await start(api)
    await finish(api)
    r = store.runs["run_1"]["result"]
    assert not any(k in r for k in ("validation_failed", "fallback_errored", "source_outage"))


async def test_a_start_after_the_run_finished_does_nothing(api, net, store):
    await start(api)
    await finish(api)
    verdicts = len(store.verdicts)
    again = await start(api)
    await finish(api)
    assert again.status_code == 202 and len(store.verdicts) == verdicts
    wrong = await api.post("/runs", json={**START, "kind": "validate", "user_id": "someone"})
    assert wrong.status_code == 409


async def test_starting_the_same_run_twice_runs_it_once(api, net, store):
    net.intake = {"problem": "", "customer": ""}  # keeps it paused so the second POST races it
    await start(api)
    await wait_for(store, "question")
    await start(api)
    assert len(api.runner.tasks) == 1 and len(store.names("question")) == 1


async def test_unknown_run_and_wrong_state_are_refused(api, net, store):
    assert (await api.post("/runs", json={**START, "run_id": "nope"})).status_code == 404
    r = await api.post("/runs/run_1/approve", json={"approval_id": "a", "decision": "approve"})
    assert r.status_code == 409
    store.runs["run_d"] = {**store.runs["run_1"], "id": "run_d", "kind": "discover"}
    d = await api.post("/runs", json={**START, "run_id": "run_d", "kind": "discover"})
    assert d.status_code == 501
    assert (await api.get("/runs/run_1")).json()["state"] == "PENDING"


# ---- re-run only what changed (D§4 M3, decision 0012) ----


def second_run(store, **start_kw):
    store.runs["run_4"] = {"id": "run_4", "user_id": "u1", "kind": "validate", "state": "PENDING",
                           "idea_id": "idea_1", "version": 2, "spent": {}}
    return {**START, "run_id": "run_4", "version": 2, **start_kw}


async def first_run(api, store):
    store.texts[("idea_1", 1)] = START["idea_text"]
    await start(api)
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE"


def scorer_calls(net, since=0):
    return [p for h, p, _ in net.calls[since:] if h == "validators"]


async def test_a_profile_only_change_scores_feasibility_and_learning_again_and_nothing_else(
        api, net, store):
    await first_run(api, store)
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = START["idea_text"]
    more_time = {**PROFILE, "hours_per_week": 40}
    r = await api.post("/runs", json=second_run(store, profile=more_time))
    assert r.status_code == 202
    await finish(api)
    run = store.runs["run_4"]
    assert run["state"] == "DONE"
    assert scorer_calls(net, mark) == ["/score/feasibility"]  # 2 dimensions, not 6
    after = net.calls[mark:]
    assert not [c for c in after if c[0] == "tools"]  # no intake model call
    assert not [c for c in after if c[0] == "kb" and c[1] == "/search"]  # no new search
    vin = next(b for h, p, b in after if h == "verdict")
    assert [s["dimension"] for s in vin["scores"]] == [
        "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
    assert vin["profile"]["hours_per_week"] == 40
    assert store.names("question") == []  # the customer is not asked about again
    steps = [s for s, st in store.steps if st == "running"]
    assert "REUSE" in steps[-5:] and "INTAKE" not in steps[-5:]
    # the new version saves what the next one needs
    assert store.struct[("idea_1", 2)]["profile"]["hours_per_week"] == 40


async def test_the_same_profile_and_text_scores_nothing_again_only_the_verdict_engine_runs(
        api, net, store):
    await first_run(api, store)
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = START["idea_text"]
    await api.post("/runs", json=second_run(store))
    await finish(api)
    assert store.runs["run_4"]["state"] == "DONE"
    assert scorer_calls(net, mark) == []
    assert [h for h, p, _ in net.calls[mark:] if h == "verdict"]


async def test_changed_idea_text_scores_everything_again(api, net, store):
    await first_run(api, store)
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = "A different idea about something else"
    await api.post("/runs", json=second_run(store, idea_text="A different idea about something"
                                                              " else entirely"))
    await finish(api)
    assert len(scorer_calls(net, mark)) == 4
    assert [c for c in net.calls[mark:] if c[0] == "tools"]  # intake ran


async def test_a_previous_version_without_the_saved_profile_is_scored_from_scratch(
        api, net, store):
    await first_run(api, store)
    del store.struct[("idea_1", 1)]["profile"]  # saved before this field existed
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = START["idea_text"]
    await api.post("/runs", json=second_run(store))
    await finish(api)
    assert len(scorer_calls(net, mark)) == 4


async def test_a_failed_scorer_marks_validation_failed_when_it_returns_no_dimension(
        api, net, store):
    original = net.scorer

    def skipping(name, body):
        out = original(name, body)
        if name == "risk":
            out["scores"] = []  # M9 answered but skipped its dimension
        return out

    net.scorer = skipping
    await start(api)
    await finish(api)
    assert store.runs["run_1"]["result"]["validation_failed"] is True


async def test_a_previous_version_hit_by_an_outage_is_never_built_on(api, net, store):
    net.down.add("validators")  # v1 ends with abstained scores and the fallback_errored flag
    await first_run(api, store)
    assert store.struct[("idea_1", 1)]["flags"] == ["fallback_errored"]
    net.down.clear()
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = START["idea_text"]
    await api.post("/runs", json=second_run(store))
    await finish(api)
    assert len(scorer_calls(net, mark)) == 4  # everything is scored again


async def test_scores_from_another_rubric_set_are_not_reused(api, net, store):
    await first_run(api, store)
    store.struct[("idea_1", 1)]["rubric_set"] = "r0"  # v1 was scored under an older set
    mark = len(net.calls)
    store.texts[("idea_1", 2)] = START["idea_text"]
    await api.post("/runs", json=second_run(store))
    await finish(api)
    assert len(scorer_calls(net, mark)) == 4
