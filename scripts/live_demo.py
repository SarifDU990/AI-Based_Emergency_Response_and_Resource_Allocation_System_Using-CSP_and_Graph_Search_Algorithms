"""Reproducible live demonstration script for Dhaka Emergency Response AI."""

from dataclasses import replace
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.allocation import IntegratedAllocationConfig, ResourceAllocationEngine
from core.csp import (
    CSPFormulationBuilder,
    CSPSearchConfig,
    ConsistencyPropagator,
    compare_csp_algorithms,
)
from core.data import ScenarioGenerator
from core.graph import DhakaRoadGraph, GraphTravelOracle, compare_graph_search_algorithms
from core.models import (
    EmergencyRequest,
    EmergencyType,
    EventType,
    HospitalCapability,
    SeverityLevel,
    SimulationEvent,
    TeamSpecialization,
    VehicleType,
)
from core.simulation import SimulationConfig, SimulationEngine
from utils.seed_manager import SeedManager


def main() -> None:
    print("=== DHAKA EMERGENCY RESPONSE AI: REPRODUCIBLE LIVE DEMONSTRATION ===")
    seed_mgr = SeedManager(42)

    # 1. Limited fleet (2 Ambulances, 1 Fire Brigade) vs 5 prioritized emergencies
    base = ScenarioGenerator(seed_mgr).generate_scenario(
        request_count=1,
        ambulance_count=2,
        fire_brigade_count=1,
        rescue_vehicle_count=0,
    )
    e1 = EmergencyRequest(
        "DEMO_E1", EmergencyType.MEDICAL, "N_FARMGATE", 23.7561, 90.3872,
        SeverityLevel.CRITICAL, affected_people=2, deadline_min=45.0, created_at_min=0.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        requires_hospital=True, requires_icu=True,
        required_hospital_capability=HospitalCapability.CARDIAC,
    )
    e2 = EmergencyRequest(
        "DEMO_E2", EmergencyType.FIRE, "N_TEJGAON", 23.7638, 90.3992,
        SeverityLevel.HIGH, affected_people=0, deadline_min=50.0, created_at_min=0.0,
        required_vehicle_capabilities=frozenset({"fire_suppression"}),
        required_team_capabilities=frozenset({"firefighting"}),
        required_vehicle_types=(VehicleType.FIRE_BRIGADE,),
        required_team_skill=TeamSpecialization.FIREFIGHTER,
        requires_hospital=False,
    )
    e3 = EmergencyRequest(
        "DEMO_E3", EmergencyType.MEDICAL, "N_SHAHBAGH", 23.7389, 90.3958,
        SeverityLevel.MEDIUM, affected_people=1, deadline_min=75.0, created_at_min=0.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.GENERAL_EMERGENCY,
    )
    e4 = EmergencyRequest(
        "DEMO_E4", EmergencyType.MEDICAL, "N_MIRPUR10", 23.8069, 90.3687,
        SeverityLevel.LOW, affected_people=1, deadline_min=110.0, created_at_min=0.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.GENERAL_EMERGENCY,
    )
    demo_ds = replace(base, emergencies=[e1, e2, e3, e4])
    graph = DhakaRoadGraph.from_dataset(demo_ds)

    print(f"\n[Step 1] Fleet: {len(demo_ds.vehicles)} vehicles | Requests: {len(demo_ds.emergencies)}")

    # 2. Priority-ordered allocation with partial hard-valid subset (3 vehicles < 4 emergencies)
    outcome = ResourceAllocationEngine(
        IntegratedAllocationConfig(
            route_algorithm="astar",
            csp_config=CSPSearchConfig(algorithm="backjumping", propagation_mode="none"),
            allow_partial_priority_allocation=True,
        )
    ).allocate(
        emergencies=demo_ds.emergencies,
        vehicles=demo_ds.vehicles,
        rescue_teams=demo_ds.rescue_teams,
        hospitals=demo_ds.hospitals,
        graph=graph,
    )
    print(f"[Step 2] Allocation Status: {outcome.plan.status.value} | Valid: {outcome.plan.validation.is_valid}")
    print(f"  Assigned: {outcome.assigned_emergencies} | Pending/Unserved: {outcome.unserved_emergencies}")
    for rec in outcome.plan.results:
        print(
            f"  -> {rec.emergency_id}: {rec.vehicle_id} + {rec.team_id} -> Hosp={rec.hospital_id} "
            f"| Arrival={rec.arrival_time_min:.2f}m | Route={' -> '.join(rec.to_scene_path)}"
        )

    # 3. Route Optimization Comparison (N_MOHAKHALI -> N_SHAHBAGH)
    print("\n[Step 3] Graph Search Comparison (N_MOHAKHALI -> N_SHAHBAGH, metric=time):")
    for r in compare_graph_search_algorithms(graph, "N_MOHAKHALI", "N_SHAHBAGH", metric="time"):
        print(
            f"  {r.algorithm.upper():8s} | hops={r.hop_count} | dist={r.total_distance_km:.2f}km "
            f"| time={r.total_time_min:.2f}m | expanded={r.nodes_expanded} | path={'->'.join(r.path)}"
        )

    # 4. CSP 6-Algorithm Comparison on the feasible 3-emergency wave (E1, E2, E3)
    oracle = GraphTravelOracle(graph, algorithm="astar", metric="time")
    wave3 = CSPFormulationBuilder().build(
        emergencies=[e1, e2, e3],
        vehicles=demo_ds.vehicles,
        rescue_teams=demo_ds.rescue_teams,
        hospitals=demo_ds.hospitals,
        travel_oracle=oracle,
    )
    print("\n[Step 4] CSP 6-Algorithm Comparison on 3-Emergency Wave:")
    for row in compare_csp_algorithms(wave3, oracle):
        print(
            f"  {row.name:36s} | {row.status.value:8s} | nodes={row.explored_nodes:3d} "
            f"| bt={row.backtracks:2d} | bj={row.backjumps:2d} | valid={row.hard_constraints_valid}"
        )

    # 5. Dynamic Simulation: Road Blockage + Reallocation over time
    print("\n[Step 5] Dynamic Simulation (Block N_MOHAKHALI->N_FARMGATE at t=2m, Vehicle Breakdown at t=5m):")
    sim = SimulationEngine(
        demo_ds,
        initial_events=[
            SimulationEvent(
                "DEMO_BLK", 2.0, EventType.ROAD_BLOCKED, "Block Mohakhali-Farmgate",
                {"u": "N_MOHAKHALI", "v": "N_FARMGATE", "both_directions": True, "reason": "Demonstration blockage"},
            ),
            SimulationEvent(
                "DEMO_VEH_FAIL", 5.0, EventType.VEHICLE_BREAKDOWN, "Breakdown on VEH_AMB_001",
                {"vehicle_id": "VEH_AMB_001"},
            ),
        ],
        config=SimulationConfig(horizon_minutes=120.0, default_step_minutes=15.0),
    )
    sim.run_to_end()
    print(f"  Simulation History Valid: {sim.validate_simulation_history().is_valid}")
    print(f"  Completed Allocations: {len(sim.completed_allocations)}")
    for ev in sim.event_log[:8]:
        print(f"  t={ev.time_min:5.1f}m | {ev.event_type.value:22s} | {ev.description} | changes={ev.allocation_changes}")


if __name__ == "__main__":
    main()
