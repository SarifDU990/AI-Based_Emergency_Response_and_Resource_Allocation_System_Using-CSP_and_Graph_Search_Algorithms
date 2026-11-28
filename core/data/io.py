"""CSV and JSON serialization and validated loading for ScenarioDataset and entities."""

import csv
import json
from pathlib import Path
from typing import Callable, TypeVar

from core.data.dataset import ScenarioDataset
from core.data.validator import validate_dataset
from core.models import (
    EmergencyRequest,
    EmergencyStation,
    EmergencyStatus,
    EmergencyType,
    Hospital,
    HospitalCapability,
    NodeType,
    RescueTeam,
    ResourceStatus,
    RoadClass,
    RoadEdge,
    RoadNode,
    ScenarioMetadata,
    SeverityLevel,
    StationType,
    TeamSpecialization,
    Vehicle,
    VehicleType,
)
from utils.exceptions import ValidationError

T = TypeVar("T")


def _require_field(row: dict[str, object], key: str, context: str) -> object:
    if key not in row or row[key] is None or str(row[key]).strip() == "":
        raise ValidationError(f"Missing required field {key!r} in {context}.")
    return row[key]


def _parse_float(value: object, field_name: str, context: str) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid float for {field_name!r} in {context}: {value!r}") from exc


def _parse_int(value: object, field_name: str, context: str) -> int:
    try:
        if isinstance(value, str) and "." in value:
            raise ValueError("decimal in int")
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid integer for {field_name!r} in {context}: {value!r}") from exc


