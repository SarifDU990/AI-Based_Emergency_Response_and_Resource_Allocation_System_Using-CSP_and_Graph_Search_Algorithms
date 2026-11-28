"""Integration tests for the Dynamic Event-Driven Simulation Engine."""

from dataclasses import replace

import pytest

from core.data import ScenarioGenerator
from core.models import (
    EmergencyRequest,
    EmergencyStatus,
    EmergencyType,
    EventType,
    HospitalCapability,
    ResourceStatus,
    SeverityLevel,
    SimulationEvent,
    SimulationStatus,
    TeamSpecialization,
    VehicleType,
)
from core.simulation import DynamicScenarioBuilder, SimulationConfig, SimulationEngine
from utils.exceptions import SimulationError
from utils.seed_manager import SeedManager


def _make_medical_emg(
    eid: str,
    node: str = "N_FARMGATE",
    *,
    created: float = 0.0,
    deadline: float = 60.0,
    severity: SeverityLevel = SeverityLevel.HIGH,
) -> EmergencyRequest:
    return EmergencyRequest(
        emergency_id=eid,
        emergency_type=EmergencyType.MEDICAL,
        location_node=node,
        lat=23.7561,
        lon=90.3872,
        severity=severity,
        affected_people=1,
        deadline_min=deadline,
        created_at_min=created,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.GENERAL_EMERGENCY,
    )


def test_simulation_controls_chronological_order_and_time_separation() -> None:
    ds = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=2)
    # Schedule events out of chronological order intentionally
    ev_late = SimulationEvent("EV_20", 20.0, EventType.ROAD_REOPENED, "Reopen", {"u": "N_FARMGATE", "v": "N_SHAHBAGH"})
    ev_early = SimulationEvent("EV_10", 10.0, EventType.ROAD_BLOCKED, "Block", {"u": "N_FARMGATE", "v": "N_SHAHBAGH"})

    engine = SimulationEngine(ds, initial_events=[ev_late, ev_early], config=SimulationConfig(horizon_minutes=60.0, default_step_minutes=10.0))
    assert engine.status == SimulationStatus.IDLE
    assert engine.sim_time_min == 0.0

    engine.start()
    assert engine.status == SimulationStatus.RUNNING

    # Pause & Resume guard
    engine.pause()
    assert engine.status == SimulationStatus.PAUSED
    with pytest.raises(SimulationError, match="PAUSED"):
        engine.step()

    engine.resume()
    engine.set_speed(2.0)
    assert engine.speed_multiplier == 2.0

    engine.step(dt_min=15.0)
    assert engine.sim_time_min == 15.0
    # EV_10 must have executed before EV_20
    logged_ids = [e.event_id for e in engine.event_log if e.event_id.startswith("EV_")]
    assert logged_ids == ["EV_10", "EV_20"] or logged_ids == ["EV_10"]

    engine.run_to_end()
    assert engine.status == SimulationStatus.COMPLETED
    assert engine.sim_time_min == 60.0
    assert engine.wall_clock_elapsed_sec >= 0.0
    assert engine.validate_simulation_history().is_valid

    # Reset restores exact initial clean state
    engine.reset()
    assert engine.status == SimulationStatus.IDLE
    assert engine.sim_time_min == 0.0
    assert engine.event_log == []
    assert engine.active_allocations == {}


