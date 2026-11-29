"""Unit tests of the monitoring strategies (`src/domain/monitoring_profiles.py`)."""

from pathlib import Path

import pytest

from src.domain.monitoring_profiles import (
    RISK_LEVELS,
    HighRiskStrategy,
    LowRiskStrategy,
    MediumRiskStrategy,
    strategy_for,
)


@pytest.mark.parametrize(
    ("level", "cls", "width", "height", "fps", "model"),
    [
        ("LOW", LowRiskStrategy, 640, 480, 15, "fall_gru_low_risk_15fps.keras"),
        ("MEDIUM", MediumRiskStrategy, 1280, 720, 15, "fall_gru_low_risk_15fps.keras"),
        ("HIGH", HighRiskStrategy, 1280, 720, 30, "fall_gru_high_risk_30fps.keras"),
    ],
)
def test_each_level_gets_its_camera_settings_and_model(level, cls, width, height, fps, model):
    """Each risk level selects its own resolution, frame rate and fall model."""
    strategy = strategy_for(level)
    assert isinstance(strategy, cls)
    assert strategy.name == level
    assert (strategy.width, strategy.height, strategy.fps) == (width, height, fps)
    assert Path(strategy.model_path).name == model


def test_level_is_case_insensitive():
    """The level is matched without case, so "low" is LOW."""
    assert isinstance(strategy_for("low"), LowRiskStrategy)
    assert isinstance(strategy_for("Medium"), MediumRiskStrategy)


@pytest.mark.parametrize("level", [None, "", "UNKNOWN", "VERY HIGH"])
def test_unknown_or_missing_level_falls_back_to_high(level):
    """An unknown or missing level gets HIGH, the strictest monitoring."""
    assert isinstance(strategy_for(level), HighRiskStrategy)


def test_risk_levels_are_ordered_from_low_to_high():
    """RISK_LEVELS lists the three levels from the least to the most strict."""
    assert RISK_LEVELS == ("LOW", "MEDIUM", "HIGH")


@pytest.mark.parametrize("level", RISK_LEVELS)
def test_model_file_of_each_level_exists(level):
    """The `.keras` model that each strategy points to is in the repository."""
    assert Path(strategy_for(level).model_path).is_file()
