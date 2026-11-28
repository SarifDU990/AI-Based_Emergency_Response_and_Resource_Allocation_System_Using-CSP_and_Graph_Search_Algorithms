"""Unit tests for dataset generation, cross-validation, and CSV/JSON IO."""

from dataclasses import replace
from pathlib import Path

import pytest

from core.data import (
    ScenarioDataset,
    ScenarioGenerator,
    load_scenario_csv_dir,
    load_scenario_json,
    save_scenario_csv_dir,
    save_scenario_json,
    validate_dataset,
)
from core.models import VehicleType
from utils.exceptions import ValidationError
from utils.seed_manager import SeedManager


def test_reproducible_scenario_generation_and_quantities() -> None:
    ds_a = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=100)
    ds_b = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=100)
    ds_other = ScenarioGenerator(SeedManager(99)).generate_scenario(request_count=100)

    assert len(ds_a.emergencies) == 100
    assert len(ds_a.vehicles) == 30
    assert sum(1 for v in ds_a.vehicles if v.resource_type == VehicleType.AMBULANCE) == 10
    assert sum(1 for v in ds_a.vehicles if v.resource_type == VehicleType.FIRE_BRIGADE) == 5
    assert sum(1 for v in ds_a.vehicles if v.resource_type == VehicleType.RESCUE_VEHICLE) == 15

    assert ds_a.emergencies == ds_b.emergencies
    assert ds_a.emergencies != ds_other.emergencies


def test_configurable_quantities_and_tiers() -> None:
    ds = ScenarioGenerator(SeedManager(7)).generate_scenario(
        request_count=150,
        ambulance_count=4,
        fire_brigade_count=2,
        rescue_vehicle_count=6,
        deadline_minutes=90.0,
    )
    assert len(ds.emergencies) == 150
    assert len(ds.vehicles) == 12
    assert len(ds.rescue_teams) == 12
    assert ds.metadata.deadline_minutes == 90.0


def test_validator_catches_duplicates_and_broken_relationships() -> None:
    ds = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=10)

    # Duplicate emergency ID
    dup_emg = replace(ds.emergencies[1], emergency_id=ds.emergencies[0].emergency_id)
    bad_dup = ScenarioDataset(
        metadata=ds.metadata,
        nodes=ds.nodes,
        edges=ds.edges,
        stations=ds.stations,
        hospitals=ds.hospitals,
        vehicles=ds.vehicles,
        rescue_teams=ds.rescue_teams,
        emergencies=[ds.emergencies[0], dup_emg],
    )
    with pytest.raises(ValidationError, match="Duplicate EmergencyRequest"):
        validate_dataset(bad_dup)

    # Broken node reference in emergency
    bad_ref_emg = replace(ds.emergencies[0], location_node="N_DOES_NOT_EXIST")
    bad_ref = ScenarioDataset(
        metadata=ds.metadata,
        nodes=ds.nodes,
        edges=ds.edges,
        stations=ds.stations,
        hospitals=ds.hospitals,
        vehicles=ds.vehicles,
        rescue_teams=ds.rescue_teams,
        emergencies=[bad_ref_emg],
    )
    with pytest.raises(ValidationError, match="missing"):
        validate_dataset(bad_ref)

    # Out-of-Dhaka node coordinates
    outside_node = replace(ds.nodes[0], lat=51.5074, lon=-0.1278)
    bad_bounds = ScenarioDataset(
        metadata=ds.metadata,
        nodes=[outside_node, *ds.nodes[1:]],
        edges=ds.edges,
        stations=ds.stations,
        hospitals=ds.hospitals,
        vehicles=ds.vehicles,
        rescue_teams=ds.rescue_teams,
        emergencies=ds.emergencies,
    )
    with pytest.raises(ValidationError, match="outside Dhaka bounds"):
        validate_dataset(bad_bounds, enforce_dhaka_bounds=True)


def test_json_and_csv_round_trip(tmp_path: Path) -> None:
    original = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=25)

    json_path = tmp_path / "scenario.json"
    save_scenario_json(original, json_path)
    loaded_json = load_scenario_json(json_path)
    assert loaded_json.summary_counts() == original.summary_counts()
    assert loaded_json.emergencies[0].emergency_id == original.emergencies[0].emergency_id
    assert loaded_json.hospitals[0].available_icu_beds == original.hospitals[0].available_icu_beds

    csv_dir = tmp_path / "csv_bundle"
    save_scenario_csv_dir(original, csv_dir)
    loaded_csv = load_scenario_csv_dir(csv_dir)
    assert loaded_csv.summary_counts() == original.summary_counts()
    assert loaded_csv.vehicles[0].capabilities == original.vehicles[0].capabilities


def test_missing_and_malformed_files_raise_validation_error(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="not found"):
        load_scenario_json(tmp_path / "missing.json")

    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValidationError, match="Malformed JSON"):
        load_scenario_json(bad_json)

    bad_csv_dir = tmp_path / "incomplete_csv"
    bad_csv_dir.mkdir()
    with pytest.raises(ValidationError, match="Missing metadata.json"):
        load_scenario_csv_dir(bad_csv_dir)


def test_persisted_sample_datasets_load_and_validate(project_root: Path) -> None:
    scenarios_dir = project_root / "data" / "scenarios"

    ds100_csv = load_scenario_csv_dir(scenarios_dir / "dhaka_sample_100")
    ds100_json = load_scenario_json(scenarios_dir / "dhaka_sample_100.json")
    ds150_json = load_scenario_json(scenarios_dir / "dhaka_sample_150.json")
    ds250_json = load_scenario_json(scenarios_dir / "dhaka_sample_250.json")

    assert len(ds100_csv.emergencies) == 100
    assert len(ds100_json.emergencies) == 100
    assert len(ds150_json.emergencies) == 150
    assert len(ds250_json.emergencies) == 250
    assert ds100_csv.metadata.data_source == "SYNTHETIC_MODEL"
