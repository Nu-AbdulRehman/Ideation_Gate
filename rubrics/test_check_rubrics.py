"""Tests for check_rubrics.py: the real rubrics pass, and each broken variant is caught."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from check_rubrics import check_dir

HERE = Path(__file__).parent


def test_repo_rubrics_pass() -> None:
    assert check_dir(HERE) == []


def test_cli_exit_code() -> None:
    import subprocess
    import sys

    ok = subprocess.run([sys.executable, str(HERE / "check_rubrics.py")], check=False)
    assert ok.returncode == 0


def _copy(tmp_path: Path) -> Path:
    for f in HERE.glob("*@v*.yaml"):
        shutil.copy(f, tmp_path / f.name)
    return tmp_path


def _edit(path: Path, change: Any) -> None:
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(doc)
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")


def _first(doc: dict[str, Any], level: Any) -> dict[str, Any]:
    return next(ex for ex in doc["examples"] if ex["level"] == level)


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("missing anchor", lambda d: d["anchors"].pop(3), "no anchor for level 3"),
        (
            "missing example level",
            lambda d: d.__setitem__("examples", [e for e in d["examples"] if e["level"] != 0]),
            "no worked example for level 0",
        ),
        (
            "invented evidence id",
            lambda d: _first(d, 4)["expected"]["evidence_ids"].append("made_up#c9"),
            "cites ids not in its evidence",
        ),
        (
            "score without evidence",
            lambda d: _first(d, 2)["expected"].__setitem__("evidence_ids", []),
            "a score needs evidence ids",
        ),
        (
            "abstain with a score",
            lambda d: _first(d, "abstain")["expected"].__setitem__("score", 1),
            "abstain example must have score null",
        ),
        (
            "score off its level",
            lambda d: _first(d, 5)["expected"].__setitem__("score", 4),
            "differs from level 5",
        ),
        ("version mismatch", lambda d: d.__setitem__("version", 2), "disagree with the file name"),
    ],
)
def test_broken_rubric_is_caught(tmp_path: Path, name: str, change: Any, message: str) -> None:
    root = _copy(tmp_path)
    _edit(root / "demand_pain@v1.yaml", change)
    errs = check_dir(root)
    assert any(message in e for e in errs), (name, errs)


def test_missing_dimension_is_caught(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    (root / "learning@v1.yaml").unlink()
    assert "no rubric for dimension learning" in check_dir(root)


def test_bad_risk_flag_is_caught(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _edit(
        root / "risk@v1.yaml",
        lambda d: _first(d, 0)["expected"]["risk_flags"].append(
            {"flag": "vibes", "evidence_ids": ["ex_ri0#c0"]}
        ),
    )
    assert any("unknown risk flag 'vibes'" in e for e in check_dir(root))


def test_evidence_without_id_is_reported_not_crashing(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _edit(root / "demand_pain@v1.yaml", lambda d: _first(d, 3)["input"]["evidence"][0].pop("id"))
    assert any("every evidence item needs an id" in e for e in check_dir(root))


def test_duplicate_anchor_key_is_caught(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    path = root / "demand_pain@v1.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("anchors:\n", 'anchors:\n  3: "duplicate"\n', 1), encoding="utf-8")
    assert any("duplicate keys" in e for e in check_dir(root))


@pytest.mark.parametrize(
    ("file", "change", "message"),
    [
        (
            "demand_pain",
            lambda d: d.__setitem__("anchors", ["a", "b"]),
            "anchors must be a mapping",
        ),
        ("demand_pain", lambda d: d["examples"].append("not a mapping"), "list of mappings"),
        (
            "demand_pain",
            lambda d: _first(d, 3)["expected"].__setitem__("evidence_ids", "ex_dp3#c0"),
            "must be a list of ids",
        ),
        (
            "risk",
            lambda d: _first(d, 0)["expected"]["risk_flags"].append("legal"),
            "each risk flag needs",
        ),
    ],
)
def test_wrong_types_are_reported_not_crashing(
    tmp_path: Path, file: str, change: Any, message: str
) -> None:
    # Review of #25: a non-dict anchors/example or a string evidence_ids used to raise or be
    # iterated character by character.
    root = _copy(tmp_path)
    _edit(root / f"{file}@v1.yaml", change)
    errs = check_dir(root)
    assert any(message in e for e in errs), errs


@pytest.mark.parametrize(
    ("file", "level", "features", "message"),
    [
        # The two problems the review found by hand: a level-4 competition example below the
        # direct-competitor line, and a level-5 risk example that stores names.
        ("competition", 5, {"max_similarity": 0.7}, "max_similarity < 0.6"),
        ("competition", 4, {"n_competitors": 3}, "1-2 direct ones"),
        ("risk", 5, {"personal_data_kinds": ["name"]}, "no personal data"),
        ("feasibility", 5, {"hours_margin": 0.4}, "hours_margin >= 0.5"),
        ("feasibility", 3, {"skills_to_learn": ["a", "b", "c"]}, "at most two skills"),
        ("learning", 5, {"skills_to_learn": ["a", "b"]}, "3+ skills_to_learn"),
        ("demand_pain", 4, {"n_sources": 3}, "n_sources >= 4"),
        (
            "competition",
            3,
            {"n_competitors": 0, "max_similarity": 0.9},
            "n_competitors > 0 exactly",
        ),
        ("feasibility", 5, {"skills_to_learn": ["a"], "skill_overlap": 0.5}, "no skills_to_learn"),
        ("feasibility", 4, {"hours_margin": 0.2}, "hours_margin >= 0.25"),
        ("feasibility", 4, {"skills_to_learn": ["a", "b"]}, "at most one skill"),
        ("feasibility", 3, {"hours_margin": -0.1}, "hours_margin >= 0"),
        ("feasibility", 2, {"hours_margin": -0.1}, "effort fits"),
        ("feasibility", 1, {"hours_margin": -0.6}, "hours_margin >= -0.5"),
        ("demand_pain", 5, {"trend_growth": 0.1}, "trend_growth > 0.2"),
        ("learning", 2, {"skill_overlap": 0.5}, "skill_overlap >= 0.9"),
    ],
)
def test_example_features_must_fit_their_anchor(
    tmp_path: Path, file: str, level: int, features: dict[str, Any], message: str
) -> None:
    root = _copy(tmp_path)
    _edit(
        root / f"{file}@v1.yaml", lambda d: _first(d, level)["input"]["features"].update(features)
    )
    errs = check_dir(root)
    assert any(message in e and f"level-{level}" in e for e in errs), errs


@pytest.mark.parametrize(
    ("file", "level", "features"),
    [
        # Re-review of #25: the first competition-4 rule let both of these through.
        ("competition", 4, {"n_competitors": 1, "max_similarity": 0.71}),  # the old example
        ("competition", 4, {"n_competitors": 0, "max_similarity": 0.9}),
        # Two competitors are impossible when the closest product is under M7's 0.75 line.
        ("differentiation", 5, {"n_competitors": 2, "max_similarity": 0.62}),
    ],
)
def test_competitor_count_must_agree_with_similarity(
    tmp_path: Path, file: str, level: int, features: dict[str, Any]
) -> None:
    root = _copy(tmp_path)
    _edit(
        root / f"{file}@v1.yaml", lambda d: _first(d, level)["input"]["features"].update(features)
    )
    assert any(f"level-{level}" in e for e in check_dir(root))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: _first(d, 3).__setitem__("input", "not a mapping"), "must be mappings"),
        (lambda d: _first(d, 3).__setitem__("expected", ["x"]), "must be mappings"),
        (lambda d: _first(d, 3).__setitem__("level", [3]), "levels must be 0-5"),
        (lambda d: d["examples"].append({**_first(d, 3), "level": 7}), "levels must be 0-5"),
    ],
)
def test_bad_example_shapes_are_reported_not_crashing(
    tmp_path: Path, change: Any, message: str
) -> None:
    root = _copy(tmp_path)
    _edit(root / "demand_pain@v1.yaml", change)
    errs = check_dir(root)
    assert any(message in e for e in errs), errs


@pytest.mark.parametrize(
    ("file", "level", "features", "message"),
    [
        ("feasibility", 5, {"hours_margin": 0.9}, "hours_margin = 1 - effort_hours"),
        ("feasibility", 5, {"effort_hours": 100.0}, "sum of component sizes"),
        ("feasibility", 5, {"components": ["x:XL"]}, "sum of component sizes"),
        ("feasibility", 4, {"skill_overlap": 0.9}, "skill_overlap = 1 - to_learn"),
        ("feasibility", 4, {"skills_to_learn": ["not needed"]}, "within skills_needed"),
        ("learning", 4, {"skill_overlap": 1.0}, "empty exactly when"),
        ("learning", 2, {"skills_to_learn": ["a"]}, "empty exactly when"),
    ],
)
def test_derived_features_must_be_consistent(
    tmp_path: Path, file: str, level: int, features: dict[str, Any], message: str
) -> None:
    # Re-review of #25 (decision 0008): effort, margin and overlap are computed by code, so an
    # example's numbers must follow from its components and skills, not be typed by hand.
    root = _copy(tmp_path)
    _edit(
        root / f"{file}@v1.yaml", lambda d: _first(d, level)["input"]["features"].update(features)
    )
    errs = check_dir(root)
    assert any(message in e for e in errs), errs


def test_bad_component_strings_are_reported_not_crashing(tmp_path: Path) -> None:
    root = _copy(tmp_path)
    _edit(
        root / "feasibility@v1.yaml",
        lambda d: _first(d, 4)["input"]["features"].update({"components": ["no size"]}),
    )
    assert any("sum of component sizes" in e for e in check_dir(root))
