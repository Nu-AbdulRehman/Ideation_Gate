from __future__ import annotations

from conftest import PROFILE, finish

HIGH = {"dimension": "competition", "claim": "LabBook already does this", "evidence_ids": [],
        "severity": "high"}


async def start(api, store, **kw):
    store.runs["run_d"] = {"id": "run_d", "user_id": "u1", "kind": "discover",
                           "state": "PENDING", "idea_id": None, "version": None, "spent": {}}
    body = {"run_id": "run_d", "kind": "discover", "user_id": "u1", "profile": PROFILE,
            "profile_version": 1, "niche": "education", "count": 2, **kw}
    r = await api.post("/runs", json=body)
    assert r.status_code == 202, r.text
    await finish(api)
    return store.runs["run_d"]


async def test_discover_validates_and_ranks_the_survivors(api, net, store):
    run = await start(api, store)
    assert run["state"] == "DONE"
    res = run["result"]
    assert [i["title"] for i in res["ideas"]] == ["Alpha", "Beta"] and res["rounds"] == 1
    assert all(i["verdict"] == "GO" and i["state"] == "DONE" for i in res["ideas"])
    # each survivor is a real idea with its own validate run, visible in History (U3)
    assert [g[2] for g in store.generated] == ["Alpha", "Beta"]
    child = res["ideas"][0]["run_id"]
    assert store.runs[child]["state"] == "DONE" and store.runs[child]["kind"] == "validate"
    assert store.verdicts[0][0] == res["ideas"][0]["idea_id"]
    states = [s for s, st in store.steps if st == "running"]
    assert states[:6] == ["NICHES", "IDEATE", "GAP_ANALYSE", "SKEPTIC", "CRITIC", "PRUNE"]
    ideate = next(b for h, p, b in net.calls if p == "/ideate")
    assert ideate["niches"] == ["education tools"]
    assert ideate["evidence"][0]["id"].startswith("card_")
    assert ideate["gaps"][0]["text"] == "booking is painful"


async def test_a_survivor_is_not_asked_questions_and_skips_the_intake_model(api, net, store):
    net.search_items = net.search_items[:1]
    net.gate = {"decision": "needs_approval", "remaining": {}, "reason": "big"}
    run = await start(api, store, count=1)
    assert run["state"] == "DONE"  # no pause for approval inside a child run
    assert store.names("question") == [] and store.names("approval") == []
    assert not [c for c in net.calls if c[0] == "tools"]  # intake was given, no model call


async def test_defeated_ideas_are_dropped_and_the_next_round_hears_why(api, net, store):
    net.rounds = [["Alpha", "Beta"], ["Gamma"]]
    net.attacks = {"Alpha": [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}]}
    run = await start(api, store, count=2)
    res = run["result"]
    assert [i["title"] for i in res["ideas"]] == ["Beta", "Gamma"] and res["rounds"] == 2
    assert res["dropped"][0]["title"] == "Alpha"
    assert "defeated on competition" in res["dropped"][0]["reason"]
    ideates = [b for h, p, b in net.calls if p == "/ideate"]
    assert ideates[1]["previous"] == [{"title": "Alpha", "objection": "LabBook already does this"}]


async def test_an_objection_the_critic_rejects_does_not_defeat_an_idea(api, net, store):
    net.attacks = {"Alpha": [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}]}
    net.check_supported = False
    run = await start(api, store)
    assert [i["title"] for i in run["result"]["ideas"]] == ["Alpha", "Beta"]
    assert run["result"]["ideas"][0]["objections"][0]["accepted"] is False


async def test_low_severity_or_other_dimensions_do_not_defeat(api, net, store):
    net.attacks = {"Alpha": [{**HIGH, "severity": "med", "evidence_ids": ["card_aaaaaaaa#c0"]}],
                   "Beta": [{**HIGH, "dimension": "learning",
                             "evidence_ids": ["card_aaaaaaaa#c0"]}]}
    run = await start(api, store)
    assert len(run["result"]["ideas"]) == 2


async def test_when_every_idea_is_defeated_the_run_fails_with_a_reason(api, net, store):
    net.rounds = [["Alpha"]]
    net.attacks = {"Alpha": [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}]}
    run = await start(api, store)
    assert run["state"] == "FAILED" and "defeated" in run["result"]["error"]
    assert store.generated == []


async def test_no_gaps_means_a_clear_failure_and_no_model_call(api, net, store):
    net.search_items = []  # kb knows none of the gaps' evidence ids
    run = await start(api, store)
    assert run["state"] == "FAILED" and "no gaps" in run["result"]["error"]
    assert not [c for c in net.calls if c[0] == "agents"]


async def test_the_loop_stops_at_max_rounds(api, net, store):
    api.runner.budgets["discover"]["max_rounds"] = 2
    net.rounds = [["A"], ["B"], ["C"]]
    net.attacks = {t: [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}] for t in "ABC"}
    run = await start(api, store)
    assert run["state"] == "FAILED"
    assert len([c for c in net.calls if c[1] == "/ideate"]) == 2


