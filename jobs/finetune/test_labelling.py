"""Tests for build_dataset.py, features.py and label_with_ollama.py (no database, no model)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import build_dataset as bd
import features as feats
import label_with_ollama as lw

RUBRICS = lw.load_rubrics(lw.RUBRICS)


def _card(i: int, product: bool = True) -> dict[str, Any]:
    return {"id": f"card_{i:012x}", "name": f"Tool {i}", "is_product": product,
            "is_complaint": not product,
            "summary": f"A long enough summary for product number {i} about invoices",
            "problem": f"People keep losing invoices and chasing late payments, case {i}",
            "customer": "freelancers"}


def _search(cards: list[dict[str, Any]]) -> bd.Search:
    def search(_q: str, k: int) -> list[dict[str, Any]]:
        return [{"evidence_id": f"{c['id']}#c0", "card_id": c["id"], "source": "hackernews",
                 "quote": f"quote\nfrom {c['name']}"} for c in cards[:k]]
    return search


def _build(cards: list[dict[str, Any]], n: int, **kw: Any) -> list[dict[str, Any]]:
    return bd.build(cards, n, 7, _search(cards), lambda _t, _i: {}, lambda _ids: set(), **kw)


def test_build_spreads_dimensions_and_drops_own_card() -> None:
    cards = [_card(i, product=i % 2 == 0) for i in range(30)]
    rows = _build(cards, 12)
    assert len(rows) == 12
    assert {r["dimension"] for r in rows} == set(bd.DIMENSIONS)
    for r in rows:
        assert r["meta"]["card_id"] not in {e["id"].split("#")[0] for e in r["evidence"]}
        assert bd.MIN_EVIDENCE <= len(r["evidence"]) <= bd.MAX_EVIDENCE
        assert all("\n" not in e["quote"] for e in r["evidence"])


def test_build_is_deterministic() -> None:
    cards = [_card(i) for i in range(20)]
    assert _build(cards, 6) == _build(cards, 6)


def test_labelled_set_ideas_are_excluded(tmp_path: Path) -> None:
    cards = [_card(i) for i in range(20)]
    (tmp_path / "set.jsonl").write_text(
        json.dumps({"card_id": cards[0]["id"]}) + "\n"
        + json.dumps({"idea": {"title": "Tool 1"}}) + "\n", encoding="utf-8")
    rows = _build(cards, 18, exclude=bd.excluded_ideas(tmp_path))
    used = {r["meta"]["card_id"] for r in rows}
    assert cards[0]["id"] not in used and cards[1]["id"] not in used


def test_short_cards_make_no_idea() -> None:
    assert bd.idea_from_card({**_card(1), "summary": "too short"}) is None
    assert bd.idea_from_card({**_card(2, product=False), "problem": "short"}) is None


def test_features_count_cards_not_chunks() -> None:
    ev = [{"id": "card_a#c0", "source": "github", "quote": "x", "is_complaint": True},
          {"id": "card_a#c1", "source": "github", "quote": "y"},
          {"id": "card_b#c0", "source": "hackernews", "quote": "z"}]
    assert feats.evidence_counts(ev) == {"n_sources": 2, "n_platforms": 2, "complaint_count": 1}


def test_feasibility_features_use_the_profile() -> None:
    idea = {"title": "Android app", "summary": "uses machine learning and docker"}
    prof = {"skills": ["docker"], "hours_per_week": 10, "weeks_available": 8, "compute": "laptop"}
    f = feats.compute("feasibility", idea, [], {}, prof)
    assert f["available_hours"] == 80
    assert set(f["skills_to_learn"]) == {"android", "machine learning"}
    assert f["skill_overlap"] == pytest.approx(0.33)


def test_unknown_dimension_rejected() -> None:
    with pytest.raises(ValueError):
        feats.compute("vibes", {"title": "", "summary": ""}, [], {}, {})


IDS = ["card_a#c0", "card_b#c0"]


@pytest.mark.parametrize(
    ("answer", "score", "ids", "fixes"),
    [
        ({"score": 3.2, "confidence": 0.7, "evidence_ids": ["card_a#c0"], "reason": "r"},
         3.0, ["card_a#c0"], ["rounded_score"]),
        ({"score": 4, "confidence": 0.7, "evidence_ids": ["made_up#c1"], "reason": "r"},
         None, [], ["dropped_unknown_ids", "score_without_ids_to_abstain"]),
        ({"score": 9, "confidence": 2, "evidence_ids": IDS, "reason": "r"},
         5.0, IDS, ["rounded_score"]),
        ({"score": None, "confidence": 0.2, "evidence_ids": [], "reason": "off-topic"},
         None, [], []),
    ],
)
def test_check_repairs_labels(answer: dict[str, Any], score: float | None, ids: list[str],
                              fixes: list[str]) -> None:
    label, got = lw.check(json.dumps(answer), IDS)
    assert (label["score"], label["evidence_ids"], got) == (score, ids, fixes)
    assert 0 <= label["confidence"] <= 1


@pytest.mark.parametrize("raw", [
    "not json",
    "[1]",
    ('{"score": "high", "confidence": 1, "evidence_ids": [], "reason": "r"}'),
    ('{"score": 1, "confidence": 0.5, "evidence_ids": ["card_a#c0"], "reason": " "}'),
])
def test_check_rejects_unusable_answers(raw: str) -> None:
    with pytest.raises((ValueError, TypeError)):
        lw.check(raw, IDS)


def _row(i: int, dim: str = "demand_pain") -> dict[str, Any]:
    return {"idea_id": f"idea_{i}", "dimension": dim, "rubric_version": f"{dim}@v1",
            "idea": {"title": "T", "summary": "S"}, "features": {},
            "evidence": [{"id": "card_a#c0", "source": "github", "quote": "q"}]}


def test_run_is_resume_safe_and_retries_once(tmp_path: Path) -> None:
    calls: list[int] = []
    good = json.dumps({"score": 2, "confidence": 0.5, "evidence_ids": ["card_a#c0"],
                       "reason": "r"})

    def chat(msgs: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        calls.append(1)
        assert fmt["properties"]["evidence_ids"]["items"]["enum"] == ["card_a#c0"]
        assert "Anchors:" in msgs[0]["content"]
        return "garbage" if len(calls) == 1 else good

    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    rows = [_row(1), _row(2)]
    assert lw.run(rows, RUBRICS, chat, out, err, "test", log=lambda _m: None) == 2
    assert len(calls) == 3  # first row retried once
    assert lw.run(rows, RUBRICS, chat, out, err, "test", log=lambda _m: None) == 0
    labelled = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["label"]["score"] for r in labelled] == [2.0, 2.0]
    assert all(r["checked_by"] is None and r["label_source"] == "test" for r in labelled)


def test_failing_row_goes_to_errors_not_dataset(tmp_path: Path) -> None:
    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    n = lw.run([_row(1)], RUBRICS, lambda _m, _f: "nope", out, err, "t", log=lambda _m: None)
    assert n == 0 and out.read_text() == ""
    assert "error" in json.loads(err.read_text())


def test_every_dimension_has_a_rubric_prompt() -> None:
    for dim in bd.DIMENSIONS:
        text = lw.rubric_text(RUBRICS[dim])
        assert all(f"{lvl}:" in text for lvl in range(6))


def _labelled(i: int) -> dict[str, Any]:
    return {**_row(i), "label": {"score": 3.0, "confidence": 0.6,
                                 "evidence_ids": ["card_a#c0"], "reason": "draft"}}


def _answers(*xs: str) -> Any:
    it = iter(xs)
    return lambda _prompt: next(it)


def test_review_accept_edit_and_resume(tmp_path: Path) -> None:
    import review_cli as rc

    out = tmp_path / "c.jsonl"
    rows = [_labelled(1), _labelled(2), _labelled(3)]
    # row 1 accepted; row 2 edited (score 7 refused, then abstain with no ids); then quit
    ask = _answers("a", "e", "7", "abstain", "-", "", "", "q")
    assert rc.review(rows, RUBRICS, "MTH99910", out, ask=ask, say=lambda _m: None) == 2
    got = [json.loads(x) for x in out.read_text().splitlines()]
    assert [g["corrected"] for g in got] == [False, True]
    assert got[1]["label"]["score"] is None and got[1]["label"]["evidence_ids"] == []
    assert got[1]["draft_label"]["score"] == 3.0
    assert all(g["checked_by"] == "MTH99910" for g in got)
    # resume: only row 3 is left
    assert rc.review(rows, RUBRICS, "MTH99910", out, ask=_answers("a"), say=lambda _m: None) == 1


def test_review_refuses_foreign_ids_and_score_without_ids(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    import review_cli as rc

    out = tmp_path / "c.jsonl"
    ask = _answers("e",
                   "4", "made_up#c0",                   # id not in the evidence: asked again
                   "4", "-",                            # score with no ids: asked again
                   "2", "card_a#c0", "fixed", "0.9")    # valid
    assert rc.review([_labelled(1)], RUBRICS, "x", out, ask=ask, say=lambda _m: None) == 1
    label = json.loads(out.read_text())["label"]
    assert label == {"score": 2.0, "confidence": 0.9, "evidence_ids": ["card_a#c0"],
                     "reason": "fixed"}
    printed = capsys.readouterr().out
    assert "not in this row's evidence" in printed and "a score needs evidence ids" in printed


def test_weak_rows_query_another_idea(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bd, "WEAK_SHARE", 1.0)  # every row weak
    cards = [_card(i) for i in range(5)]
    for seed in range(10):
        queries: list[str] = []

        def search(q: str, k: int, seen: list[str] = queries) -> list[dict[str, Any]]:
            seen.append(q)
            return _search(cards)(q, k)

        rows = bd.build(cards, 5, seed, search, lambda _t, _i: {}, lambda _ids: set())
        assert rows and all(r["meta"]["weak_evidence"] for r in rows)
        for r, q in zip(rows, queries, strict=True):
            assert not q.startswith(r["idea"]["title"] + "."), (seed, r["idea"]["title"])


def test_training_rows_carry_the_rubric_anchors(tmp_path: Path) -> None:
    import prompt

    assert "Anchors:" in prompt.anchors_for("risk@v1")
    assert prompt.anchors_for("smoke@v0") == ""
    msgs = prompt.to_chat_row(_labelled(1))["messages"]
    assert "Anchors:" in msgs[0]["content"] and msgs[-1]["role"] == "assistant"
