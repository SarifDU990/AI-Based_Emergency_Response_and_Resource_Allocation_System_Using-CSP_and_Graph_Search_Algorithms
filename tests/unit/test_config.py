"""Unit tests for configuration and weight validation."""

from pathlib import Path

import pytest

from config.settings import (
    ExperimentalAssumptions,
    SolverSettings,
    load_settings,
)
from config.weights import PriorityWeights, SoftObjectiveWeights, default_road_classes
from utils.exceptions import ConfigurationError


def test_default_assumptions_preserve_configurable_teacher_notes() -> None:
    assumptions = ExperimentalAssumptions()
    assert assumptions.request_count_presets == (100, 150, 250)
    assert assumptions.ambulance_count == 10
    assert assumptions.fire_brigade_count == 5
    assert assumptions.rescue_vehicle_count == 15
    assert assumptions.total_vehicles == 30
    assert assumptions.default_deadline_minutes == 120.0
    assert "configurable" in assumptions.synthetic_data_disclaimer.lower()


def test_load_settings_with_env_overrides(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEFAULT_REQUEST_TIER", "250")
    monkeypatch.setenv("DEFAULT_AMBULANCE_COUNT", "12")
    monkeypatch.setenv("DEFAULT_DEADLINE_MINUTES", "90.0")
    monkeypatch.setenv("GRAPH_SOURCE", "osmnx_cached")

    settings = load_settings(project_root=tmp_path, env_file=tmp_path / ".env.none")
    assert settings.assumptions.default_request_count == 250
    assert settings.assumptions.ambulance_count == 12
    assert settings.assumptions.default_deadline_minutes == 90.0
    assert settings.assumptions.graph_source == "osmnx_cached"


def test_invalid_configuration_raises_configuration_error() -> None:
    with pytest.raises(ConfigurationError):
        ExperimentalAssumptions(ambulance_count=0, fire_brigade_count=0, rescue_vehicle_count=0)

    with pytest.raises(ConfigurationError):
        SolverSettings(local_search_restart_prob=1.5)

    with pytest.raises(ConfigurationError):
        PriorityWeights(
            severity_weight=0.0,
            casualty_weight=0.0,
            deadline_slack_weight=0.0,
            incident_type_weight=0.0,
        )

    with pytest.raises(ConfigurationError):
        SoftObjectiveWeights(response_time_weight=-0.1)


def test_default_road_classes_valid() -> None:
    classes = default_road_classes()
    assert set(classes.keys()) == {"highway", "arterial", "collector", "local"}
    assert classes["highway"].base_speed_kmh > classes["local"].base_speed_kmh
