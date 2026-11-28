"""End-to-end integration tests combining Dhaka Graph, Manual Search, CSP, and Allocation."""

from dataclasses import replace

from core.allocation import IntegratedAllocationConfig, ResourceAllocationEngine
from core.csp import CSPSearchConfig
from core.data import ScenarioGenerator
from core.graph import DhakaRoadGraph
from core.models import (
    EmergencyRequest,
    EmergencyType,
    HospitalCapability,
    SeverityLevel,
    SolverStatus,
    TeamSpecialization,
    VehicleType,
)
from utils.seed_manager import SeedManager


def test_full_integrated_allocation_across_route_algorithms_and_solvers() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=6)
    graph = DhakaRoadGraph.from_dataset(dataset)

    for route_alg in ("astar", "dijkstra", "ucs", "bfs"):
        for csp_alg in ("backtracking", "backjumping", "local_search"):
            cfg = IntegratedAllocationConfig(
                route_algorithm=route_alg,  # type: ignore[arg-type]
                route_metric="time",
                csp_config=CSPSearchConfig(
                    algorithm=csp_alg,  # type: ignore[arg-type]
                    propagation_mode="none" if csp_alg == "backjumping" else "forward_checking",
                    seed=42,
                ),
            )
            outcome = ResourceAllocationEngine(cfg).allocate(
                emergencies=dataset.emergencies,
                vehicles=dataset.vehicles,
                rescue_teams=dataset.rescue_teams,
                hospitals=dataset.hospitals,
                graph=graph,
            )
            assert outcome.plan.status == SolverStatus.FEASIBLE
            assert outcome.plan.validation.is_valid
            assert len(outcome.assigned_emergencies) == 6
            assert outcome.pending_emergencies == []
            assert outcome.unserved_emergencies == []
            for rec in outcome.plan.results:
                assert len(rec.to_scene_path) >= 1


def test_multi_resource_emergency_integration() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=2)
    graph = DhakaRoadGraph.from_dataset(dataset)

    multi_emg = EmergencyRequest(
        emergency_id="EMG_MAJOR_ACCIDENT",
        emergency_type=EmergencyType.ROAD_ACCIDENT,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=4,  # Needs 2 ambulances (capacity 2 each)
        deadline_min=45.0,
        required_vehicle_capabilities=frozenset({"patient_transport"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        required_vehicle_count=2,
        required_team_count=1,
        min_team_size=2,
        requires_hospital=True,
        requires_icu=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )

    outcome = ResourceAllocationEngine().allocate(
        emergencies=[multi_emg],
        vehicles=dataset.vehicles,
        rescue_teams=dataset.rescue_teams,
        hospitals=dataset.hospitals,
        graph=graph,
    )
    assert outcome.plan.status == SolverStatus.FEASIBLE
    assert outcome.plan.validation.is_valid
    assert len(outcome.plan.results) == 2
    assert len({r.vehicle_id for r in outcome.plan.results}) == 2
    assert outcome.hospital_recommendations["EMG_MAJOR_ACCIDENT"][0].is_eligible


def test_infeasible_overload_and_blockage_deadline_diagnostics() -> None:
    # 100 simultaneous requests vs 30 vehicles -> strict single-wave CSP is INFEASIBLE
    dataset_100 = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=100)
    graph_100 = DhakaRoadGraph.from_dataset(dataset_100)

    strict_outcome = ResourceAllocationEngine(
        IntegratedAllocationConfig(allow_partial_priority_allocation=False)
    ).allocate(
        emergencies=dataset_100.emergencies,
        vehicles=dataset_100.vehicles,
        rescue_teams=dataset_100.rescue_teams,
        hospitals=dataset_100.hospitals,
        graph=graph_100,
    )
    assert strict_outcome.plan.status == SolverStatus.INFEASIBLE
    assert strict_outcome.assigned_emergencies == []
    assert len(strict_outcome.pending_emergencies) == 100
    assert len(strict_outcome.unserved_emergencies) == 100
    assert strict_outcome.resource_shortages["total_vehicle_deficit"] == 70
    assert len(strict_outcome.failure_reasons_by_emergency) == 100

    # Explicit partial priority fallback serves highest-priority subset validly
    partial_outcome = ResourceAllocationEngine(
        IntegratedAllocationConfig(allow_partial_priority_allocation=True)
    ).allocate(
        emergencies=dataset_100.emergencies,
        vehicles=dataset_100.vehicles,
        rescue_teams=dataset_100.rescue_teams,
        hospitals=dataset_100.hospitals,
        graph=graph_100,
    )
    assert partial_outcome.plan.status == SolverStatus.PARTIAL_FALLBACK
    assert partial_outcome.plan.validation.is_valid
    assert 0 < len(partial_outcome.assigned_emergencies) <= 30
    assert len(partial_outcome.assigned_emergencies) + len(partial_outcome.unserved_emergencies) == 100

    # Isolate N_UTTARA completely -> inaccessible destination reported explicitly
    dataset_small = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=1)
    graph_blocked = DhakaRoadGraph.from_dataset(dataset_small)
    graph_blocked.block_road("N_AIRPORT", "N_UTTARA", reason="Bridge collapse", both_directions=True)

    isolated_emg = replace(
        dataset_small.emergencies[0],
        emergency_id="EMG_ISOLATED",
        location_node="N_UTTARA",
        lat=23.8680,
        lon=90.3980,
    )
    tight_emg = replace(
        dataset_small.emergencies[0],
        emergency_id="EMG_DEADLINE_IMPOSSIBLE",
        location_node="N_BANANI",
        lat=23.7937,
        lon=90.4066,
        deadline_min=0.5,
        created_at_min=0.0,
    )

    diag_outcome = ResourceAllocationEngine().allocate(
        emergencies=[isolated_emg, tight_emg],
        vehicles=dataset_small.vehicles,
        rescue_teams=dataset_small.rescue_teams,
        hospitals=dataset_small.hospitals,
        graph=graph_blocked,
    )
    assert diag_outcome.plan.status == SolverStatus.INFEASIBLE
    assert "EMG_ISOLATED" in diag_outcome.inaccessible_emergencies
    assert "EMG_DEADLINE_IMPOSSIBLE" in diag_outcome.deadline_violations
    assert any("inaccessible" in r.lower() for r in diag_outcome.failure_reasons_by_emergency["EMG_ISOLATED"])
    assert any("deadline" in r.lower() for r in diag_outcome.failure_reasons_by_emergency["EMG_DEADLINE_IMPOSSIBLE"])
