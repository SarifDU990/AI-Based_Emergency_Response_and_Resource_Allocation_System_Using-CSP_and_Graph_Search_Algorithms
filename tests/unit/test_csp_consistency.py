"""Comprehensive unit tests for Node Consistency, Arc Consistency, and AC-3."""

from core.csp import (
    BinaryConstraint,
    CSPFormulationBuilder,
    CSPProblem,
    CSPVariable,
    ConsistencyPropagator,
    MatrixTravelOracle,
    RouteTravelInfo,
    UnaryConstraint,
    VariableKind,
    apply_domains,
    enforce_arc_consistency,
    enforce_node_consistency,
    hospital_var_id,
    revise,
    run_ac3,
    snapshot_domains,
    team_var_id,
    vehicle_var_id,
)
from core.models import (
    EmergencyRequest,
    EmergencyType,
    Hospital,
    HospitalCapability,
    RescueTeam,
    SeverityLevel,
    TeamSpecialization,
    Vehicle,
    VehicleType,
)


def _simple_problem(
    domains: dict[str, list[str]],
    unary: list[UnaryConstraint] | None = None,
    binary: list[BinaryConstraint] | None = None,
) -> CSPProblem:
    variables = {
        vid: CSPVariable(
            var_id=vid,
            emergency_id="EMG_TEST",
            kind=VariableKind.VEHICLE,
            slot_index=idx,
            domain=list(vals),
        )
        for idx, (vid, vals) in enumerate(domains.items())
    }
    return CSPProblem(
        emergencies={},
        vehicles={},
        rescue_teams={},
        hospitals={},
        variables=variables,
        unary_constraints=unary or [],
        binary_constraints=binary or [],
    )


# --- Test Case 1: Already Consistent CSP ---

def test_already_consistent_csp_leaves_domains_unchanged() -> None:
    problem = _simple_problem(
        domains={"X1": ["A", "B"], "X2": ["B", "C"]},
        unary=[UnaryConstraint("U1", "X1", "Non-empty", lambda v: v in {"A", "B"})],
        binary=[BinaryConstraint("B1", "X1", "X2", "Distinct", lambda a, b: a != b)],
    )

    nc_res = enforce_node_consistency(problem, record_trace=True)
    assert nc_res.is_consistent
    assert nc_res.total_pruned == 0
    assert nc_res.domains_before == nc_res.domains_after

    ac3_res = run_ac3(problem, record_trace=True)
    assert ac3_res.is_consistent
    assert ac3_res.total_pruned == 0
    assert ac3_res.revisions_performed == 0
    assert ac3_res.domains_before == ac3_res.domains_after


# --- Test Case 2: Inconsistent CSP ---

def test_inconsistent_csp_detected_by_ac3_and_node_consistency() -> None:
    # Binary inconsistency: X1 != X2, both restricted to {"V1"}
    problem_bin = _simple_problem(
        domains={"X1": ["V1"], "X2": ["V1"]},
        binary=[BinaryConstraint("B_DIFF", "X1", "X2", "Distinct", lambda a, b: a != b)],
    )
    res_bin = run_ac3(problem_bin, record_trace=True)
    assert not res_bin.is_consistent
    assert res_bin.empty_domain_var in ("X1", "X2")
    assert res_bin.total_pruned >= 1

    # Unary inconsistency: no value satisfies unary constraint
    problem_un = _simple_problem(
        domains={"X1": ["V_BROKEN"]},
        unary=[UnaryConstraint("U_AVAIL", "X1", "Must be V_OK", lambda v: v == "V_OK")],
    )
    res_un = enforce_node_consistency(problem_un)
    assert not res_un.is_consistent
    assert res_un.empty_domain_var == "X1"
    assert res_un.domains_after["X1"] == ()


# --- Test Case 3: Domain Pruning Required (Before/After Diff & State Preservation) ---

def test_domain_pruning_and_state_preservation() -> None:
    problem = _simple_problem(
        domains={
            "V_SLOT": ["V_SMALL", "V_VAN", "V_BAD_TYPE"],
            "T_SLOT": ["T_2", "T_4"],
        },
        unary=[
            UnaryConstraint("U_TYPE", "V_SLOT", "Exclude bad type", lambda v: v != "V_BAD_TYPE")
        ],
        binary=[
            BinaryConstraint(
                "B_CAP",
                "V_SLOT",
                "T_SLOT",
                "V_SMALL supports T_2 only; V_VAN supports both",
                lambda v, t: (v == "V_VAN") or (v == "V_SMALL" and t == "T_2"),
            )
        ],
    )
    # Force T_SLOT to only have T_4 so V_SMALL must be pruned by Arc Consistency!
    problem.variables["T_SLOT"].domain = ["T_4"]

    # Non-mutating run_ac3 with Node Consistency first
    result = run_ac3(problem, apply_node_consistency_first=True, in_place=False, record_trace=True)
    assert result.is_consistent
    assert result.domains_before["V_SLOT"] == ("V_SMALL", "V_VAN", "V_BAD_TYPE")
    assert result.domains_after["V_SLOT"] == ("V_VAN",)
    assert result.pruned_values["V_SLOT"] == ("V_SMALL", "V_BAD_TYPE")
    assert "V_BAD_TYPE" in problem.variables["V_SLOT"].domain  # Original preserved!

    # Explicit apply_domains updates problem when desired
    apply_domains(problem, {k: list(v) for k, v in result.domains_after.items()})
    assert problem.variables["V_SLOT"].domain == ["V_VAN"]


