"""check_sheet: row picking and the rules a filled sheet must pass (same as review_cli)."""

from __future__ import annotations

import check_sheet as cs
import pytest

DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
EV = [{"id": "card_aaaaaaaa#c0", "source": "github", "quote": "q1"},
      {"id": "card_bbbbbbbb#c1", "source": "reddit", "quote": "q2"}]


def row(i: int, dim: str, score: float | None = 3.0) -> dict:
    return {"idea_id": f"idea_{i}", "dimension": dim, "rubric_version": f"{dim}@v1",
            "idea": {"title": "T", "summary": "S"}, "features": {}, "evidence": EV,
            "label": {"score": score, "confidence": 0.8,
                      "evidence_ids": ["card_aaaaaaaa#c0"] if score is not None else [],
                      "reason": "draft"}}


def rows(n: int = 120) -> list[dict]:
    return [row(i, DIMS[i % 6], [None, 2.0, 4.0, 3.0][i % 4]) for i in range(n)]


def test_pick_spreads_over_dimensions_starts_late_and_is_repeatable():
    r = rows()
    got = cs.pick(r, 30, start=60)
    assert len(got) == 30
    assert {x["dimension"] for x in got} == set(DIMS)
    assert all(int(x["idea_id"].split("_")[1]) >= 60 for x in got)
    assert [x["idea_id"] for x in got] == [x["idea_id"] for x in cs.pick(r, 30, start=60)]
    assert len({x["label"]["score"] for x in got}) > 1  # abstentions and scores mixed


def sheet(row_: dict, **fill) -> dict:
    return {"#": 1, "idea_id": row_["idea_id"], "dimension": row_["dimension"], **fill}


def test_accept_keeps_the_draft_and_marks_who_checked():
    r = row(1, "risk")
    recs, problems = cs.apply_sheet([r], [sheet(r, Decision="accept")], "me")
    assert problems == [] and recs[0]["label"] == r["label"]
    assert recs[0]["checked_by"] == "me" and recs[0]["corrected"] is False
    assert recs[0]["draft_label"] == r["label"]


def test_empty_decision_is_skipped_and_edit_changes_only_what_is_filled():
    r = row(1, "risk")
    recs, _ = cs.apply_sheet([r], [sheet(r)], "me")
    assert recs == []
    recs, problems = cs.apply_sheet([r], [sheet(r, Decision="edit", Score=4.5,
                                                Reason="  better  reason ")], "me")
    assert problems == [] and recs[0]["corrected"] is True
    assert recs[0]["label"] == {"score": 4.5, "confidence": 0.8,
                                "evidence_ids": ["card_aaaaaaaa#c0"], "reason": "better reason"}


@pytest.mark.parametrize("fill,msg", [
    ({"Score": 3.3}, "steps of 0.5"),
    ({"Score": 7}, "steps of 0.5"),
    ({"Evidence ids": "card_zzzzzzzz#c9"}, "not in this row's evidence"),
    ({"Evidence ids": "-"}, "needs evidence ids"),
    ({"Confidence": 1.5}, "confidence"),
    ({"Decision": "maybe"}, "accept or edit"),
])
def test_rule_breaks_are_listed_and_not_written(fill, msg):
    r = row(1, "risk")
    recs, problems = cs.apply_sheet([r], [sheet(r, **{"Decision": "edit", **fill})], "me")
    assert recs == [] and msg in problems[0]


def test_abstain_needs_no_ids_and_clears_them():
    r = row(1, "risk")
    recs, problems = cs.apply_sheet([r], [sheet(r, Decision="edit", Score="abstain")], "me")
    assert problems == [] and recs[0]["label"]["score"] is None
    assert recs[0]["label"]["evidence_ids"] == []


def test_the_sheet_round_trips_through_a_real_workbook(tmp_path):
    pytest.importorskip("openpyxl")  # a test extra in pyproject.toml, so CI runs this
    from label_with_ollama import RUBRICS
    from openpyxl import load_workbook
    from review_cli import load_rubrics

    r = rows()
    out = tmp_path / "s.xlsx"
    n = cs.make(r, out, 30, 60, load_rubrics(RUBRICS), set())
    assert n == 30
    wb = load_workbook(out)
    ws = wb["Check"]
    assert [c.value for c in ws[1]][-5:] == cs.FILL
    ws["L2"] = "accept"
    wb.save(out)
    recs, problems = cs.apply_sheet(r, cs.read_sheet(out), "me")
    assert len(recs) == 1 and problems == []


def test_a_quote_that_looks_like_a_formula_is_stored_as_text(tmp_path):
    pytest.importorskip("openpyxl")
    from label_with_ollama import RUBRICS
    from openpyxl import load_workbook
    from review_cli import load_rubrics

    r = rows(12)
    r[7]["evidence"] = [{"id": "card_aaaaaaaa#c0", "source": "github",
                         "quote": '=HYPERLINK("http://x","click")'}]
    r[7]["label"]["reason"] = "=1+1"
    r[7]["idea"]["title"] = "@SUM(A1)"
    out = tmp_path / "s.xlsx"
    cs.make(r, out, 12, 0, load_rubrics(RUBRICS), set())
    ws = load_workbook(out)["Check"]
    kinds = {c.data_type for row in ws.iter_rows(min_row=2) for c in row if c.value}
    assert "f" not in kinds
    hit = [c for row in ws.iter_rows(min_row=2) for c in row
           if isinstance(c.value, str) and "HYPERLINK" in c.value]
    assert hit and hit[0].data_type == "s"


def test_a_sheet_without_the_number_column_still_reports_problems():
    r = row(1, "risk")
    recs, problems = cs.apply_sheet([r], [{"idea_id": "idea_1", "dimension": "risk",
                                           "Decision": "edit", "Score": 9}], "me")
    assert recs == [] and "steps of 0.5" in problems[0]
