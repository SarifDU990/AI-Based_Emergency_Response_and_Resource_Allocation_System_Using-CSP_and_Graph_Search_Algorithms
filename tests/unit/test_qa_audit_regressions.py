"""Adversarial & regression tests verifying QA audit fixes and algorithm invariants."""

from dataclasses import replace
import math

import pytest

from config.weights import SoftObjectiveWeights
from core.csp import (
    BinaryConstraint,
    CSPProblem,
    CSPSearchConfig,
    CSPVariable,
    GlobalConstraint,
    ObjectiveEvaluator,
    VariableKind,
    solve_backjumping,
    solve_backtracking,
)
from core.data import ScenarioDataset, ScenarioGenerator, validate_dataset
from core.graph import (
    DhakaRoadGraph,
    astar,
    bfs,
    dijkstra,
    dijkstra_all_targets,
    ucs,
)
from core.models import (
    AllocationResult,
    EmergencyRequest,
    EmergencyStatus,
    EmergencyType,
    EventType,
    Hospital,
    HospitalCapability,
    RoadClass,
    RoadEdge,
    RoadNode,
    SeverityLevel,
    SimulationEvent,
    SolverStatus,
)
from core.simulation import SimulationConfig, SimulationEngine
from utils.exceptions import GraphSearchError, ValidationError
from utils.seed_manager import SeedManager


def test_regression_objective_no_double_count_for_multi_vehicle_emergency() -> None:
    """Verify multi-vehicle records for one emergency count hospital beds only once."""
    emg = EmergencyRequest(
        emergency_id="EMG_M",
        emergency_type=EmergencyType.ROAD_ACCIDENT,
        location_node="N1",
        lat=23.75,
        lon=90.38,
        severity=SeverityLevel.CRITICAL,
        affected_people=4,
        deadline_min=40.0,
        required_vehicle_count=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )
    h1 = Hospital(
        "H1", "Hosp 1", "N2", "Zone1", 23.75, 90.39,
        total_beds=10, available_beds=10, total_icu_beds=4, available_icu_beds=4,
        supported_capabilities=frozenset({HospitalCapability.TRAUMA}),
    )
    h2 = Hospital(
        "H2", "Hosp 2", "N3", "Zone2", 23.76, 90.40,
        total_beds=10, available_beds=10, total_icu_beds=4, available_icu_beds=4,
        supported_capabilities=frozenset({HospitalCapability.TRAUMA}),
    )

    records = [
        AllocationResult("EMG_M", "V1", "T1", "H1", ("N1",), arrival_time_min=10.0, completion_time_min=20.0, total_distance_km=4.0, operating_cost=200.0),
        AllocationResult("EMG_M", "V2", "T2", "H1", ("N1",), arrival_time_min=10.0, completion_time_min=20.0, total_distance_km=4.0, operating_cost=200.0),
    ]
    weights = SoftObjectiveWeights(
        response_time_weight=0.0,
        operational_cost_weight=0.0,
        travel_distance_weight=0.0,
        critical_priority_weight=0.0,
        hospital_load_balance_weight=1.0,
        deadline_slack_penalty_weight=0.0,
    )
    bd = ObjectiveEvaluator(weights).evaluate(
        records,
        {"EMG_M": emg},
        {"H1": h1, "H2": h2},
    )
    # H1 occupancy = 4/10 = 0.4, H2 occupancy = 0/10 = 0.0 -> mean = 0.2, std = 0.2 -> 2*std = 0.4
    # (If double-counted, H1 would be 8/10 = 0.8 and 2*std would wrongly be 0.8!)
    assert math.isclose(bd.normalized_utilization_imbalance, 0.4, rel_tol=1e-5)
    assert math.isclose(bd.weighted_total_score, 0.4, rel_tol=1e-5)