# --- Test Case 4: Empty Domain ---

def test_preexisting_empty_domain_handled_cleanly() -> None:
    problem = _simple_problem(
        domains={"X1": [], "X2": ["A", "B"]},
        binary=[BinaryConstraint("B1", "X1", "X2", "Distinct", lambda a, b: a != b)],
    )
    nc_res = enforce_node_consistency(problem)
    assert not nc_res.is_consistent
    assert nc_res.empty_domain_var == "X1"

    ac3_res = run_ac3(problem)
    assert not ac3_res.is_consistent
    assert ac3_res.empty_domain_var == "X1"
    assert ac3_res.arcs_processed == 0


# --- Test Case 5: Multiple Connected Variables (Real Domain Constraints) ---

def test_multiple_connected_variables_in_dhaka_csp_builder() -> None:
    # Build two emergencies and mixed resources with raw unfiltered domains so NC + AC-3 prune!
    e1 = EmergencyRequest(
        emergency_id="E1",
        emergency_type=EmergencyType.MEDICAL,
        location_node="N_FARMGATE",
        lat=23.7561,
        lon=90.3872,
        severity=SeverityLevel.CRITICAL,
        affected_people=2,
        deadline_min=30.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )
    e2 = EmergencyRequest(
        emergency_id="E2",
        emergency_type=EmergencyType.MEDICAL,
        location_node="N_SHAHBAGH",
        lat=23.7389,
        lon=90.3958,
        severity=SeverityLevel.HIGH,
        affected_people=1,
        deadline_min=30.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )

    v_small = Vehicle(
        "V_SMALL", VehicleType.AMBULANCE, "N_MOHAKHALI", 23.77, 90.39,
        capacity=2, personnel_capacity=2,
        capabilities=frozenset({"basic_life_support"}),
    )
    v_large = Vehicle(
        "V_LARGE", VehicleType.AMBULANCE, "N_MOTIJHEEL", 23.73, 90.41,
        capacity=2, personnel_capacity=5,
        capabilities=frozenset({"basic_life_support"}),
    )
    v_fire = Vehicle(
        "V_FIRE", VehicleType.FIRE_BRIGADE, "N_TEJGAON", 23.76, 90.39,
        capacity=1, personnel_capacity=6,
        capabilities=frozenset({"fire_suppression"}),
    )
    t_small = RescueTeam(
        "T_SMALL", TeamSpecialization.PARAMEDIC, "N_MOHAKHALI", 23.77, 90.39,
        capacity=2, capabilities=frozenset({"first_aid"}),
    )
    t_large = RescueTeam(
        "T_LARGE", TeamSpecialization.PARAMEDIC, "N_MOTIJHEEL", 23.73, 90.41,
        capacity=4, capabilities=frozenset({"first_aid"}),
    )
    h1 = Hospital(
        "H1", "Trauma Center", "N_SHAHBAGH", "Shahbagh", 23.7389, 90.3958,
        total_beds=50, available_beds=10,
        supported_capabilities=frozenset({HospitalCapability.TRAUMA}),
    )

    oracle = MatrixTravelOracle(
        {
            ("N_MOHAKHALI", "N_FARMGATE"): RouteTravelInfo(True, 3.0, 8.0),
            ("N_MOHAKHALI", "N_SHAHBAGH"): RouteTravelInfo(True, 5.0, 40.0),  # Too slow for E2 (deadline 30m)!
            ("N_MOTIJHEEL", "N_FARMGATE"): RouteTravelInfo(True, 4.0, 12.0),
            ("N_MOTIJHEEL", "N_SHAHBAGH"): RouteTravelInfo(True, 3.0, 10.0),
            ("N_FARMGATE", "N_SHAHBAGH"): RouteTravelInfo(True, 2.5, 8.0),
            ("N_TEJGAON", "N_FARMGATE"): RouteTravelInfo(True, 2.0, 6.0),
            ("N_TEJGAON", "N_SHAHBAGH"): RouteTravelInfo(True, 3.5, 9.0),
        }
    )

    # Populate unfiltered domains so NC + AC-3 demonstrate real multi-stage pruning!
    problem = CSPFormulationBuilder().build(
        emergencies=[e1, e2],
        vehicles=[v_small, v_large, v_fire],
        rescue_teams=[t_small, t_large],
        hospitals=[h1],
        travel_oracle=oracle,
        populate_filtered_domains=False,
    )

    res = ConsistencyPropagator.preprocess(
        problem, use_node_consistency=True, use_arc_consistency=True, record_trace=True
    )
    assert res.is_consistent
    # For E2: V_SMALL exceeds deadline (40 > 30) and V_FIRE wrong type -> NC leaves [V_LARGE]
    assert res.domains_after[vehicle_var_id("E2", 0)] == ("V_LARGE",)
    # AC-3 propagates E2=V_LARGE -> E1 != V_LARGE -> E1 becomes [V_SMALL]
    assert res.domains_after[vehicle_var_id("E1", 0)] == ("V_SMALL",)
    # Since E1 only has V_SMALL (personnel_capacity=2), AC-3 prunes T_LARGE (size=4) from E1's team!
    assert res.domains_after[team_var_id("E1", 0)] == ("T_SMALL",)
    # And E1 != E2 on teams prunes T_SMALL from E2's team -> E2 gets [T_LARGE]!
    assert res.domains_after[team_var_id("E2", 0)] == ("T_LARGE",)
    assert res.domains_after[hospital_var_id("E1")] == ("H1",)
    assert "pruned" in res.format_domain_diff()


