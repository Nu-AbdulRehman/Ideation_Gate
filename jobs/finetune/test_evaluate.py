"""Tests for evaluate.py: the summary numbers and the refusals, with fake models."""

from __future__ import annotations

import json

import evaluate as ev
import pytest

EV = [{"id": "card_aaaaaaaa#c0", "source": "hackernews", "quote": "q"},
      {"id": "card_bbbbbbbb#c1", "source": "github", "quote": "q2"}]


def row(idea: str, human: float | None, dim: str = "risk") -> dict:
    ids = ["card_aaaaaaaa#c0"] if human is not None else []
    return {"idea_id": idea, "dimension": dim, "rubric_version": f"{dim}@v1",
            "idea": {"title": "T", "summary": "S"}, "features": {}, "evidence": EV,
            "label": {"score": human, "confidence": 0.8, "evidence_ids": ids, "reason": "r"},
            "checked_by": "someone"}


def answer(score, ids=("card_aaaaaaaa#c0",), reason="ok"):
    return json.dumps({"score": score, "confidence": 0.7, "evidence_ids": list(ids),
                       "reason": reason})


def fake(answers: list[str], cost: float = 0.0) -> ev.Ask:
    queue = list(answers)
    return lambda messages, fmt: (queue.pop(0), cost)


def test_mae_within_one_and_real_ids():
    rows = [row("a", 4.0), row("b", 2.0), row("c", 1.0)]
    res = ev.evaluate_model(rows, fake([answer(4.0), answer(3.5), answer(4.5)]))
    s = res["summary"]
    assert s["valid_json"] == 1.0 and s["n_scored_both"] == 3
    assert s["mae"] == round((0 + 1.5 + 3.5) / 3, 3) and s["within_1"] == round(1 / 3, 3)
    assert s["real_ids"] == 1.0


def test_invented_ids_lower_the_real_id_share_but_the_score_is_repaired():
    cited = ["card_aaaaaaaa#c0", "card_zzzzzzzz#c9"]
    res = ev.evaluate_model([row("a", 3.0)], fake([answer(3.0, cited)]))
    s = res["summary"]
    assert s["real_ids"] == 0.5 and s["usable"] == 1.0 and s["valid_json"] == 0.0  # repaired


def test_invalid_json_counts_against_the_model_and_does_not_crash():
    res = ev.evaluate_model([row("a", 3.0), row("b", 3.0)], fake(["not json", answer(3.0)]))
    s = res["summary"]
    assert s["valid_json"] == 0.5 and s["n_scored_both"] == 1 and s["mae"] == 0.0


def test_a_model_that_cannot_be_reached_is_an_error_row_left_out_of_the_rates():
    def down(messages, fmt):
        raise ConnectionError("no")

    res = ev.evaluate_model([row("a", 3.0)], down)
    assert res["details"][0]["error"] == "ConnectionError"
    assert res["summary"]["errors"] == 1 and res["summary"]["valid_json"] is None
    # one timeout among answered rows must not read as bad JSON
    calls = iter([answer(3.0), None])

    def flaky(messages, fmt):
        a = next(calls)
        if a is None:
            raise TimeoutError()
        return a, 0.0

    s = ev.evaluate_model([row("a", 3.0), row("b", 3.0)], flaky)["summary"]
    assert s["errors"] == 1 and s["valid_json"] == 1.0 and s["latency_s"] is not None


def test_valid_json_is_the_raw_answer_and_usable_is_after_repair():
    repaired = answer(3.7)  # rounds to 3.5: usable, but not a clean answer
    res = ev.evaluate_model([row("a", 3.0), row("b", 3.0)], fake([answer(3.0), repaired]))
    s = res["summary"]
    assert s["valid_json"] == 0.5 and s["usable"] == 1.0
    assert res["details"][1]["fixes"] == ["rounded_score"]


def test_nan_and_infinity_are_unusable_answers_not_a_crash():
    bad = ['{"score": NaN, "confidence": 0.5, "evidence_ids": [], "reason": "r"}',
           '{"score": Infinity, "confidence": 0.5, "evidence_ids": [], "reason": "r"}']
    s = ev.evaluate_model([row("a", 3.0), row("b", 3.0)], fake(bad))["summary"]
    assert s["usable"] == 0.0 and s["errors"] == 0


