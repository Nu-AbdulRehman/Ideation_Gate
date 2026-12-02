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