def _parse_bool(value: object, field_name: str, context: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in ("true", "1", "yes"):
            return True
        if norm in ("false", "0", "no"):
            return False
    raise ValidationError(f"Invalid boolean for {field_name!r} in {context}: {value!r}")


def _parse_set(value: object, field_name: str, context: str) -> frozenset[str]:
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [str(x).strip() for x in value if str(x).strip()]
    elif isinstance(value, str):
        items = [x.strip() for x in value.split("|") if x.strip()]
    else:
        raise ValidationError(f"Invalid collection for {field_name!r} in {context}: {value!r}")
    if not items:
        raise ValidationError(f"{field_name!r} cannot be empty in {context}.")
    return frozenset(items)


def _parse_enum(enum_cls: type, value: object, field_name: str, context: str):
    try:
        if hasattr(enum_cls, "from_str"):
            return enum_cls.from_str(str(value))
        return enum_cls(str(value).strip().lower())
    except ValueError as exc:
        raise ValidationError(
            f"Invalid {enum_cls.__name__} value for {field_name!r} in {context}: {value!r}"
        ) from exc


# --- Row Parsers ---

def _node_from_dict(row: dict[str, object], ctx: str) -> RoadNode:
    return RoadNode(
        node_id=str(_require_field(row, "node_id", ctx)),
        name=str(_require_field(row, "name", ctx)),
        zone=str(_require_field(row, "zone", ctx)),
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        node_type=_parse_enum(NodeType, row.get("node_type", "intersection"), "node_type", ctx),
    )


def _edge_from_dict(row: dict[str, object], ctx: str) -> RoadEdge:
    reason_raw = row.get("blockage_reason")
    reason = str(reason_raw).strip() if reason_raw not in (None, "") else None
    return RoadEdge(
        edge_id=str(_require_field(row, "edge_id", ctx)),
        u=str(_require_field(row, "u", ctx)),
        v=str(_require_field(row, "v", ctx)),
        length_km=_parse_float(_require_field(row, "length_km", ctx), "length_km", ctx),
        road_class=_parse_enum(RoadClass, _require_field(row, "road_class", ctx), "road_class", ctx),
        base_speed_kmh=_parse_float(_require_field(row, "base_speed_kmh", ctx), "base_speed_kmh", ctx),
        congestion_factor=_parse_float(row.get("congestion_factor", 1.0), "congestion_factor", ctx),
        is_blocked=_parse_bool(row.get("is_blocked", False), "is_blocked", ctx),
        blockage_reason=reason,
    )


def _station_from_dict(row: dict[str, object], ctx: str) -> EmergencyStation:
    return EmergencyStation(
        station_id=str(_require_field(row, "station_id", ctx)),
        name=str(_require_field(row, "name", ctx)),
        station_type=_parse_enum(
            StationType, _require_field(row, "station_type", ctx), "station_type", ctx
        ),
        node_id=str(_require_field(row, "node_id", ctx)),
        zone=str(_require_field(row, "zone", ctx)),
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        capacity=_parse_int(row.get("capacity", 10), "capacity", ctx),
    )


def _hospital_from_dict(row: dict[str, object], ctx: str) -> Hospital:
    cap_strs = _parse_set(_require_field(row, "supported_capabilities", ctx), "supported_capabilities", ctx)
    caps = frozenset(_parse_enum(HospitalCapability, c, "supported_capabilities", ctx) for c in cap_strs)
    return Hospital(
        hospital_id=str(_require_field(row, "hospital_id", ctx)),
        name=str(_require_field(row, "name", ctx)),
        node_id=str(_require_field(row, "node_id", ctx)),
        zone=str(_require_field(row, "zone", ctx)),
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        total_beds=_parse_int(_require_field(row, "total_beds", ctx), "total_beds", ctx),
        available_beds=_parse_int(_require_field(row, "available_beds", ctx), "available_beds", ctx),
        total_icu_beds=_parse_int(_require_field(row, "total_icu_beds", ctx), "total_icu_beds", ctx),
        available_icu_beds=_parse_int(
            _require_field(row, "available_icu_beds", ctx), "available_icu_beds", ctx
        ),
        supported_capabilities=caps,
        trauma_level=_parse_int(row.get("trauma_level", 2), "trauma_level", ctx),
        is_operational=_parse_bool(row.get("is_operational", True), "is_operational", ctx),
    )


def _vehicle_from_dict(row: dict[str, object], ctx: str) -> Vehicle:
    assignment_raw = row.get("current_assignment")
    station_raw = row.get("station_id")
    return Vehicle(
        resource_id=str(_require_field(row, "resource_id", ctx)),
        resource_type=_parse_enum(
            VehicleType, _require_field(row, "resource_type", ctx), "resource_type", ctx
        ),
        current_node=str(_require_field(row, "current_node", ctx)),
        base_node=str(row.get("base_node") or _require_field(row, "current_node", ctx)),
        station_id=str(station_raw).strip() if station_raw not in (None, "") else None,
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        capacity=_parse_int(_require_field(row, "capacity", ctx), "capacity", ctx),
        personnel_capacity=_parse_int(row.get("personnel_capacity", 4), "personnel_capacity", ctx),
        capabilities=_parse_set(_require_field(row, "capabilities", ctx), "capabilities", ctx),
        status=_parse_enum(ResourceStatus, row.get("status", "available"), "status", ctx),
        operating_cost=_parse_float(_require_field(row, "operating_cost", ctx), "operating_cost", ctx),
        fixed_dispatch_cost=_parse_float(row.get("fixed_dispatch_cost", 100.0), "fixed_dispatch_cost", ctx),
        speed_multiplier=_parse_float(row.get("speed_multiplier", 1.0), "speed_multiplier", ctx),
        max_range_km=_parse_float(row.get("max_range_km", 150.0), "max_range_km", ctx),
        current_assignment=str(assignment_raw).strip() if assignment_raw not in (None, "") else None,
    )


def _team_from_dict(row: dict[str, object], ctx: str) -> RescueTeam:
    assignment_raw = row.get("current_assignment")
    station_raw = row.get("station_id")
    return RescueTeam(
        resource_id=str(_require_field(row, "resource_id", ctx)),
        resource_type=_parse_enum(
            TeamSpecialization, _require_field(row, "resource_type", ctx), "resource_type", ctx
        ),
        current_node=str(_require_field(row, "current_node", ctx)),
        base_node=str(row.get("base_node") or _require_field(row, "current_node", ctx)),
        station_id=str(station_raw).strip() if station_raw not in (None, "") else None,
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        capacity=_parse_int(_require_field(row, "capacity", ctx), "capacity", ctx),
        capabilities=_parse_set(_require_field(row, "capabilities", ctx), "capabilities", ctx),
        status=_parse_enum(ResourceStatus, row.get("status", "available"), "status", ctx),
        operating_cost=_parse_float(_require_field(row, "operating_cost", ctx), "operating_cost", ctx),
        current_assignment=str(assignment_raw).strip() if assignment_raw not in (None, "") else None,
    )


def _emergency_from_dict(row: dict[str, object], ctx: str) -> EmergencyRequest:
    requires_hosp = _parse_bool(row.get("requires_hospital", True), "requires_hospital", ctx)
    hosp_cap_raw = row.get("required_hospital_capability")
    hosp_cap = (
        _parse_enum(HospitalCapability, hosp_cap_raw, "required_hospital_capability", ctx)
        if requires_hosp and hosp_cap_raw not in (None, "")
        else (HospitalCapability.GENERAL_EMERGENCY if requires_hosp else None)
    )
    veh_types_raw = _parse_set(
        row.get("required_vehicle_types", "ambulance"), "required_vehicle_types", ctx
    )
    veh_types = tuple(_parse_enum(VehicleType, v, "required_vehicle_types", ctx) for v in veh_types_raw)

    return EmergencyRequest(
        emergency_id=str(_require_field(row, "emergency_id", ctx)),
        emergency_type=_parse_enum(
            EmergencyType, _require_field(row, "emergency_type", ctx), "emergency_type", ctx
        ),
        location_node=str(_require_field(row, "location_node", ctx)),
        lat=_parse_float(_require_field(row, "lat", ctx), "lat", ctx),
        lon=_parse_float(_require_field(row, "lon", ctx), "lon", ctx),
        severity=_parse_enum(SeverityLevel, _require_field(row, "severity", ctx), "severity", ctx),
        affected_people=_parse_int(_require_field(row, "affected_people", ctx), "affected_people", ctx),
        deadline_min=_parse_float(_require_field(row, "deadline_min", ctx), "deadline_min", ctx),
        required_vehicle_capabilities=_parse_set(
            _require_field(row, "required_vehicle_capabilities", ctx),
            "required_vehicle_capabilities",
            ctx,
        ),
        required_team_capabilities=_parse_set(
            _require_field(row, "required_team_capabilities", ctx),
            "required_team_capabilities",
            ctx,
        ),
        status=_parse_enum(EmergencyStatus, row.get("status", "pending"), "status", ctx),
        created_at_min=_parse_float(row.get("created_at_min", 0.0), "created_at_min", ctx),
        required_vehicle_types=veh_types,
        required_team_skill=_parse_enum(
            TeamSpecialization,
            row.get("required_team_skill", "paramedic"),
            "required_team_skill",
            ctx,
        ),
        min_team_size=_parse_int(row.get("min_team_size", 2), "min_team_size", ctx),
        required_vehicle_count=_parse_int(
            row.get("required_vehicle_count", 1), "required_vehicle_count", ctx
        ),
        required_team_count=_parse_int(
            row.get("required_team_count", 1), "required_team_count", ctx
        ),
        requires_hospital=requires_hosp,
        requires_icu=_parse_bool(row.get("requires_icu", False), "requires_icu", ctx),
        required_hospital_capability=hosp_cap,
        service_duration_min=_parse_float(row.get("service_duration_min", 10.0), "service_duration_min", ctx),
    )


# --- Row Serializers ---

def _node_to_dict(n: RoadNode) -> dict[str, object]:
    return {
        "node_id": n.node_id,
        "name": n.name,
        "zone": n.zone,
        "lat": n.lat,
        "lon": n.lon,
        "node_type": n.node_type.value,
    }


def _edge_to_dict(e: RoadEdge) -> dict[str, object]:
    return {
        "edge_id": e.edge_id,
        "u": e.u,
        "v": e.v,
        "length_km": e.length_km,
        "road_class": e.road_class.value,
        "base_speed_kmh": e.base_speed_kmh,
        "congestion_factor": e.congestion_factor,
        "is_blocked": e.is_blocked,
        "blockage_reason": e.blockage_reason or "",
    }


def _station_to_dict(s: EmergencyStation) -> dict[str, object]:
    return {
        "station_id": s.station_id,
        "name": s.name,
        "station_type": s.station_type.value,
        "node_id": s.node_id,
        "zone": s.zone,
        "lat": s.lat,
        "lon": s.lon,
        "capacity": s.capacity,
    }


def _hospital_to_dict(h: Hospital) -> dict[str, object]:
    return {
        "hospital_id": h.hospital_id,
        "name": h.name,
        "node_id": h.node_id,
        "zone": h.zone,
        "lat": h.lat,
        "lon": h.lon,
        "total_beds": h.total_beds,
        "available_beds": h.available_beds,
        "total_icu_beds": h.total_icu_beds,
        "available_icu_beds": h.available_icu_beds,
        "supported_capabilities": sorted(c.value for c in h.supported_capabilities),
        "trauma_level": h.trauma_level,
        "is_operational": h.is_operational,
    }


def _vehicle_to_dict(v: Vehicle) -> dict[str, object]:
    return {
        "resource_id": v.resource_id,
        "resource_type": v.resource_type.value,
        "current_node": v.current_node,
        "base_node": v.base_node,
        "station_id": v.station_id or "",
        "lat": v.lat,
        "lon": v.lon,
        "capacity": v.capacity,
        "personnel_capacity": v.personnel_capacity,
        "capabilities": sorted(v.capabilities),
        "status": v.status.value,
        "operating_cost": v.operating_cost,
        "fixed_dispatch_cost": v.fixed_dispatch_cost,
        "speed_multiplier": v.speed_multiplier,
        "max_range_km": v.max_range_km,
        "current_assignment": v.current_assignment or "",
    }


def _team_to_dict(t: RescueTeam) -> dict[str, object]:
    return {
        "resource_id": t.resource_id,
        "resource_type": t.resource_type.value,
        "current_node": t.current_node,
        "base_node": t.base_node,
        "station_id": t.station_id or "",
        "lat": t.lat,
        "lon": t.lon,
        "capacity": t.capacity,
        "capabilities": sorted(t.capabilities),
        "status": t.status.value,
        "operating_cost": t.operating_cost,
        "current_assignment": t.current_assignment or "",
    }


def _emergency_to_dict(e: EmergencyRequest) -> dict[str, object]:
    return {
        "emergency_id": e.emergency_id,
        "emergency_type": e.emergency_type.value,
        "location_node": e.location_node,
        "lat": e.lat,
        "lon": e.lon,
        "severity": e.severity.value,
        "affected_people": e.affected_people,
        "deadline_min": e.deadline_min,
        "required_vehicle_capabilities": sorted(e.required_vehicle_capabilities),
        "required_team_capabilities": sorted(e.required_team_capabilities),
        "status": e.status.value,
        "created_at_min": e.created_at_min,
        "required_vehicle_types": [vt.value for vt in e.required_vehicle_types],
        "required_team_skill": e.required_team_skill.value,
        "min_team_size": e.min_team_size,
        "required_vehicle_count": e.required_vehicle_count,
        "required_team_count": e.required_team_count,
        "requires_hospital": e.requires_hospital,
        "requires_icu": e.requires_icu,
        "required_hospital_capability": (
            e.required_hospital_capability.value if e.required_hospital_capability else ""
        ),
        "service_duration_min": e.service_duration_min,
    }


# --- Generic CSV Helpers ---

def _write_csv_records(path: Path, records: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        path.write_text("", encoding="utf-8")
        return
    fieldnames = list(records[0].keys())
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            flat = {
                k: "|".join(str(item) for item in v) if isinstance(v, (list, tuple, set, frozenset)) else v
                for k, v in rec.items()
            }
            writer.writerow(flat)


def _read_csv_records(path: Path, parser: Callable[[dict[str, object], str], T], entity_name: str) -> list[T]:
    if not path.exists():
        raise ValidationError(f"CSV file not found for {entity_name}: {path}")
    with path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValidationError(f"CSV file is empty or missing header for {entity_name}: {path}")
        results: list[T] = []
        for idx, row in enumerate(reader, start=2):
            results.append(parser(dict(row), f"{path.name} row {idx}"))
        return results


# --- Public CSV & JSON API ---

def load_nodes_csv(path: Path) -> list[RoadNode]:
    return _read_csv_records(path, _node_from_dict, "RoadNode")


def load_edges_csv(path: Path) -> list[RoadEdge]:
    return _read_csv_records(path, _edge_from_dict, "RoadEdge")


def load_stations_csv(path: Path) -> list[EmergencyStation]:
    return _read_csv_records(path, _station_from_dict, "EmergencyStation")


def load_hospitals_csv(path: Path) -> list[Hospital]:
    return _read_csv_records(path, _hospital_from_dict, "Hospital")


def load_vehicles_csv(path: Path) -> list[Vehicle]:
    return _read_csv_records(path, _vehicle_from_dict, "Vehicle")


def load_rescue_teams_csv(path: Path) -> list[RescueTeam]:
    return _read_csv_records(path, _team_from_dict, "RescueTeam")


def load_emergencies_csv(path: Path) -> list[EmergencyRequest]:
    return _read_csv_records(path, _emergency_from_dict, "EmergencyRequest")


def save_scenario_json(dataset: ScenarioDataset, output_path: Path) -> Path:
    """Serialize a validated ScenarioDataset to a single JSON file."""
    validate_dataset(dataset, raise_on_error=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "metadata": {
            "scenario_id": dataset.metadata.scenario_id,
            "seed": dataset.metadata.seed,
            "data_source": dataset.metadata.data_source,
            "request_count": dataset.metadata.request_count,
            "vehicle_counts": dataset.metadata.vehicle_counts,
            "deadline_minutes": dataset.metadata.deadline_minutes,
            "disclaimer": dataset.metadata.disclaimer,
        },
        "nodes": [_node_to_dict(n) for n in dataset.nodes],
        "edges": [_edge_to_dict(e) for e in dataset.edges],
        "stations": [_station_to_dict(s) for s in dataset.stations],
        "hospitals": [_hospital_to_dict(h) for h in dataset.hospitals],
        "vehicles": [_vehicle_to_dict(v) for v in dataset.vehicles],
        "rescue_teams": [_team_to_dict(t) for t in dataset.rescue_teams],
        "emergencies": [_emergency_to_dict(e) for e in dataset.emergencies],
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def load_scenario_json(input_path: Path, *, enforce_dhaka_bounds: bool = True) -> ScenarioDataset:
    """Load and cross-validate a ScenarioDataset from a JSON file."""
    if not input_path.exists():
        raise ValidationError(f"Scenario JSON file not found: {input_path}")
    try:
        raw = json.loads(input_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Malformed JSON in {input_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValidationError(f"Expected top-level JSON object in {input_path}.")

    meta_raw = raw.get("metadata")
    if not isinstance(meta_raw, dict):
        raise ValidationError(f"Missing 'metadata' object in {input_path}.")

    metadata = ScenarioMetadata(
        scenario_id=str(_require_field(meta_raw, "scenario_id", "metadata")),
        seed=_parse_int(_require_field(meta_raw, "seed", "metadata"), "seed", "metadata"),
        data_source=str(_require_field(meta_raw, "data_source", "metadata")),
        request_count=_parse_int(_require_field(meta_raw, "request_count", "metadata"), "request_count", "metadata"),
        vehicle_counts=dict(meta_raw.get("vehicle_counts", {})),
        deadline_minutes=_parse_float(
            _require_field(meta_raw, "deadline_minutes", "metadata"), "deadline_minutes", "metadata"
        ),
        disclaimer=str(_require_field(meta_raw, "disclaimer", "metadata")),
    )

    def _parse_list(key: str, fn: Callable[[dict[str, object], str], T]) -> list[T]:
        items = raw.get(key)
        if not isinstance(items, list):
            raise ValidationError(f"Missing or non-list section {key!r} in {input_path}.")
        return [fn(item, f"{key}[{idx}]") for idx, item in enumerate(items)]

    dataset = ScenarioDataset(
        metadata=metadata,
        nodes=_parse_list("nodes", _node_from_dict),
        edges=_parse_list("edges", _edge_from_dict),
        stations=_parse_list("stations", _station_from_dict),
        hospitals=_parse_list("hospitals", _hospital_from_dict),
        vehicles=_parse_list("vehicles", _vehicle_from_dict),
        rescue_teams=_parse_list("rescue_teams", _team_from_dict),
        emergencies=_parse_list("emergencies", _emergency_from_dict),
    )
    validate_dataset(dataset, enforce_dhaka_bounds=enforce_dhaka_bounds, raise_on_error=True)
    return dataset


def save_scenario_csv_dir(dataset: ScenarioDataset, output_dir: Path) -> Path:
    """Export a validated ScenarioDataset to a directory of normalized CSV tables + metadata.json."""
    validate_dataset(dataset, raise_on_error=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "metadata.json").write_text(
        json.dumps(
            {
                "scenario_id": dataset.metadata.scenario_id,
                "seed": dataset.metadata.seed,
                "data_source": dataset.metadata.data_source,
                "request_count": dataset.metadata.request_count,
                "vehicle_counts": dataset.metadata.vehicle_counts,
                "deadline_minutes": dataset.metadata.deadline_minutes,
                "disclaimer": dataset.metadata.disclaimer,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_csv_records(output_dir / "road_nodes.csv", [_node_to_dict(n) for n in dataset.nodes])
    _write_csv_records(output_dir / "road_edges.csv", [_edge_to_dict(e) for e in dataset.edges])
    _write_csv_records(output_dir / "stations.csv", [_station_to_dict(s) for s in dataset.stations])
    _write_csv_records(output_dir / "hospitals.csv", [_hospital_to_dict(h) for h in dataset.hospitals])
    _write_csv_records(output_dir / "vehicles.csv", [_vehicle_to_dict(v) for v in dataset.vehicles])
    _write_csv_records(output_dir / "rescue_teams.csv", [_team_to_dict(t) for t in dataset.rescue_teams])
    _write_csv_records(output_dir / "emergencies.csv", [_emergency_to_dict(e) for e in dataset.emergencies])
    return output_dir


def load_scenario_csv_dir(input_dir: Path, *, enforce_dhaka_bounds: bool = True) -> ScenarioDataset:
    """Load and cross-validate a ScenarioDataset from a directory of CSV tables."""
    meta_path = input_dir / "metadata.json"
    if not meta_path.exists():
        raise ValidationError(f"Missing metadata.json in CSV scenario directory: {input_dir}")
    meta_raw = json.loads(meta_path.read_text(encoding="utf-8"))
    metadata = ScenarioMetadata(
        scenario_id=str(_require_field(meta_raw, "scenario_id", "metadata.json")),
        seed=_parse_int(_require_field(meta_raw, "seed", "metadata.json"), "seed", "metadata.json"),
        data_source=str(_require_field(meta_raw, "data_source", "metadata.json")),
        request_count=_parse_int(
            _require_field(meta_raw, "request_count", "metadata.json"), "request_count", "metadata.json"
        ),
        vehicle_counts=dict(meta_raw.get("vehicle_counts", {})),
        deadline_minutes=_parse_float(
            _require_field(meta_raw, "deadline_minutes", "metadata.json"),
            "deadline_minutes",
            "metadata.json",
        ),
        disclaimer=str(_require_field(meta_raw, "disclaimer", "metadata.json")),
    )

    dataset = ScenarioDataset(
        metadata=metadata,
        nodes=load_nodes_csv(input_dir / "road_nodes.csv"),
        edges=load_edges_csv(input_dir / "road_edges.csv"),
        stations=load_stations_csv(input_dir / "stations.csv"),
        hospitals=load_hospitals_csv(input_dir / "hospitals.csv"),
        vehicles=load_vehicles_csv(input_dir / "vehicles.csv"),
        rescue_teams=load_rescue_teams_csv(input_dir / "rescue_teams.csv"),
        emergencies=load_emergencies_csv(input_dir / "emergencies.csv"),
    )
    validate_dataset(dataset, enforce_dhaka_bounds=enforce_dhaka_bounds, raise_on_error=True)
    return dataset
