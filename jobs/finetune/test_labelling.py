"""Tests for build_dataset.py, features.py and label_with_ollama.py (no database, no model)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import build_dataset as bd
import label_with_ollama as lw
import pytest
from scoring import features as feats

RUBRICS = lw.load_rubrics(lw.RUBRICS)
PROMPT = lw.load_prompt(lw.LABELLER_PROMPT)


def _card(i: int, product: bool = True) -> dict[str, Any]:
    return {
        "id": f"card_{i:012x}",
        "name": f"Tool {i}",
        "is_product": product,
        "is_complaint": not product,
        "summary": f"A long enough summary for product number {i} about invoices",
        "problem": f"People keep losing invoices and chasing late payments, case {i}",
        "customer": "freelancers",
    }


def _search(cards: list[dict[str, Any]]) -> bd.Search:
    def search(_q: str, k: int) -> list[dict[str, Any]]:
        return [
            {
                "evidence_id": f"{c['id']}#c0",
                "card_id": c["id"],
                "source": "hackernews",
                "quote": f"quote\nfrom {c['name']}",
            }
            for c in cards[:k]
        ]

    return search


PLAN = [{"name": "api", "size": "M"}, {"name": "ui", "size": "S"}]


def _plan(_idea: dict[str, Any], _evidence: list[dict[str, Any]]) -> list[dict[str, str]]:
    return PLAN


def _build(cards: list[dict[str, Any]], n: int, **kw: Any) -> list[dict[str, Any]]:
    kw.setdefault("components", _plan)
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
        json.dumps({"card_id": cards[0]["id"]})
        + "\n"
        + json.dumps({"idea": {"title": "Tool 1"}})
        + "\n",
        encoding="utf-8",
    )
    rows = _build(cards, 18, exclude=bd.excluded_ideas(tmp_path))
    used = {r["meta"]["card_id"] for r in rows}
    assert cards[0]["id"] not in used and cards[1]["id"] not in used


def test_short_cards_make_no_idea() -> None:
    assert bd.idea_from_card({**_card(1), "summary": "too short"}) is None
    assert bd.idea_from_card({**_card(2, product=False), "problem": "short"}) is None


def test_features_count_cards_not_chunks() -> None:
    ev = [
        {"id": "card_a#c0", "source": "github", "quote": "x", "is_complaint": True},
        {"id": "card_a#c1", "source": "github", "quote": "y"},
        {"id": "card_b#c0", "source": "hackernews", "quote": "z"},
    ]
    assert feats.evidence_counts(ev) == {"n_sources": 2, "n_platforms": 2, "complaint_count": 1}


def test_feasibility_features_use_the_profile() -> None:
    idea = {"title": "Android app", "summary": "uses machine learning and docker"}
    prof = {
        "skills": ["docker"],
        "hours_per_week": 10,
        "weeks_available": 8,
        "team_size": 2,
        "compute": "laptop",
    }
    f = feats.compute("feasibility", idea, [], {}, prof, PLAN)
    assert f["available_hours"] == 160  # hours/week x weeks x team size
    assert f["components"] == ["api:M", "ui:S"]
    assert f["effort_hours"] == 36.4  # (20 + 8) x 1.3
    assert f["hours_margin"] == 0.77  # 1 - 36.4 / 160
    assert set(f["skills_to_learn"]) == {"android", "machine learning"}
    assert f["skill_overlap"] == pytest.approx(0.33)


def test_feasibility_features_refuse_a_missing_plan() -> None:
    with pytest.raises(ValueError, match="component list"):
        feats.compute("feasibility", {"title": "t", "summary": "s"}, [], {}, {})


def test_unknown_dimension_rejected() -> None:
    with pytest.raises(ValueError):
        feats.compute("vibes", {"title": "", "summary": ""}, [], {}, {})


IDS = ["card_a#c0", "card_b#c0"]


@pytest.mark.parametrize(
    ("answer", "score", "ids", "fixes"),
    [
        (
            {"score": 3.2, "confidence": 0.7, "evidence_ids": ["card_a#c0"], "reason": "r"},
            3.0,
            ["card_a#c0"],
            ["rounded_score"],
        ),
        (
            {"score": 4, "confidence": 0.7, "evidence_ids": ["made_up#c1"], "reason": "r"},
            None,
            [],
            ["dropped_unknown_ids", "score_without_ids_to_abstain"],
        ),
        (
            {"score": 9, "confidence": 2, "evidence_ids": IDS, "reason": "r"},
            5.0,
            IDS,
            ["rounded_score"],
        ),
        (
            {"score": None, "confidence": 0.2, "evidence_ids": [], "reason": "off-topic"},
            None,
            [],
            [],
        ),
    ],
)
def test_check_repairs_labels(
    answer: dict[str, Any], score: float | None, ids: list[str], fixes: list[str]
) -> None:
    label, got = lw.check(json.dumps(answer), IDS)
    assert (label["score"], label["evidence_ids"], got) == (score, ids, fixes)
    assert 0 <= label["confidence"] <= 1


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "[1]",
        ('{"score": "high", "confidence": 1, "evidence_ids": [], "reason": "r"}'),
        ('{"score": 1, "confidence": 0.5, "evidence_ids": ["card_a#c0"], "reason": " "}'),
    ],
)
def test_check_rejects_unusable_answers(raw: str) -> None:
    with pytest.raises((ValueError, TypeError)):
        lw.check(raw, IDS)


def _row(i: int, dim: str = "demand_pain") -> dict[str, Any]:
    return {
        "idea_id": f"idea_{i}",
        "dimension": dim,
        "rubric_version": f"{dim}@v1",
        "idea": {"title": "T", "summary": "S"},
        "features": {},
        "evidence": [{"id": "card_a#c0", "source": "github", "quote": "q"}],
    }


def test_run_is_resume_safe_and_retries_once(tmp_path: Path) -> None:
    calls: list[int] = []
    good = json.dumps({"score": 2, "confidence": 0.5, "evidence_ids": ["card_a#c0"], "reason": "r"})

    def chat(msgs: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        calls.append(1)
        assert fmt["properties"]["evidence_ids"]["items"]["enum"] == ["card_a#c0"]
        assert "Anchors:" in msgs[0]["content"]
        return "garbage" if len(calls) == 1 else good

    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    rows = [_row(1), _row(2)]
    assert lw.run(rows, RUBRICS, chat, out, err, "test", PROMPT, log=lambda _m: None) == 2
    assert len(calls) == 3  # first row retried once
    assert lw.run(rows, RUBRICS, chat, out, err, "test", PROMPT, log=lambda _m: None) == 0
    labelled = [json.loads(x) for x in out.read_text().splitlines()]
    assert [r["label"]["score"] for r in labelled] == [2.0, 2.0]
    assert all(r["checked_by"] is None and r["label_source"] == "test" for r in labelled)
    assert all(r["labeller_prompt_version"] == "labeller@v1" for r in labelled)


def test_failing_row_goes_to_errors_not_dataset(tmp_path: Path) -> None:
    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    n = lw.run(
        [_row(1)], RUBRICS, lambda _m, _f: "nope", out, err, "t", PROMPT, log=lambda _m: None
    )
    assert n == 0 and out.read_text() == ""
    assert "error" in json.loads(err.read_text())


def test_every_dimension_has_a_rubric_prompt() -> None:
    for dim in bd.DIMENSIONS:
        text = lw.rubric_text(RUBRICS[f"{dim}@v1"])
        assert all(f"{lvl}:" in text for lvl in range(6))


def _labelled(i: int) -> dict[str, Any]:
    return {
        **_row(i),
        "label": {
            "score": 3.0,
            "confidence": 0.6,
            "evidence_ids": ["card_a#c0"],
            "reason": "draft",
        },
    }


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
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import review_cli as rc

    out = tmp_path / "c.jsonl"
    ask = _answers(
        "e",
        "4",
        "made_up#c0",  # id not in the evidence: asked again
        "4",
        "-",  # score with no ids: asked again
        "2",
        "card_a#c0",
        "fixed",
        "0.9",
    )  # valid
    assert rc.review([_labelled(1)], RUBRICS, "x", out, ask=ask, say=lambda _m: None) == 1
    label = json.loads(out.read_text())["label"]
    assert label == {
        "score": 2.0,
        "confidence": 0.9,
        "evidence_ids": ["card_a#c0"],
        "reason": "fixed",
    }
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

        rows = bd.build(
            cards, 5, seed, search, lambda _t, _i: {}, lambda _ids: set(), components=_plan
        )
        assert rows and all(r["meta"]["weak_evidence"] for r in rows)
        for r, q in zip(rows, queries, strict=True):
            assert not q.startswith(r["idea"]["title"] + "."), (seed, r["idea"]["title"])


def test_training_rows_carry_the_rubric_anchors(tmp_path: Path) -> None:
    import prompt

    assert "Anchors:" in prompt.anchors_for("risk@v1")
    assert prompt.anchors_for("smoke@v0") == ""
    msgs = prompt.to_chat_row(_labelled(1))["messages"]
    assert "Anchors:" in msgs[0]["content"] and msgs[-1]["role"] == "assistant"


# ---------- review of #26 ----------


@pytest.mark.parametrize(
    ("text", "words", "want"),
    [
        ("google sheets javascript apiary", feats.SKILLS, ["javascript"]),  # not go/java/api
        ("taxonomy of minority tradingcards", feats.REGULATED, []),  # not tax/minor/trading
        (
            "built in golang and java with c++ and ci/cd",
            feats.SKILLS,
            ["ci/cd", "golang", "java", "c++"],
        ),
        ("two apis", feats.SKILLS, ["api"]),  # plural
        (
            "diagnosis for kids, taxes, a therapist",
            feats.REGULATED,
            ["diagnos", "therap", "tax", "kid"],
        ),  # stems and plurals
        ("let's go to market and investigate cryptography", feats.SKILLS + feats.REGULATED, []),
        ("investors in cryptocurrencies", feats.REGULATED, ["investor", "cryptocurrenc"]),
        ("share on facebook", ("face",), []),
        ("users who face this problem", feats.PERSONAL_DATA["biometric"], []),
        ("unlock with face id", feats.PERSONAL_DATA["biometric"], ["face id"]),
    ],
)
def test_keywords_match_whole_words(text: str, words: tuple[str, ...], want: list[str]) -> None:
    assert feats._hits(text, words) == want


def test_skills_to_learn_has_no_substring_hits() -> None:
    idea = {"title": "Google Sheets add-on", "summary": "javascript tool for apiary owners"}
    f = feats.skills(idea, {"skills": ["javascript"]})
    assert f["skills_to_learn"] == [] and f["skill_overlap"] == 1.0


def test_retry_sends_the_validation_error_back(tmp_path: Path) -> None:
    seen: list[list[dict[str, str]]] = []
    good = json.dumps({"score": 2, "confidence": 0.5, "evidence_ids": ["card_a#c0"], "reason": "r"})

    def chat(msgs: list[dict[str, str]], _fmt: dict[str, Any]) -> str:
        seen.append(msgs)
        return "not json" if len(seen) == 1 else good

    lw.run(
        [_row(1)], RUBRICS, chat, tmp_path / "l", tmp_path / "e", "t", PROMPT, log=lambda _m: None
    )
    assert len(seen) == 2 and len(seen[1]) == len(seen[0]) + 2
    assert seen[1][-2] == {"role": "assistant", "content": "not json"}
    assert "rejected by the validator" in seen[1][-1]["content"]
    assert "JSONDecodeError" in seen[1][-1]["content"]


def test_transport_failures_are_not_marked_done_and_stop_the_run(tmp_path: Path) -> None:
    def down(_m: list[dict[str, str]], _f: dict[str, Any]) -> str:
        raise lw.ChatError("ReadTimeout")

    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    rows = [_row(i) for i in range(8)]
    with pytest.raises(lw.ChatError):
        lw.run(rows, RUBRICS, down, out, err, "t", PROMPT, log=lambda _m: None)
    assert out.read_text() == "" and err.read_text() == ""  # a rerun retries every row


def test_one_transport_failure_skips_only_that_row(tmp_path: Path) -> None:
    good = json.dumps({"score": 1, "confidence": 0.5, "evidence_ids": ["card_a#c0"], "reason": "r"})
    calls: list[int] = []

    def flaky(_m: list[dict[str, str]], _f: dict[str, Any]) -> str:
        calls.append(1)
        if len(calls) == 1:
            raise lw.ChatError("HTTPStatusError: 500")
        return good

    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    assert (
        lw.run([_row(1), _row(2)], RUBRICS, flaky, out, err, "t", PROMPT, log=lambda _m: None) == 1
    )
    assert err.read_text() == ""
    assert (
        lw.run([_row(1), _row(2)], RUBRICS, flaky, out, err, "t", PROMPT, log=lambda _m: None) == 1
    )  # the failed row is retried on the rerun


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (200, {"error": "model not found"}, "KeyError"),  # no "message" in the body
        (500, {"error": "boom"}, "HTTPStatusError"),
        (200, "not json", "JSONDecodeError"),
    ],
)
def test_ollama_chat_turns_transport_errors_into_chat_errors(
    status: int, body: Any, error: str
) -> None:
    httpx = pytest.importorskip("httpx")

    def handler(_req: Any) -> Any:
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    chat = lw.ollama_chat("http://ollama.test", "m", 1.0, transport=httpx.MockTransport(handler))
    with pytest.raises(lw.ChatError, match=error):
        chat([{"role": "user", "content": "x"}], {})


def test_each_row_uses_its_own_rubric_version(tmp_path: Path) -> None:
    out, err = tmp_path / "l.jsonl", tmp_path / "e.jsonl"
    row = {**_row(1, "risk"), "rubric_version": "risk@v9"}
    lw.run([row], RUBRICS, lambda _m, _f: "{}", out, err, "t", PROMPT, log=lambda _m: None)
    assert "no rubric file for 'risk@v9'" in json.loads(err.read_text())["error"]


def test_labelled_set_matches_normalised_titles(tmp_path: Path) -> None:
    cards = [_card(i) for i in range(10)]
    (tmp_path / "set.jsonl").write_text(
        json.dumps({"idea": {"title": "  TOOL-3! "}}) + "\n", encoding="utf-8"
    )
    stats: dict[str, int] = {}
    rows = _build(cards, 10, exclude=bd.excluded_ideas(tmp_path), stats=stats)
    assert cards[3]["id"] not in {r["meta"]["card_id"] for r in rows}
    assert stats["excluded"] == 1


def test_same_product_twice_becomes_one_idea() -> None:
    cards = [_card(i) for i in range(10)]
    cards[5] = {**cards[5], "name": "tool 2"}  # same product as card 2, another card id
    stats: dict[str, int] = {}
    rows = _build(cards, 10, stats=stats)
    used = {r["meta"]["card_id"] for r in rows}
    assert cards[2]["id"] in used and cards[5]["id"] not in used
    assert stats["duplicate_titles"] == 1


def test_build_refuses_a_missing_labelled_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KB_DATABASE_URL", "postgresql://kb")
    with pytest.raises(SystemExit) as exc:
        bd.main(
            [
                "--kb-url",
                "http://kb",
                "--out",
                str(tmp_path / "r.jsonl"),
                "--labelled-dir",
                str(tmp_path / "missing"),
            ]
        )
    assert exc.value.code == 2


def test_build_needs_the_dsn_in_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("KB_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit):
        bd.main(["--kb-url", "http://kb", "--out", str(tmp_path / "r.jsonl"), "--no-labelled-set"])


def _done(i: int, dim: str, score: float | None, **kw: Any) -> dict[str, Any]:
    return {
        **_labelled(i),
        "dimension": dim,
        "rubric_version": f"{dim}@v1",
        "label": {
            "score": score,
            "confidence": 0.5,
            "evidence_ids": [] if score is None else ["card_a#c0"],
            "reason": "r",
        },
        "meta": {"card_id": f"card_{i}"},
        **kw,
    }


def test_split_puts_checked_ideas_only_in_test() -> None:
    import split as sp

    labelled = [_done(i, d, 3.0) for i in range(6) for d in ("risk", "learning")]
    checked = [_done(2, "risk", 1.0, checked_by="MTH99910", corrected=True)]
    train, test, report = sp.split(labelled, checked)
    assert [r["idea_id"] for r in test] == ["idea_2"]
    assert "idea_2" not in {r["idea_id"] for r in train}  # both dimensions of idea 2 left out
    assert report["dropped_same_idea_as_test"] == 2 and report["train_rows"] == 10
    assert "risk:3" not in report["train_missing_cells"]
    assert "risk:abstain" in report["train_missing_cells"]


def test_split_drops_labelled_set_ideas_and_refuses_checked_rows_in_training() -> None:
    import split as sp

    labelled = [_done(i, "risk", 2.0) for i in range(4)]
    train, _, report = sp.split(labelled, [], (set(), {"t"}))  # every title is "T"
    assert train == [] and report["dropped_labelled_set"] == 4
    with pytest.raises(ValueError, match="checked row"):
        sp.split([_done(1, "risk", 2.0, checked_by="x")], [])


def test_split_cli_writes_chat_train_rows_and_raw_test_rows(tmp_path: Path) -> None:
    import split as sp

    lab, chk = tmp_path / "l.jsonl", tmp_path / "c.jsonl"
    lab.write_text("".join(json.dumps(_done(i, "risk", 2.0)) + "\n" for i in range(3)))
    chk.write_text(json.dumps(_done(0, "risk", 1.0, checked_by="x")) + "\n")
    args = [
        "--labelled",
        str(lab),
        "--checked",
        str(chk),
        "--out",
        str(tmp_path),
        "--no-labelled-set",
    ]
    assert sp.main([*args, "--min-test", "2"]) == 1  # too few checked rows: nothing written
    assert not (tmp_path / "train.jsonl").exists()
    assert sp.main([*args, "--min-test", "1"]) == 0
    train = [json.loads(x) for x in (tmp_path / "train.jsonl").read_text().splitlines()]
    assert {r["idea_id"] for r in train} == {"idea_1", "idea_2"}
    assert all(r["checked_by"] is None and "messages" in r for r in train)
    test = json.loads((tmp_path / "test.jsonl").read_text())
    assert test["checked_by"] == "x" and test["label"]["score"] == 1.0


@pytest.mark.parametrize("bad", ["inf", "nan", "1e309"])
def test_review_rejects_non_finite_scores(bad: str) -> None:
    # The range check already rejects inf and nan before int(v * 2) runs, so no OverflowError.
    import review_cli as rc

    with pytest.raises(ValueError):
        rc.parse_score(bad)


def test_review_ignores_blank_ids_in_a_list(tmp_path: Path) -> None:
    import review_cli as rc

    row = {
        **_labelled(1),
        "evidence": [
            {"id": "card_a#c0", "source": "s", "quote": "q"},
            {"id": "card_b#c0", "source": "s", "quote": "q"},
        ],
    }
    ask = _answers("e", "2", "card_a#c0, ,card_b#c0", "", "")
    assert rc.review([row], RUBRICS, "x", tmp_path / "c.jsonl", ask=ask, say=lambda _m: None) == 1
    label = json.loads((tmp_path / "c.jsonl").read_text())["label"]
    assert label["evidence_ids"] == ["card_a#c0", "card_b#c0"]


def test_complaint_idea_template_adds_no_feature_keywords() -> None:
    # The template's own words must not trigger a feature (it once said "who face ...").
    idea = bd.idea_from_card(
        {**_card(1, product=False), "problem": "x" * 40, "name": "y", "customer": "people"}
    )
    assert idea is not None
    blank = {"title": "", "summary": ""}
    prof = {"skills": [], "hours_per_week": 1, "weeks_available": 1, "compute": "laptop"}
    for dim in ("risk", "feasibility"):
        want = feats.compute(dim, blank, [], {}, prof, PLAN)
        assert feats.compute(dim, idea, [], {}, prof, PLAN) == want


def test_fix_prefix_does_not_hide_a_labelled_set_idea() -> None:
    import split as sp

    # Re-review of #26: complaint ideas are titled "Fix: <name>" and slipped past title match.
    row = {"idea": {"title": "Fix: Slow lab booking"}, "meta": {"card_id": "card_x"}}
    assert sp.in_labelled_set(row, (set(), {bd.norm_title("Slow lab booking")}))
    named = {"idea": {"title": "A pitch"}, "meta": {"card_id": "c", "card_name": "LabSlot"}}
    assert sp.in_labelled_set(named, (set(), {"labslot"}))
    assert bd.norm_title("Fix Everything") == "fix everything"  # only the "Fix:" prefix goes


def test_split_cli_reads_one_checked_file_per_reviewer(tmp_path: Path) -> None:
    import split as sp

    lab = tmp_path / "l.jsonl"
    lab.write_text("".join(json.dumps(_done(i, "risk", 2.0)) + "\n" for i in range(4)))
    files = []
    for i, who in ((0, "a"), (1, "b")):
        f = tmp_path / f"checked-{who}.jsonl"
        f.write_text(json.dumps(_done(i, "risk", 1.0, checked_by=who)) + "\n")
        files.append(str(f))
    assert (
        sp.main(
            [
                "--labelled",
                str(lab),
                "--checked",
                *files,
                "--out",
                str(tmp_path),
                "--no-labelled-set",
                "--min-test",
                "2",
            ]
        )
        == 0
    )
    test = (tmp_path / "test.jsonl").read_text().splitlines()
    assert {json.loads(x)["checked_by"] for x in test} == {"a", "b"}


@pytest.mark.parametrize("dim", bd.DIMENSIONS)
def test_features_match_the_rubric_features_list(dim: str) -> None:
    # The scorer's FEATURES line must carry what its rubric's anchors refer to, and nothing
    # the rubric says to ignore (the missing effort_hours showed up only on the real data).
    analyst = {
        "n_competitors": 1,
        "max_similarity": 0.8,
        "nearest_product": {"name": "X"},
        "niche_label": "flat",
        "trend_growth": 0.0,
    }
    prof = {
        "skills": [],
        "hours_per_week": 1,
        "weeks_available": 1,
        "compute": "laptop",
        "goal": "portfolio",
        "interests": [],
    }
    got = set(feats.compute(dim, {"title": "t", "summary": "s"}, [], analyst, prof, PLAN))
    assert got == set(RUBRICS[f"{dim}@v1"]["features"])


# ---------- decision 0008: the component step and the margin ----------


def test_effort_margin_and_available_hours() -> None:
    from scoring import components as comp

    cfg = comp.load_effort()
    big = [{"name": "x", "size": "XL"}, {"name": "y", "size": "L"}]
    assert comp.effort_hours(big, cfg) == 175.5  # (90 + 45) x 1.3
    assert (
        comp.available_hours({"hours_per_week": 10, "weeks_available": 12, "team_size": 2}) == 240
    )
    assert comp.available_hours({"hours_per_week": 10, "weeks_available": 12}) == 120
    assert comp.hours_margin(72.8, 240) == 0.7
    assert comp.hours_margin(494.0, 120) == -3.12  # over the hours: the gate's NO-GO
    assert comp.hours_margin(10.0, 0) is None


@pytest.mark.parametrize(
    ("raw", "ok"),
    [
        ('{"components": [{"name": "Auth: login", "size": "m"}]}', True),
        ('{"components": []}', False),
        ('{"components": [{"name": "x", "size": "HUGE"}]}', False),
        ('{"components": [{"name": "", "size": "S"}]}', False),
        ('{"components": "none"}', False),
        ("[1, 2]", False),
        ('{"components": [{"name": "x", "size": "S"}] }', True),
    ],
)
def test_component_check(raw: str, ok: bool) -> None:
    from scoring import components as comp

    cfg = comp.load_effort()
    if ok:
        got = comp.check(raw, cfg)
        assert all(":" not in c["name"] and c["size"] in cfg["sizes"] for c in got)
    else:
        with pytest.raises((ValueError, TypeError)):
            comp.check(raw, cfg)


def test_component_check_caps_the_list() -> None:
    from scoring import components as comp

    cfg = comp.load_effort()
    many = json.dumps({"components": [{"name": f"c{i}", "size": "S"} for i in range(13)]})
    with pytest.raises(ValueError, match="more than 12"):
        comp.check(many, cfg)


def test_component_step_retries_once_with_the_error() -> None:
    from scoring import components as comp

    cfg, prompt_doc = comp.load_effort(), comp.load_prompt()
    seen: list[list[dict[str, str]]] = []

    def chat(msgs: list[dict[str, str]], fmt: dict[str, Any]) -> str:
        seen.append(msgs)
        assert fmt["properties"]["components"]["items"]["properties"]["size"]["enum"]
        return "nope" if len(seen) == 1 else '{"components": [{"name": "api", "size": "M"}]}'

    idea = {"title": "T", "summary": "S"}
    ev = [{"id": "card_a#c0", "source": "github", "quote": "q\nline two"}]
    assert comp.list_components(idea, ev, chat, prompt_doc, cfg) == [{"name": "api", "size": "M"}]
    assert len(seen) == 2 and "rejected by the validator" in seen[1][-1]["content"]
    assert "(github) q line two" in seen[0][1]["content"]  # the quote is collapsed to one line

    def bad(_m: list[dict[str, str]], _f: dict[str, Any]) -> str:
        return "still nope"

    with pytest.raises(ValueError):
        comp.list_components(idea, ev, bad, prompt_doc, cfg)


def test_feasibility_rows_carry_the_plan_and_skip_cards_whose_step_fails() -> None:
    cards = [_card(i) for i in range(40)]
    calls: list[int] = []

    def flaky(idea: dict[str, Any], ev: list[dict[str, Any]]) -> list[dict[str, str]]:
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("unusable")
        return _plan(idea, ev)

    stats: dict[str, int] = {}
    rows = _build(cards, 12, components=flaky, stats=stats)
    assert len(rows) == 12 and stats["component_failures"] == 1
    feas = [r for r in rows if r["dimension"] == "feasibility"]
    assert feas and all(r["meta"]["components"] == PLAN for r in feas)
    assert all(r["features"]["effort_hours"] == 36.4 for r in feas)
    assert all(r["meta"]["components"] is None for r in rows if r["dimension"] != "feasibility")
    with pytest.raises(ValueError, match="component step"):
        bd.build(cards, 12, 7, _search(cards), lambda _t, _i: {}, lambda _ids: set())


def test_rubric_examples_agree_with_the_code_that_computes_features() -> None:
    # The feasibility examples teach the labeller numbers; recompute them with the real
    # functions so the rubric, the checker and features.py can't drift apart.
    from scoring import components as comp

    cfg = comp.load_effort()
    for ex in RUBRICS["feasibility@v1"]["examples"]:
        f, prof = ex["input"]["features"], ex["input"]["profile"]
        plan = [{"name": c.rsplit(":", 1)[0], "size": c.rsplit(":", 1)[1]} for c in f["components"]]
        assert f["effort_hours"] == comp.effort_hours(plan, cfg), ex["level"]
        assert f["available_hours"] == comp.available_hours(prof), ex["level"]
        assert f["hours_margin"] == comp.hours_margin(f["effort_hours"], f["available_hours"])
        assert f["profile_compute"] == prof["compute"]
        if f["skills_needed"] is not None:
            known = {x.lower() for x in prof["skills"]}
            assert set(f["skills_needed"]) - set(f["skills_to_learn"]) <= known, ex["level"]
