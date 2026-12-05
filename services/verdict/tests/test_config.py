from decimal import Decimal

import pytest

from tests.conftest import config_with, raw_config
from verdict.engine import ConfigError, VerdictConfig, load_config, parse_config


def test_repo_config_loads(cfg: VerdictConfig) -> None:
    assert cfg.engine_version == "m11@v1"
    assert cfg.thresholds.T_go == 70 and cfg.thresholds.T_no == 50
    assert cfg.thresholds.floor == Decimal("1.5")
    assert cfg.confidence.w_mean == Decimal("0.7")  # exact, not a binary float
    for goal in ("startup", "portfolio", "course_project"):
        assert sum(cfg.weights_for(goal).values()) == 100  # type: ignore[arg-type]


def test_presets_match_description(cfg: VerdictConfig) -> None:
    # D§5.3 starting presets
    assert [int(w) for w in cfg.presets["startup"]] == [25, 20, 20, 15, 15, 5]
    assert [int(w) for w in cfg.presets["portfolio"]] == [15, 15, 15, 25, 10, 20]
    assert [int(w) for w in cfg.presets["course_project"]] == [10, 10, 15, 35, 10, 20]


@pytest.mark.parametrize(
    "override, message",
    [
        ({"presets": {"portfolio": [15, 15, 15, 25, 10, 21]}}, "sum to 101"),
        ({"presets": {"portfolio": [15, 15, 15, 25, 30]}}, "needs 6 weights"),
        ({"presets": {"portfolio": [-5, 15, 15, 25, 30, 20]}}, "negative"),
        ({"thresholds": {"T_no": 80}}, "T_no <= T_go"),
        ({"confidence": {"w_mean": 0.8}}, "must equal 1"),
        ({"thresholds": {"floor_dims": ["demand_pain", "nonsense"]}}, "floor_dims"),
        # 85 x 1.2 = 102: the sensitivity run would push the other weights negative.
        ({"presets": {"portfolio": [85, 3, 3, 3, 3, 3]}}, "over 100"),
        (
            {"sensitivity": {"weight_delta": 0.5}, "presets": {"portfolio": [70, 6, 6, 6, 6, 6]}},
            "over 100",
        ),
    ],
)
def test_invalid_config_rejected(override: dict, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        config_with(**override)


def test_missing_goal_preset_rejected() -> None:
    raw = raw_config()
    del raw["presets"]["startup"]
    with pytest.raises(ConfigError, match="startup"):
        parse_config(raw)


def test_unknown_key_rejected() -> None:
    raw = raw_config()
    raw["thresholds"]["T_maybe"] = 60
    with pytest.raises(ConfigError):
        parse_config(raw)


def test_unreadable_file(tmp_path) -> None:
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "missing.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("presets: [unclosed")
    with pytest.raises(ConfigError):
        load_config(bad)


def test_threshold_change_changes_behaviour_without_code() -> None:
    from tests.conftest import worked_input
    from verdict.engine import evaluate

    assert evaluate(worked_input(), config_with(thresholds={"T_go": 71})).verdict == "PIVOT"
