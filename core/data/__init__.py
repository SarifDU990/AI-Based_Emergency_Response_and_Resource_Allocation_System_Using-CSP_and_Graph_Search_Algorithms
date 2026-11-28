"""Data management package: schemas, generators, validators, and CSV/JSON IO."""

from core.data.dataset import ScenarioDataset
from core.data.generator import ScenarioGenerator
from core.data.io import (
    load_edges_csv,
    load_emergencies_csv,
    load_hospitals_csv,
    load_nodes_csv,
    load_rescue_teams_csv,
    load_scenario_csv_dir,
    load_scenario_json,
    load_stations_csv,
    load_vehicles_csv,
    save_scenario_csv_dir,
    save_scenario_json,
)
from core.data.validator import DatasetValidationReport, validate_dataset

__all__ = [
    "DatasetValidationReport",
    "ScenarioDataset",
    "ScenarioGenerator",
    "load_edges_csv",
    "load_emergencies_csv",
    "load_hospitals_csv",
    "load_nodes_csv",
    "load_rescue_teams_csv",
    "load_scenario_csv_dir",
    "load_scenario_json",
    "load_stations_csv",
    "load_vehicles_csv",
    "save_scenario_csv_dir",
    "save_scenario_json",
    "validate_dataset",
]