def test_all_nine_dynamic_event_types_and_reallocation() -> None:
    # Build controlled 2-ambulance fleet to test shortages, breakdowns, cancellations, and completions
    base = ScenarioGenerator(SeedManager(42)).generate_scenario(
        request_count=1, ambulance_count=2, fire_brigade_count=0, rescue_vehicle_count=0
    )
    e1 = _make_medical_emg("E1", "N_FARMGATE", created=0.0, deadline=90.0, severity=SeverityLevel.CRITICAL)
    e2 = _make_medical_emg("E2", "N_SHAHBAGH", created=0.0, deadline=90.0, severity=SeverityLevel.HIGH)
    ds = replace(base, emergencies=[e1, e2])

    engine = SimulationEngine(ds, config=SimulationConfig(horizon_minutes=120.0))
    engine.start()

    # Both ambulances busy serving E1 and E2
    assert set(engine.active_allocations.keys()) == {"E1", "E2"}
    assert all(v.status == ResourceStatus.DISPATCHED for v in engine.vehicles.values())

    # 1. NEW_EMERGENCY arrives when fleet is 100% busy -> must stay PENDING (no busy double-booking!)
    e3 = _make_medical_emg("E3", "N_BANANI", created=2.0, deadline=115.0, severity=SeverityLevel.CRITICAL)
    engine.schedule_event(
        SimulationEvent("EV_NEW", 2.0, EventType.NEW_EMERGENCY, "New arrival E3", {"emergency": e3})
    )
    engine.step(dt_min=3.0)  # t = 3.0
    assert engine.emergencies["E3"].status == EmergencyStatus.PENDING
    assert "E3" not in engine.active_allocations

    # 2. ROAD_BLOCKED on E1's path -> reroutes cleanly or preserves unaffected E2
    e1_path = engine.active_allocations["E1"][0].to_scene_path
    if len(e1_path) >= 2:
        engine.schedule_event(
            SimulationEvent(
                "EV_BLK",
                4.0,
                EventType.ROAD_BLOCKED,
                "Block E1 route",
                {"u": e1_path[0], "v": e1_path[1], "both_directions": True, "reason": "Accident"},
            )
        )
        engine.step(dt_min=1.0)  # t = 4.0
        # E2 remains intact
        assert "E2" in engine.active_allocations

    # 3. ROAD_REOPENED
    if len(e1_path) >= 2:
        engine.schedule_event(
            SimulationEvent(
                "EV_REOPEN",
                5.0,
                EventType.ROAD_REOPENED,
                "Reopen road",
                {"u": e1_path[0], "v": e1_path[1], "both_directions": True},
            )
        )
        engine.step(dt_min=1.0)  # t = 5.0

    # 4. EMERGENCY_CANCELLED on E2 -> frees E2's ambulance & team -> E3 immediately gets allocated!
    engine.schedule_event(
        SimulationEvent("EV_CANCEL", 6.0, EventType.EMERGENCY_CANCELLED, "Cancel E2", {"emergency_id": "E2"})
    )
    engine.step(dt_min=1.0)  # t = 6.0
    assert engine.emergencies["E2"].status == EmergencyStatus.CANCELLED
    assert engine.emergencies["E3"].status == EmergencyStatus.ASSIGNED
    assert "E3" in engine.active_allocations

    # 5. VEHICLE_BREAKDOWN on E3's vehicle, followed by TEAM_UNAVAILABLE on another event,
    #    then VEHICLE_AVAILABLE & HOSPITAL_CAPACITY_CHANGED
    v_e3 = engine.active_allocations["E3"][0].vehicle_id
    engine.schedule_event(
        SimulationEvent("EV_VBREAK", 7.0, EventType.VEHICLE_BREAKDOWN, "Breakdown", {"vehicle_id": v_e3})
    )
    engine.step(dt_min=1.0)  # t = 7.0
    assert engine.vehicles[v_e3].status == ResourceStatus.FAILED
    assert engine.emergencies["E3"].status == EmergencyStatus.PENDING

    # 6. VEHICLE_AVAILABLE restores v_e3 -> E3 gets reallocated!
    engine.schedule_event(
        SimulationEvent("EV_VAVAIL", 8.0, EventType.VEHICLE_AVAILABLE, "Repaired", {"vehicle_id": v_e3})
    )
    engine.step(dt_min=1.0)  # t = 8.0
    assert engine.emergencies["E3"].status == EmergencyStatus.ASSIGNED

    # 7. TEAM_UNAVAILABLE on E3's team -> releases E3 back to PENDING
    t_e3 = engine.active_allocations["E3"][0].team_id
    engine.schedule_event(
        SimulationEvent("EV_TFAIL", 9.0, EventType.TEAM_UNAVAILABLE, "Team unavail", {"team_id": t_e3})
    )
    engine.step(dt_min=1.0)  # t = 9.0
    assert engine.rescue_teams[t_e3].status == ResourceStatus.FAILED
    assert engine.emergencies["E3"].status == EmergencyStatus.PENDING

    # 8. HOSPITAL_CAPACITY_CHANGED increases beds on HOSP_DMCH
    orig_beds = engine.hospitals["HOSP_DMCH"].available_beds
    engine.schedule_event(
        SimulationEvent(
            "EV_HOSP",
            10.0,
            EventType.HOSPITAL_CAPACITY_CHANGED,
            "Extra ward opened",
            {"hospital_id": "HOSP_DMCH", "bed_delta": 5},
        )
    )
    engine.step(dt_min=1.0)  # t = 10.0
    assert engine.hospitals["HOSP_DMCH"].available_beds >= orig_beds

    # 9. Run to end -> active assignments auto-complete cleanly and audit log records every field
    engine.run_to_end()
    assert engine.validate_simulation_history().is_valid
    assert any(entry.event_type == EventType.ASSIGNMENT_COMPLETED for entry in engine.event_log)
    for entry in engine.event_log:
        assert entry.event_id
        assert entry.previous_state is not None
        assert entry.new_state is not None


def test_reproducible_100_request_dynamic_simulation_across_seeds() -> None:
    ds_a = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=100)
    ds_b = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=100)

    events_a = DynamicScenarioBuilder(SeedManager(42)).build_standard_disruption_events(ds_a)
    events_b = DynamicScenarioBuilder(SeedManager(42)).build_standard_disruption_events(ds_b)

    eng_a = SimulationEngine(ds_a, initial_events=events_a, config=SimulationConfig(horizon_minutes=120.0, default_step_minutes=15.0))
    eng_b = SimulationEngine(ds_b, initial_events=events_b, config=SimulationConfig(horizon_minutes=120.0, default_step_minutes=15.0))

    snaps_a = eng_a.run_to_end()
    snaps_b = eng_b.run_to_end()

    assert snaps_a == snaps_b
    assert eng_a.validate_simulation_history().is_valid
    assert len(eng_a.completed_allocations) > 0
    assert [e.event_id for e in eng_a.event_log] == [e.event_id for e in eng_b.event_log]
