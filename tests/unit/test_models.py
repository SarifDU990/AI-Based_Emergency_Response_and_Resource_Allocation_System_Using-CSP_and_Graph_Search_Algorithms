"""Unit tests for all 10+ validated domain models."""

import math

import pytest

from core.models import (
    AllocationPlan,
    AllocationResult,
    EmergencyRequest,
    EmergencyStation,
    EmergencyType,
    ExperimentResult,
    Hospital,
    HospitalCapability,
    NodeType,
    RescueTeam,
    ResourceStatus,
    RoadClass,
    RoadEdge,
    RoadNode,
    RouteResult,
    SeverityLevel,
    SimulationEvent,
    EventType,
    SolverStatus,
    StationType,
    TeamSpecialization,
    ValidationReport,
    Vehicle,
    VehicleType,
)
from utils.exceptions import ValidationError


def test_road_node_and_edge_validation() -> None:
    node = RoadNode("N1", "Farmgate", "Tejgaon", 23.7561, 90.3872, NodeType.INTERSECTION)
    assert node.node_id == "N1"

    edge = RoadEdge(
        edge_id="E1",
        u="N1",
        v="N2",
        length_km=5.0,
        road_class=RoadClass.ARTERIAL,
        base_speed_kmh=30.0,
        congestion_factor=1.5,
    )
    assert math.isclose(edge.travel_time_minutes, 15.0)
    edge.is_blocked = True
    assert math.isinf(edge.travel_time_minutes)

    with pytest.raises(ValidationError):
        RoadNode("N_BAD", "Invalid", "Dhaka", 95.0, 90.4)

    with pytest.raises(ValidationError):
        RoadEdge("E_LOOP", "N1", "N1", 1.0, RoadClass.LOCAL, 20.0)


def test_emergency_request_types_and_validation() -> None:
    assert EmergencyType.from_str("Road Accident") == EmergencyType.ROAD_ACCIDENT
    assert EmergencyType.from_str("Medical") == EmergencyType.MEDICAL
    assert EmergencyType.from_str("Fire") == EmergencyType.FIRE
    assert EmergencyType.from_str("Flood") == EmergencyType.FLOOD

    req = EmergencyRequest(
        emergency_id="EMG-001",
        emergency_type=EmergencyType.FIRE,
        location_node="N1",
        lat=23.75,
        lon=90.39,
        severity=SeverityLevel.CRITICAL,
        affected_people=3,
        deadline_min=45.0,
        required_vehicle_capabilities=frozenset({"fire_suppression"}),
        required_team_capabilities=frozenset({"firefighting"}),
        required_vehicle_types=(VehicleType.FIRE_BRIGADE,),
        required_team_skill=TeamSpecialization.FIREFIGHTER,
        requires_hospital=False,
    )
    assert req.required_hospital_capability is None
    assert req.requires_icu is False
    assert req.severity.numeric_rank == 4

    with pytest.raises(ValidationError):
        EmergencyRequest(
            emergency_id="EMG-BAD",
            emergency_type=EmergencyType.MEDICAL,
            location_node="N1",
            lat=23.75,
            lon=90.39,
            severity=SeverityLevel.HIGH,
            requires_hospital=True,
            required_hospital_capability=None,
        )


def test_vehicle_team_station_and_hospital_models() -> None:
    station = EmergencyStation(
        station_id="STN_1",
        name="Central Depot",
        station_type=StationType.AMBULANCE_DEPOT,
        node_id="N1",
        zone="Tejgaon",
        lat=23.75,
        lon=90.39,
        capacity=10,
    )
    vehicle = Vehicle(
        resource_id="V1",
        resource_type=VehicleType.AMBULANCE,
        current_node="N1",
        lat=23.75,
        lon=90.39,
        capacity=2,
        capabilities=frozenset({"basic_life_support"}),
        status=ResourceStatus.AVAILABLE,
        operating_cost=30.0,
        station_id=station.station_id,
    )
    team = RescueTeam(
        resource_id="T1",
        resource_type=TeamSpecialization.PARAMEDIC,
        current_node="N1",
        lat=23.75,
        lon=90.39,
        capacity=3,
        capabilities=frozenset({"first_aid"}),
        operating_cost=450.0,
        station_id=station.station_id,
    )
    hospital = Hospital(
        hospital_id="H1",
        name="Dhaka Medical (Synthetic)",
        node_id="N5",
        zone="Shahbagh",
        lat=23.7259,
        lon=90.3976,
        total_beds=100,
        available_beds=25,
        total_icu_beds=20,
        available_icu_beds=5,
        supported_capabilities=frozenset({HospitalCapability.TRAUMA, HospitalCapability.ICU}),
        trauma_level=1,
    )
    assert vehicle.vehicle_id == "V1"
    assert team.team_id == "T1"
    assert math.isclose(hospital.occupancy_ratio, 0.75)

    with pytest.raises(ValidationError):
        Hospital(
            hospital_id="H_BAD_ICU",
            name="Bad Hospital",
            node_id="N5",
            zone="Shahbagh",
            lat=23.7259,
            lon=90.3976,
            total_beds=20,
            available_beds=10,
            total_icu_beds=5,
            available_icu_beds=8,
        )


def test_allocation_route_event_and_experiment_models() -> None:
    route = RouteResult(
        algorithm="astar",
        start_node="N1",
        goal_node="N5",
        found=True,
        path=("N1", "N2", "N5"),
        total_cost=12.4,
        total_distance_km=4.8,
        total_time_min=12.4,
        hop_count=2,
        nodes_expanded=5,
        runtime_ms=0.42,
    )
    alloc = AllocationResult(
        emergency_id="EMG_0001",
        vehicle_id="V1",
        team_id="T1",
        hospital_id="H1",
        to_scene_path=route.path,
        dispatch_time_min=0.0,
        arrival_time_min=12.4,
        completion_time_min=30.0,
        total_distance_km=4.8,
        operating_cost=264.0,
    )
    plan = AllocationPlan(
        status=SolverStatus.FEASIBLE,
        results=[alloc],
        validation=ValidationReport(is_valid=True, violations=(), checked_assignments=1),
    )
    event = SimulationEvent(
        event_id="EVT_1",
        time_min=15.0,
        event_type=EventType.ROAD_BLOCKED,
        description="Road blocked due to waterlogging",
        payload={"edge_id": "EDGE_001"},
    )
    exp = ExperimentResult(
        run_id="RUN_1",
        algorithm_name="backjumping",
        heuristic_config="MRV+Degree+LCV",
        dataset_id="dhaka_synthetic_100_seed42",
        seed=42,
        runtime_ms=14.5,
        nodes_expanded=120,
        backtracks=4,
        domain_prunings=38,
        feasible=True,
        assigned_count=100,
        total_requests=100,
        avg_response_time_min=18.2,
        total_cost=12500.0,
        hard_constraints_valid=True,
    )
    assert plan.validation.is_valid
    assert event.event_type == EventType.ROAD_BLOCKED
    assert exp.feasible and exp.hard_constraints_valid