def test_an_error_of_exactly_one_point_is_within_one():
    s = ev.evaluate_model([row("a", 3.0)], fake([answer(4.0)]))["summary"]
    assert s["within_1"] == 1.0 and s["mae"] == 1.0
    s = ev.evaluate_model([row("a", 3.0)], fake([answer(4.5)]))["summary"]
    assert s["within_1"] == 0.0


def test_no_model_sees_the_gold_label():
    seen = []

    def ask(messages, fmt):
        seen.append((messages, fmt))
        return answer(3.0), 0.0

    ev.evaluate_model([row("a", 3.0)], ask)
    msgs, fmt = seen[0]
    assert len(msgs) == 2 and [m["role"] for m in msgs] == ["system", "user"]
    assert '"reason": "r"' not in json.dumps(msgs)  # the human's reason is not in the prompt
    assert "enum" not in json.dumps(fmt)  # no decoder constraint that only some models get


def test_the_hosted_call_is_not_marked_as_a_fallback():
    import httpx

    sent = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent.append(json.loads(req.content))
        return httpx.Response(200, json={"content": answer(3.0), "cost_usd": 0.001})

    ask = ev.m5_ask("http://tools", "openai/gpt-oss-120b",
                    transport=httpx.MockTransport(handler))
    ask([{"role": "user", "content": "x"}], {})
    assert sent[0]["fallback"] is False and sent[0]["role"] == "scorer"


def test_abstention_agreement_counts_null_with_null():
    rows = [row("a", None), row("b", 3.0), row("c", None)]
    res = ev.evaluate_model(rows, fake([answer(None, []), answer(None, []), answer(2.0)]))
    assert res["summary"]["abstain_agreement"] == round(1 / 3, 3)


def test_cost_and_worst_misses():
    rows = [row("a", 1.0), row("b", 5.0), row("c", 3.0)]
    res = ev.evaluate_model(rows, fake([answer(1.0), answer(0.5), answer(3.5)], cost=0.001))
    assert res["summary"]["cost_per_score_usd"] == 0.001
    assert [m["idea_id"] for m in ev.worst_misses(res["details"], 2)] == ["b", "c"]


def test_a_prompt_with_the_rubric_anchors_is_sent():
    seen = []

    def ask(messages, fmt):
        seen.append(messages)
        return answer(3.0), 0.0

    ev.evaluate_model([row("a", 3.0)], ask)
    assert "Anchors:" in seen[0][0]["content"] and "IDEA: T: S" in seen[0][1]["content"]


def test_refuses_unchecked_rows_and_unknown_specs(tmp_path):
    p = tmp_path / "test.jsonl"
    r = row("a", 3.0)
    r["checked_by"] = None
    p.write_text(json.dumps(r) + "\n")
    with pytest.raises(SystemExit, match="hand-checked"):
        ev.main(["--test", str(p), "--model", "x=ollama:m", "--out", str(tmp_path / "o")])
    with pytest.raises(SystemExit, match="ollama:<name>"):
        ev.make_ask("groq:x", "http://o", None)
    with pytest.raises(SystemExit, match="--m5-url"):
        ev.make_ask("m5:x", "http://o", None)


def test_main_writes_results_and_a_table(tmp_path, monkeypatch):
    p = tmp_path / "test.jsonl"
    p.write_text(json.dumps(row("a", 3.0)) + "\n")
    monkeypatch.setattr(ev, "make_ask", lambda spec, o, m: fake([answer(3.0)]))
    out = tmp_path / "o"
    assert ev.main(["--test", str(p), "--model", "base=ollama:x", "--out", str(out)]) == 0
    assert "| base | 1 |" in (out / "table.md").read_text()
    saved = json.loads((out / "results.json").read_text())
    assert saved["base"]["summary"]["mae"] == 0.0


def test_train_overlap_is_refused(tmp_path):
    test = tmp_path / "test.jsonl"
    test.write_text(json.dumps(row("a", 3.0)) + "\n")
    train = tmp_path / "train.jsonl"
    train.write_text(json.dumps({"idea_id": "a"}) + "\n" + json.dumps({"idea_id": "z"}) + "\n")
    with pytest.raises(SystemExit, match="also in"):
        ev.main(["--test", str(test), "--train", str(train), "--model", "x=ollama:m",
                 "--out", str(tmp_path / "o")])