# --- Test Case 6: Constraint Propagation Across Multiple Arcs ---

def test_multi_arc_chain_propagation_in_ac3() -> None:
    # Chain: X1 <-> X2 <-> X3 <-> X4 where X4 is singleton {"4"}
    # Constraint on each adjacent pair: val(Xk) == val(Xk+1) - 1 (or integer diff == 1)
    # Single-pass Arc Consistency in forward order X1..X4 cannot propagate X4 -> X1 in 1 sweep,
    # whereas AC-3 re-enqueues neighboring arcs and collapses the entire chain to unique values!
    domains = {
        "X1": ["1", "2", "3", "4"],
        "X2": ["1", "2", "3", "4"],
        "X3": ["1", "2", "3", "4"],
        "X4": ["4"],
    }
    binary = [
        BinaryConstraint("C12", "X1", "X2", "X2 == X1 + 1", lambda a, b: int(b) == int(a) + 1),
        BinaryConstraint("C23", "X2", "X3", "X3 == X2 + 1", lambda a, b: int(b) == int(a) + 1),
        BinaryConstraint("C34", "X3", "X4", "X4 == X3 + 1", lambda a, b: int(b) == int(a) + 1),
    ]
    problem = _simple_problem(domains=domains, binary=binary)

    # Single-pass Arc Consistency does NOT finish multi-hop backward cascade in one forward pass
    single_sweep = enforce_arc_consistency(problem, in_place=False)
    assert single_sweep.is_consistent
    assert single_sweep.domains_after["X1"] != ("1",)

    # Full AC-3 re-adds neighboring arcs and propagates X4 -> X3 -> X2 -> X1 completely!
    ac3_res = run_ac3(problem, in_place=False, record_trace=True)
    assert ac3_res.is_consistent
    assert ac3_res.domains_after == {
        "X1": ("1",),
        "X2": ("2",),
        "X3": ("3",),
        "X4": ("4",),
    }
    assert ac3_res.total_pruned == 9


def test_revise_and_solver_propagation_interface() -> None:
    problem = _simple_problem(
        domains={"X1": ["A", "B"], "X2": ["A"], "X3": ["A", "B", "C"]},
        binary=[
            BinaryConstraint("B12", "X1", "X2", "X1 != X2", lambda a, b: a != b),
            BinaryConstraint("B13", "X1", "X3", "X1 == X3", lambda a, b: a == b),
        ],
    )
    snap = snapshot_domains(problem)
    assert revise(problem, snap, "X1", "X2") is True
    assert snap["X1"] == ["B"]
    assert revise(problem, snap, "X1", "X2") is False  # Fixed point

    # Solver integration interface: MAC vs Forward Checking
    fresh_domains = snapshot_domains(problem)
    ok_mac, post_mac, pruned_mac = ConsistencyPropagator.propagate_assignment(
        problem,
        fresh_domains,
        "X2",
        "A",
        unassigned_vars={"X1", "X3"},
        maintain_arc_consistency=True,
    )
    assert ok_mac
    assert post_mac["X1"] == ["B"]
    assert post_mac["X3"] == ["B"]  # MAC propagated X2 -> X1 -> X3!
    assert pruned_mac == 3
    assert fresh_domains["X1"] == ["A", "B"]  # Input domain state preserved

    ok_fc, post_fc, _ = ConsistencyPropagator.propagate_assignment(
        problem,
        fresh_domains,
        "X2",
        "A",
        unassigned_vars={"X1", "X3"},
        maintain_arc_consistency=False,
    )
    assert ok_fc
    assert post_fc["X1"] == ["B"]
    assert post_fc["X3"] == ["A", "B", "C"]  # Forward checking stops at direct neighbors
