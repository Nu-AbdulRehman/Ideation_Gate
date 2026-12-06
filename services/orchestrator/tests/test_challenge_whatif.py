from __future__ import annotations

from conftest import START, E, finish


async def validated(api, store):
    await api.post("/runs", json=START)
    await finish(api)
    assert store.runs["run_1"]["state"] == "DONE"


async def test_supported_objection_is_applied_by_the_engine_and_saved(api, net, store):
    await validated(api, store)
    r = await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain", "claim_index": 0})
    assert r.status_code == 202
    await finish(api)
    run = store.runs["run_2"]
    assert run["state"] == "DONE" and run["result"]["applied"] == ["o1"]
    apply = next(b for h, p, b in net.calls if p == "/challenge-apply")
    assert apply["accepted_objections"] == [{
        "objection_id": "o1", "dimension": "demand_pain", "evidence_ids": [E[0]],
        "claim": "only forum posts"}]
    assert store.verdicts[-1][2]["scores"][0]["score"] == 2.5
    # the saved context now holds the lowered score, so a later what-if starts from it
    vin = store.struct[("idea_1", 1)]["verdict_input"]
    assert vin["scores"][0]["score"] == 2.5 and vin["run_id"] == "run_2"


async def test_unsupported_objection_is_discarded_and_the_verdict_stays(api, net, store):
    await validated(api, store)
    net.check_supported = False
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain"})
    await finish(api)
    res = store.runs["run_2"]["result"]
    assert res["applied"] == [] and res["ignored"][0]["objection_id"] == "o1"
    assert "/challenge-apply" not in [p for _, p, _ in net.calls]
    assert len(store.verdicts) == 1  # only the original verdict was saved


async def test_no_objection_leaves_the_verdict_alone(api, net, store):
    await validated(api, store)
    net.objections = []
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "risk"})
    await finish(api)
    assert store.runs["run_2"]["state"] == "DONE" and store.runs["run_2"]["result"]["applied"] == []


async def test_challenge_without_a_saved_verdict_fails_clearly(api, net, store):
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "risk"})
    await finish(api)
    run = store.runs["run_2"]
    assert run["state"] == "FAILED" and "validate it first" in run["result"]["error"]


async def test_whatif_applies_the_listed_change_and_saves_a_new_version(api, net, store):
    await validated(api, store)
    r = await api.post("/ideas/idea_1/whatif", json={
        "run_id": "run_3", "version": 1, "new_version": 2, "change_index": 0})
    assert r.status_code == 202
    await finish(api)
    run = store.runs["run_3"]
    assert run["state"] == "DONE" and run["result"]["applied_change"] == "raise competition to 3"
    sent = [b for h, p, b in net.calls if h == "verdict"][-1]
    comp = next(s for s in sent["scores"] if s["dimension"] == "competition")
    assert comp["score"] == 4.0 and sent["version"] == 2 and sent["run_id"] == "run_3"
    assert store.verdicts[-1][1] == 2 and ("idea_1", 2) in store.struct
    base = store.struct[("idea_1", 1)]["verdict_input"]  # version 1 is untouched
    assert next(s for s in base["scores"] if s["dimension"] == "competition")["score"] == 3.0


async def test_whatif_with_a_change_that_is_not_listed_fails(api, net, store):
    await validated(api, store)
    await api.post("/ideas/idea_1/whatif", json={
        "run_id": "run_3", "version": 1, "new_version": 2, "change_index": 7})
    await finish(api)
    assert store.runs["run_3"]["state"] == "FAILED"
    assert "not on the list" in store.runs["run_3"]["result"]["error"]


async def test_an_objection_number_that_does_not_exist_fails_the_run_not_another_objection(
        api, net, store):
    store.struct[("idea_1", 1)] = {
        "verdict_input": {"idea_id": "idea_1", "version": 1, "run_id": "run_1",
                          "scores": [{"dimension": "demand_pain", "score": 3.0, "confidence": 0.8,
                                      "evidence_ids": [], "features": {}, "reason": "r",
                                      "rubric_version": "demand_pain@v1", "model": "m"}]},
        "verdict": {"verdict": "GO"}, "idea": {"title": "t", "summary": "s"}, "evidence": []}
    r = await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain", "claim_index": 4})
    assert r.status_code == 202
    await finish(api)
    assert store.runs["run_2"]["state"] == "FAILED"
    assert "objection number 5" in store.runs["run_2"]["result"]["error"]


async def test_a_dimension_the_version_never_scored_fails_readably(api, net, store):
    store.struct[("idea_1", 1)] = {"verdict_input": {"scores": []}, "verdict": {},
                                   "idea": {}, "evidence": []}
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "risk", "claim_index": 0})
    await finish(api)
    assert store.runs["run_2"]["state"] == "FAILED"
    assert "no risk score" in store.runs["run_2"]["result"]["error"]


async def test_skeptic_and_critic_spend_is_charged_to_the_challenge_run(api, net, store):
    store.struct[("idea_1", 1)] = {
        "verdict_input": {"idea_id": "idea_1", "version": 1, "run_id": "run_1",
                          "scores": [{"dimension": "demand_pain", "score": 3.0, "confidence": 0.8,
                                      "evidence_ids": [], "features": {}, "reason": "r",
                                      "rubric_version": "demand_pain@v1", "model": "m"}]},
        "verdict": {"verdict": "GO"}, "idea": {"title": "t", "summary": "s"}, "evidence": []}
    net.usage = {"tokens": 1000, "usd": 0.002}
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain", "claim_index": 0})
    await finish(api)
    # one skeptic call and one critic /check, 1000 tokens each
    assert store.runs["run_2"]["spent"]["tokens"] == 2000


async def test_a_challenge_or_whatif_start_for_another_kind_of_run_is_refused(api, net, store):
    r = await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_1", "version": 1, "dimension": "risk", "claim_index": 0})  # a validate row
    assert r.status_code == 409
    r = await api.post("/ideas/idea_1/whatif", json={
        "run_id": "run_2", "version": 1, "new_version": 2, "change_index": 0})  # a challenge row
    assert r.status_code == 409


def _saved_version(store):
    ev = [{"evidence_id": "card_aaaaaaaa#c0", "id": "card_aaaaaaaa#c0", "quote": "q",
           "source": "github", "card_id": "card_aaaaaaaa", "url": "http://x"}]
    store.struct[("idea_1", 1)] = {
        "verdict_input": {"idea_id": "idea_1", "version": 1, "run_id": "run_1",
                          "scores": [{"dimension": "demand_pain", "score": 3.0, "confidence": 0.8,
                                      "evidence_ids": ["card_aaaaaaaa#c0"], "features": {},
                                      "reason": "r", "rubric_version": "demand_pain@v1",
                                      "model": "m"}]},
        "verdict": {"verdict": "GO"}, "idea": {"title": "t", "summary": "s"}, "evidence": ev}
    return ev


async def test_a_challenge_with_no_objection_still_returns_the_saved_evidence(api, net, store):
    ev = _saved_version(store)
    net.objections = []
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain", "claim_index": 0})
    await finish(api)
    res = store.runs["run_2"]["result"]
    assert store.runs["run_2"]["state"] == "DONE" and res["evidence"] == ev  # §1.4


async def test_a_challenge_the_critic_rejects_still_returns_the_saved_evidence(api, net, store):
    ev = _saved_version(store)
    net.check_supported = False
    await api.post("/ideas/idea_1/challenge", json={
        "run_id": "run_2", "version": 1, "dimension": "demand_pain", "claim_index": 0})
    await finish(api)
    res = store.runs["run_2"]["result"]
    assert res["ignored"] and res["evidence"] == ev
