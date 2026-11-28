"""Unit tests for mathematical CSP formulation, objective, priority, and validator."""

import math

import pytest

from config.weights import PriorityWeights, SoftObjectiveWeights
from core.csp import (
    CSPFormulationBuilder,
    IndependentConstraintValidator,
    MatrixTravelOracle,
    ObjectiveEvaluator,
    RouteTravelInfo,
    VariableKind,
    compute_emergency_priority,
    hospital_var_id,
    team_var_id,
    vehicle_var_id,
)
from core.models import (
    AllocationResult,
    EmergencyRequest,
    EmergencyType,
    Hospital,
    HospitalCapability,
    RescueTeam,
    ResourceStatus,
    SeverityLevel,
    TeamSpecialization,
    Vehicle,
    VehicleType,
)


def _worked_example_setup():
    """Construct the exact worked example documented in docs/csp_formulation.md."""
    e1 = EmergencyRequest(
        emergency_id="EMG_1",
        emergency_type=EmergencyType.MEDICAL,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=2,
        deadline_min=30.0,
        required_vehicle_capabilities=frozenset({"basic_life_support", "patient_transport"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        requires_icu=True,
        required_hospital_capability=HospitalCapability.ICU,
    )
    e2 = EmergencyRequest(
        emergency_id="EMG_2",
        emergency_type=EmergencyType.FIRE,
        location_node="N_TEJGAON",
        lat=23.7638,
        lon=90.3992,
        severity=SeverityLevel.HIGH,
        affected_people=0,
        deadline_min=45.0,
        required_vehicle_capabilities=frozenset({"fire_suppression"}),
        required_team_capabilities=frozenset({"firefighting"}),
        required_vehicle_types=(VehicleType.FIRE_BRIGADE,),
        required_team_skill=TeamSpecialization.FIREFIGHTER,
        min_team_size=4,
        requires_hospital=False,
    )

    v_amb = Vehicle(
        resource_id="V_AMB1",
        resource_type=VehicleType.AMBULANCE,
        current_node="N_MOHAKHALI",
        lat=23.7781,
        lon=90.3985,
        capacity=2,
        personnel_capacity=4,
        capabilities=frozenset({"basic_life_support", "patient_transport"}),
        operating_cost=30.0,
        fixed_dispatch_cost=120.0,
    )
    v_fire = Vehicle(
        resource_id="V_FIRE1",
        resource_type=VehicleType.FIRE_BRIGADE,
        current_node="N_TEJGAON",
        lat=23.7638,
        lon=90.3992,
        capacity=1,
        personnel_capacity=6,
        capabilities=frozenset({"fire_suppression"}),
        operating_cost=55.0,
        fixed_dispatch_cost=250.0,
    )

    t_med = RescueTeam(
        resource_id="T_MED1",
        resource_type=TeamSpecialization.PARAMEDIC,
        current_node="N_MOHAKHALI",
        lat=23.7781,
        lon=90.3985,
        capacity=3,
        capabilities=frozenset({"first_aid"}),
    )
    t_fire = RescueTeam(
        resource_id="T_FIRE1",
        resource_type=TeamSpecialization.FIREFIGHTER,
        current_node="N_TEJGAON",
        lat=23.7638,
        lon=90.3992,
        capacity=5,
        capabilities=frozenset({"firefighting"}),
    )

    h1 = Hospital(
        hospital_id="H_1",
        name="Shahbagh Medical (Synthetic)",
        node_id="N_SHAHBAGH",
        zone="Shahbagh",
        lat=23.7389,
        lon=90.3958,
        total_beds=50,
        available_beds=10,
        total_icu_beds=10,
        available_icu_beds=2,
        supported_capabilities=frozenset(
            {HospitalCapability.TRAUMA, HospitalCapability.ICU, HospitalCapability.GENERAL_EMERGENCY}
        ),
    )

    oracle = MatrixTravelOracle(
        {
            ("N_MOHAKHALI", "N_FARMGATE"): RouteTravelInfo(True, 3.0, 8.0, ("N_MOHAKHALI", "N_FARMGATE")),
            ("N_FARMGATE", "N_SHAHBAGH"): RouteTravelInfo(True, 4.0, 10.0, ("N_FARMGATE", "N_SHAHBAGH")),
            ("N_MOHAKHALI", "N_TEJGAON"): RouteTravelInfo(True, 2.0, 6.0, ("N_MOHAKHALI", "N_TEJGAON")),
            ("N_TEJGAON", "N_FARMGATE"): RouteTravelInfo(True, 2.5, 7.0, ("N_TEJGAON", "N_FARMGATE")),
        }
    )

    return [e1, e2], [v_amb, v_fire], [t_med, t_fire], [h1], oracle


def test_worked_example_variables_domains_objective_and_validation() -> None:
    emergencies, vehicles, teams, hospitals, oracle = _worked_example_setup()
    problem = CSPFormulationBuilder().build(
        emergencies=emergencies,
        vehicles=vehicles,
        rescue_teams=teams,
        hospitals=hospitals,
        travel_oracle=oracle,
    )

    assert len(problem.variables) == 5
    assert problem.variables[vehicle_var_id("EMG_1", 0)].domain == ["V_AMB1"]
    assert problem.variables[team_var_id("EMG_1", 0)].domain == ["T_MED1"]
    assert problem.variables[hospital_var_id("EMG_1")].domain == ["H_1"]
    assert problem.variables[vehicle_var_id("EMG_2", 0)].domain == ["V_FIRE1"]
    assert problem.variables[team_var_id("EMG_2", 0)].domain == ["T_FIRE1"]
    assert hospital_var_id("EMG_2") not in problem.variables
    assert problem.infeasibility_report.is_preliminary_feasible

    allocs = [
        AllocationResult(
            emergency_id="EMG_1",
            vehicle_id="V_AMB1",
            team_id="T_MED1",
            hospital_id="H_1",
            to_scene_path=("N_MOHAKHALI", "N_FARMGATE"),
            to_hospital_path=("N_FARMGATE", "N_SHAHBAGH"),
            dispatch_time_min=0.0,
            arrival_time_min=8.0,
            completion_time_min=28.0,
            total_distance_km=7.0,
            operating_cost=330.0,
        ),
        AllocationResult(
            emergency_id="EMG_2",
            vehicle_id="V_FIRE1",
            team_id="T_FIRE1",
            hospital_id=None,
            to_scene_path=("N_TEJGAON",),
            dispatch_time_min=0.0,
            arrival_time_min=0.0,
            completion_time_min=15.0,
            total_distance_km=0.0,
            operating_cost=250.0,
        ),
    ]

    report = IndependentConstraintValidator().validate_plan(
        results=allocs,
        emergencies=emergencies,
        vehicles=vehicles,
        rescue_teams=teams,
        hospitals=hospitals,
        travel_oracle=oracle,
    )
    assert report.is_valid
    assert report.violations == ()

    breakdown = ObjectiveEvaluator(SoftObjectiveWeights()).evaluate(
        allocs,
        {e.emergency_id: e for e in emergencies},
        {h.hospital_id: h for h in hospitals},
    )
    assert math.isclose(breakdown.normalized_response_time, (8.0 / 30.0 + 0.0) / 2.0, rel_tol=1e-4)
    assert math.isclose(breakdown.normalized_operational_cost, (330.0 + 250.0) / 10000.0, rel_tol=1e-4)
    assert math.isclose(breakdown.normalized_travel_distance, 7.0 / 80.0, rel_tol=1e-4)


def test_multi_resource_emergency_variables_and_global_capacity() -> None:
    emergencies, vehicles, teams, hospitals, oracle = _worked_example_setup()
    # Add second ambulance and team to serve an emergency needing 2 vehicles & 2 teams
    v_amb2 = Vehicle(
        resource_id="V_AMB2",
        resource_type=VehicleType.AMBULANCE,
        current_node="N_MOHAKHALI",
        lat=23.7781,
        lon=90.3985,
        capacity=2,
        personnel_capacity=4,
        capabilities=frozenset({"basic_life_support", "patient_transport"}),
    )
    t_med2 = RescueTeam(
        resource_id="T_MED2",
        resource_type=TeamSpecialization.PARAMEDIC,
        current_node="N_MOHAKHALI",
        lat=23.7781,
        lon=90.3985,
        capacity=3,
        capabilities=frozenset({"first_aid"}),
    )
    multi_emg = EmergencyRequest(
        emergency_id="EMG_MULTI",
        emergency_type=EmergencyType.ROAD_ACCIDENT,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=4,  # Exceeds single ambulance capacity (2), fits 2 ambulances (4)
        deadline_min=40.0,
        required_vehicle_capabilities=frozenset({"patient_transport"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        required_vehicle_count=2,
        required_team_count=2,
        min_team_size=5,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )
    hospitals[0].available_beds = 4  # Enough for 4 people

    problem = CSPFormulationBuilder().build(
        emergencies=[multi_emg],
        vehicles=[vehicles[0], v_amb2],
        rescue_teams=[teams[0], t_med2],
        hospitals=hospitals,
        travel_oracle=oracle,
    )

    veh_vars = [v for v in problem.variables.values() if v.kind == VariableKind.VEHICLE]
    team_vars = [v for v in problem.variables.values() if v.kind == VariableKind.TEAM]
    assert len(veh_vars) == 2
    assert len(team_vars) == 2

    # Valid 2-vehicle/2-team allocation
    valid_records = [
        AllocationResult("EMG_MULTI", "V_AMB1", "T_MED1", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
        AllocationResult("EMG_MULTI", "V_AMB2", "T_MED2", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
    ]
    ok_report = IndependentConstraintValidator().validate_plan(
        results=valid_records,
        emergencies=[multi_emg],
        vehicles=[vehicles[0], v_amb2],
        rescue_teams=[teams[0], t_med2],
        hospitals=hospitals,
        travel_oracle=oracle,
    )
    assert ok_report.is_valid

    # Invalid: duplicate vehicle across both slots
    dup_records = [
        AllocationResult("EMG_MULTI", "V_AMB1", "T_MED1", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
        AllocationResult("EMG_MULTI", "V_AMB1", "T_MED2", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
    ]
    bad_report = IndependentConstraintValidator().validate_plan(
        results=dup_records,
        emergencies=[multi_emg],
        vehicles=[vehicles[0], v_amb2],
        rescue_teams=[teams[0], t_med2],
        hospitals=hospitals,
        travel_oracle=oracle,
    )
    assert not bad_report.is_valid
    assert any("distinct vehicles" in v.lower() or "multiple times" in v.lower() for v in bad_report.violations)


def test_validator_rejects_every_hard_constraint_violation() -> None:
    emergencies, vehicles, teams, hospitals, oracle = _worked_example_setup()
    e1 = emergencies[0]
    v_amb, v_fire = vehicles
    t_med, _t_fire = teams
    h1 = hospitals[0]
    validator = IndependentConstraintValidator()

    # 1. Wrong vehicle type & capability
    bad_veh = validator.validate_plan(
        results=[AllocationResult("EMG_1", "V_FIRE1", "T_MED1", "H_1", ("N_TEJGAON", "N_FARMGATE"), arrival_time_min=7.0, completion_time_min=20.0)],
        emergencies=[e1], vehicles=vehicles, rescue_teams=teams, hospitals=hospitals, travel_oracle=oracle,
    )
    assert not bad_veh.is_valid

    # 2. Deadline missed
    e1_tight = EmergencyRequest(
        emergency_id="EMG_1",
        emergency_type=EmergencyType.MEDICAL,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=2,
        deadline_min=5.0,  # Travel takes 8 min!
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.ICU,
    )
    late = validator.validate_plan(
        results=[AllocationResult("EMG_1", "V_AMB1", "T_MED1", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0)],
        emergencies=[e1_tight], vehicles=[v_amb], rescue_teams=[t_med], hospitals=[h1], travel_oracle=oracle,
    )
    assert not late.is_valid
    assert any("deadline" in v.lower() for v in late.violations)

    # 3. Hospital ICU capacity exceeded across two emergencies
    e1_copy = EmergencyRequest(
        emergency_id="EMG_1B",
        emergency_type=EmergencyType.MEDICAL,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=2,
        deadline_min=30.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        requires_hospital=True,
        requires_icu=True,
        required_hospital_capability=HospitalCapability.ICU,
    )
    v_amb2 = Vehicle("V_AMB2", VehicleType.AMBULANCE, "N_MOHAKHALI", 23.77, 90.39, 2, frozenset({"basic_life_support", "patient_transport"}))
    t_med2 = RescueTeam("T_MED2", TeamSpecialization.PARAMEDIC, "N_MOHAKHALI", 23.77, 90.39, 3, frozenset({"first_aid"}))
    icu_over = validator.validate_plan(
        results=[
            AllocationResult("EMG_1", "V_AMB1", "T_MED1", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
            AllocationResult("EMG_1B", "V_AMB2", "T_MED2", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0),
        ],
        emergencies=[e1, e1_copy],
        vehicles=[v_amb, v_amb2],
        rescue_teams=[t_med, t_med2],
        hospitals=[h1],  # available_icu_beds = 2, demand = 2 + 2 = 4!
        travel_oracle=oracle,
    )
    assert not icu_over.is_valid
    assert any("icu" in v.lower() for v in icu_over.violations)

    # 4. Unavailable / failed vehicle
    v_amb.status = ResourceStatus.FAILED
    failed_res = validator.validate_plan(
        results=[AllocationResult("EMG_1", "V_AMB1", "T_MED1", "H_1", ("N_MOHAKHALI", "N_FARMGATE"), arrival_time_min=8.0, completion_time_min=20.0)],
        emergencies=[e1], vehicles=[v_amb], rescue_teams=[t_med], hospitals=[h1], travel_oracle=oracle,
    )
    assert not failed_res.is_valid


def test_infeasibility_diagnostics_and_priority_ordering() -> None:
    emergencies, vehicles, teams, hospitals, oracle = _worked_example_setup()
    # Mark ambulance FAILED -> empty vehicle domain for EMG_1
    vehicles[0].status = ResourceStatus.FAILED

    problem = CSPFormulationBuilder().build(
        emergencies=emergencies,
        vehicles=vehicles,
        rescue_teams=teams,
        hospitals=hospitals,
        travel_oracle=oracle,
    )
    assert problem.has_empty_domain()
    assert not problem.infeasibility_report.is_preliminary_feasible
    assert vehicle_var_id("EMG_1", 0) in problem.infeasibility_report.empty_domain_vars

    p_crit = compute_emergency_priority(emergencies[0], current_time_min=0.0, weights=PriorityWeights())
    p_high = compute_emergency_priority(emergencies[1], current_time_min=0.0, weights=PriorityWeights())
    assert 0.0 <= p_high < p_crit <= 1.0