def test_regression_abstract_csp_independent_validation_and_cbj_merge() -> None:
    """Verify CBJ conflict-set merging across multiple jumps and raw CSP validation."""
    # Chain conflict: X0 -> X2 -> X4, with X1 and X3 irrelevant in between!
    # X0 in {A, B}, X2 in {A}, X4 in {A}, constraints: X0 != X2 OR X2 != X4?
    # Specifically: X0 in {A, B}, X1 in {1, 2}, X2 in {A, B}, X3 in {1, 2}, X4 in {A}.
    # Constraints: (X0 != X2) and (X2 != X4).
    # Under X0='A': X2 must be 'B', then X4='A' vs X2='B' passes!
    # So invert for true multi-hop jump: X0 in {A, B}, X2 in {A, B}, X4 in {B};
    # Constraints: (X0 == X2) and (X2 == X4) -> under X0='A': X2='A' works, then X4='B' fails against X2!
    # X4 conf={X2}; jumps to X2, X2 has no other value compatible with X0='A', merges {X0}, jumps over X1 to X0!
    variables = {
        "X0": CSPVariable("X0", "E", VariableKind.VEHICLE, 0, ["A", "B"]),
        "X1": CSPVariable("X1", "E", VariableKind.VEHICLE, 1, ["1", "2", "3"]),
        "X2": CSPVariable("X2", "E", VariableKind.VEHICLE, 2, ["A", "B"]),
        "X3": CSPVariable("X3", "E", VariableKind.VEHICLE, 3, ["1", "2", "3"]),
        "X4": CSPVariable("X4", "E", VariableKind.VEHICLE, 4, ["B"]),
    }
    binary = [
        BinaryConstraint("EQ_0_2", "X0", "X2", "X0 == X2", lambda a, b: a == b),
        BinaryConstraint("EQ_2_4", "X2", "X4", "X2 == X4", lambda a, b: a == b),
    ]
    problem = CSPProblem({}, {}, {}, {}, variables, binary_constraints=binary)

    from core.csp import MatrixTravelOracle

    cbj_res = solve_backjumping(
        problem,
        MatrixTravelOracle({}),
        config=CSPSearchConfig(
            algorithm="backjumping",
            use_node_consistency=False,
            use_arc_consistency=False,
            propagation_mode="none",
            use_mrv=False,
            use_degree=False,
            use_lcv=False,
        ),
    )
    assert cbj_res.status == SolverStatus.FEASIBLE
    assert cbj_res.validation.is_valid
    assert cbj_res.assignment["X0"] == "B"
    assert cbj_res.assignment["X2"] == "B"
    assert cbj_res.assignment["X4"] == "B"
    assert cbj_res.backjumps >= 2  # Jumped X4->X2 and X2->X0!


def test_regression_duplicate_directed_edge_pair_rejected() -> None:
    ds = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=5)
    dup_edge = replace(ds.edges[0], edge_id="EDGE_DUP_PAIR")
    bad_ds = ScenarioDataset(
        metadata=ds.metadata,
        nodes=ds.nodes,
        edges=[*ds.edges, dup_edge],
        stations=ds.stations,
        hospitals=ds.hospitals,
        vehicles=ds.vehicles,
        rescue_teams=ds.rescue_teams,
        emergencies=ds.emergencies,
    )
    with pytest.raises(ValidationError, match="Duplicate directed edge"):
        validate_dataset(bad_ds)


def test_regression_cancel_completed_emergency_preserves_completed_state() -> None:
    ds = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=1)
    emg = replace(ds.emergencies[0], created_at_min=0.0, deadline_min=60.0)
    ds_one = replace(ds, emergencies=[emg])

    sim = SimulationEngine(ds_one, config=SimulationConfig(horizon_minutes=120.0))
    sim.run_to_end()
    assert sim.emergencies[emg.emergency_id].status == EmergencyStatus.COMPLETED

    # Inject late cancellation -> status must stay COMPLETED
    sim.schedule_event(
        SimulationEvent(
            "LATE_CANCEL",
            120.0,
            EventType.EMERGENCY_CANCELLED,
            "Late cancel attempt",
            {"emergency_id": emg.emergency_id},
        )
    )
    # Re-open running state just to trigger event processing cleanly at t=120
    sim._process_due_events(up_to_time=120.0)
    assert sim.emergencies[emg.emergency_id].status == EmergencyStatus.COMPLETED


def test_graph_search_start_equals_goal_and_negative_weight_guard() -> None:
    g = DhakaRoadGraph()
    g.add_node(RoadNode("A", "A", "Dhaka", 23.75, 90.38))
    g.add_node(RoadNode("B", "B", "Dhaka", 23.76, 90.39))
    edge = RoadEdge("E_AB", "A", "B", 1.5, RoadClass.ARTERIAL, 30.0, base_travel_cost=10.0)
    g.add_directed_edge(edge)

    # Start == Goal across all 4 algorithms
    for alg_fn in (bfs, ucs, dijkstra, astar):
        res = alg_fn(g, "A", "A", metric="time")
        assert res.found
        assert res.path == ("A",)
        assert res.hop_count == 0
        assert res.total_cost == 0.0

    # Mutate edge cost to negative -> weighted algorithms must reject with GraphSearchError
    edge.base_travel_cost = -5.0
    for alg_fn in (ucs, dijkstra, astar):
        with pytest.raises(GraphSearchError, match="Negative edge weight"):
            alg_fn(g, "A", "B", metric="cost")
    with pytest.raises(GraphSearchError, match="Negative edge weight"):
        dijkstra_all_targets(g, "A", metric="cost")