async def test_validation_ranks_go_above_pivot_whatever_the_order_they_ran_in(api, net, store):
    orig, calls = net.verdict, []

    def verdict(vin):
        v = orig(vin)
        calls.append(vin["idea_id"])
        if len(calls) == 1:  # the first validated idea is the weaker one
            v.update(verdict="PIVOT", score=55.0)
        return v

    net.verdict = verdict  # type: ignore[method-assign]
    run = await start(api, store)
    ideas = run["result"]["ideas"]
    assert [i["verdict"] for i in ideas] == ["GO", "PIVOT"] and ideas[1]["idea_id"] == calls[0]


async def wait_for(store, event):
    import asyncio

    while not store.names(event):
        store.changed.clear()
        await asyncio.wait_for(store.changed.wait(), 5)


async def test_agent_spend_counts_and_a_decline_at_the_budget_stops_discover(api, net, store):
    """Ideator, gap analyst, skeptic and critic usage is charged to the Discover run."""
    import asyncio

    net.usage = {"tokens": 50000, "usd": 0.0}
    store.runs["run_d"] = {"id": "run_d", "user_id": "u1", "kind": "discover", "state": "PENDING",
                           "idea_id": None, "version": None, "spent": {}}
    r = await api.post("/runs", json={"run_id": "run_d", "kind": "discover", "user_id": "u1",
                                      "profile": PROFILE, "profile_version": 1,
                                      "niche": "education", "count": 2})
    assert r.status_code == 202
    await wait_for(store, "approval")
    a = store.names("approval")[0]
    assert a["action"] == "continue_over_budget" and a["id"].startswith("run_d-")
    await api.post("/runs/run_d/approve", json={"approval_id": a["id"], "decision": "decline"})
    await asyncio.gather(*list(api.runner.tasks.values()))
    assert store.runs["run_d"]["state"] == "STOPPED_BUDGET" and store.generated == []


async def test_children_spend_from_the_parents_budget_not_a_fresh_one(api, net, store):
    net.usage = {"tokens": 5000, "usd": 0.0}
    run = await start(api, store)
    assert run["state"] == "DONE"
    # ideate, gaps, skeptic = 3 agent calls; two children x four scorers: all on one tally
    assert run["spent"]["tokens"] == 5000 * (3 + 2 * 4)


async def test_a_declined_budget_inside_a_child_ends_discover_and_asks_on_the_parent(
        api, net, store):
    import asyncio

    net.usage = {"tokens": 35000, "usd": 0.0}
    store.runs["run_d"] = {"id": "run_d", "user_id": "u1", "kind": "discover", "state": "PENDING",
                           "idea_id": None, "version": None, "spent": {}}
    await api.post("/runs", json={"run_id": "run_d", "kind": "discover", "user_id": "u1",
                                  "profile": PROFILE, "profile_version": 1, "niche": "edu",
                                  "count": 2})
    await wait_for(store, "approval")  # 3 agent calls = 105k; the first child's scorers pass 120k
    a = store.names("approval")[0]
    await api.post("/runs/run_d/approve", json={"approval_id": a["id"], "decision": "decline"})
    await asyncio.gather(*list(api.runner.tasks.values()))
    run = store.runs["run_d"]
    assert (run["state"] == "STOPPED_BUDGET" and "declined" in run["result"]["error"]) \
        or "at your request" in run["result"]["error"]
    assert all(e[0] == "run_d" for e in store.events if e[1] == "approval")


async def test_every_discover_idea_cites_its_gap_evidence_and_the_version_keeps_it(
        api, net, store):
    run = await start(api, store)
    idea = run["result"]["ideas"][0]
    assert idea["gap_evidence_ids"] == ["card_aaaaaaaa#c0"]
    assert store.struct[(idea["idea_id"], 1)]["gap_evidence_ids"] == ["card_aaaaaaaa#c0"]


async def test_a_critic_that_answers_for_the_wrong_number_of_claims_fails_naming_it(
        api, net, store):
    two = [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}] * 2
    net.attacks = {"Alpha": two}  # the fake critic answers for one claim only
    run = await start(api, store)
    assert run["state"] == "FAILED" and run["result"]["dependency"] == "critic"


async def test_a_rate_limited_critic_ends_discover_with_a_clear_message_not_an_outage(
        api, net, store):
    """#75: the critic's 429 (still rate-limited after its one wait) is said as such."""
    net.attacks = {"Alpha": [{**HIGH, "evidence_ids": ["card_aaaaaaaa#c0"]}]}
    net.limited.add("critic")
    run = await start(api, store)
    assert run["state"] == "FAILED" and run["result"]["rate_limited"] is True
    assert "rate limit" in run["result"]["error"] and "did not answer" not in run["result"]["error"]
