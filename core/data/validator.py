"""Cross-entity referential integrity, uniqueness, and bounds validation."""

from dataclasses import dataclass

from core.data.dataset import ScenarioDataset
from utils.exceptions import ValidationError
from utils.geo import haversine_km


@dataclass(frozen=True)
class DatasetValidationReport:
    """Result of validating an entire ScenarioDataset."""

    is_valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


def _collect_unique_ids(items: list[object], id_attr: str, entity_name: str, errors: list[str]) -> set[str]:
    """Collect entity IDs while recording any duplicates."""
    seen: set[str] = set()
    for item in items:
        identifier = getattr(item, id_attr)
        if identifier in seen:
            errors.append(f"Duplicate {entity_name} ID detected: {identifier!r}")
        seen.add(identifier)
    return seen


def validate_dataset(
    dataset: ScenarioDataset,
    *,
    dhaka_lat_bounds: tuple[float, float] = (23.65, 23.95),
    dhaka_lon_bounds: tuple[float, float] = (90.30, 90.55),
    enforce_dhaka_bounds: bool = True,
    raise_on_error: bool = True,
) -> DatasetValidationReport:
    """Validate IDs, foreign keys, geographic bounds, and physical edge sanity."""
    errors: list[str] = []
    warnings: list[str] = []

    node_ids = _collect_unique_ids(dataset.nodes, "node_id", "RoadNode", errors)
    _collect_unique_ids(dataset.edges, "edge_id", "RoadEdge", errors)
    station_ids = _collect_unique_ids(dataset.stations, "station_id", "EmergencyStation", errors)
    hospital_ids = _collect_unique_ids(dataset.hospitals, "hospital_id", "Hospital", errors)
    _collect_unique_ids(dataset.vehicles, "resource_id", "Vehicle", errors)
    _collect_unique_ids(dataset.rescue_teams, "resource_id", "RescueTeam", errors)
    emergency_ids = _collect_unique_ids(dataset.emergencies, "emergency_id", "EmergencyRequest", errors)

    if not node_ids:
        errors.append("Road network must contain at least one RoadNode.")

    node_map = {n.node_id: n for n in dataset.nodes}

    if enforce_dhaka_bounds:
        min_lat, max_lat = dhaka_lat_bounds
        min_lon, max_lon = dhaka_lon_bounds
        for node in dataset.nodes:
            if not (min_lat <= node.lat <= max_lat and min_lon <= node.lon <= max_lon):
                errors.append(
                    f"RoadNode {node.node_id!r} ({node.lat}, {node.lon}) is outside Dhaka bounds."
                )

    seen_edge_pairs: set[tuple[str, str]] = set()
    for edge in dataset.edges:
        if (edge.u, edge.v) in seen_edge_pairs:
            errors.append(f"Duplicate directed edge ({edge.u!r} -> {edge.v!r}) detected.")
        seen_edge_pairs.add((edge.u, edge.v))
        if edge.u not in node_ids:
            errors.append(f"RoadEdge {edge.edge_id!r} references missing source node {edge.u!r}.")
        if edge.v not in node_ids:
            errors.append(f"RoadEdge {edge.edge_id!r} references missing target node {edge.v!r}.")
        if edge.u in node_map and edge.v in node_map:
            straight_km = haversine_km(
                node_map[edge.u].lat, node_map[edge.u].lon,
                node_map[edge.v].lat, node_map[edge.v].lon,
            )
            if edge.length_km + 1e-6 < straight_km * 0.95:
                warnings.append(
                    f"RoadEdge {edge.edge_id!r} length {edge.length_km:.2f} km is shorter "
                    f"than 0.95x straight-line distance ({straight_km:.2f} km)."
                )

    for station in dataset.stations:
        if station.node_id not in node_ids:
            errors.append(f"Station {station.station_id!r} references missing node {station.node_id!r}.")

    for hospital in dataset.hospitals:
        if hospital.node_id not in node_ids:
            errors.append(f"Hospital {hospital.hospital_id!r} references missing node {hospital.node_id!r}.")

    for vehicle in dataset.vehicles:
        if vehicle.current_node not in node_ids:
            errors.append(f"Vehicle {vehicle.resource_id!r} current_node {vehicle.current_node!r} missing.")
        if vehicle.base_node not in node_ids:
            errors.append(f"Vehicle {vehicle.resource_id!r} base_node {vehicle.base_node!r} missing.")
        if vehicle.station_id is not None and vehicle.station_id not in station_ids:
            errors.append(f"Vehicle {vehicle.resource_id!r} station_id {vehicle.station_id!r} missing.")
        if vehicle.current_assignment is not None and vehicle.current_assignment not in emergency_ids:
            errors.append(
                f"Vehicle {vehicle.resource_id!r} assignment {vehicle.current_assignment!r} missing."
            )

    for team in dataset.rescue_teams:
        if team.current_node not in node_ids:
            errors.append(f"RescueTeam {team.resource_id!r} current_node {team.current_node!r} missing.")
        if team.base_node not in node_ids:
            errors.append(f"RescueTeam {team.resource_id!r} base_node {team.base_node!r} missing.")
        if team.station_id is not None and team.station_id not in station_ids:
            errors.append(f"RescueTeam {team.resource_id!r} station_id {team.station_id!r} missing.")
        if team.current_assignment is not None and team.current_assignment not in emergency_ids:
            errors.append(
                f"RescueTeam {team.resource_id!r} assignment {team.current_assignment!r} missing."
            )

    for req in dataset.emergencies:
        if req.location_node not in node_ids:
            errors.append(
                f"EmergencyRequest {req.emergency_id!r} location_node {req.location_node!r} missing."
            )

    if not hospital_ids:
        warnings.append("Dataset contains no hospitals; hospital-requiring emergencies will be infeasible.")

    report = DatasetValidationReport(
        is_valid=len(errors) == 0,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
    if raise_on_error and not report.is_valid:
        raise ValidationError("Dataset validation failed:\n- " + "\n- ".join(errors))
    return report
