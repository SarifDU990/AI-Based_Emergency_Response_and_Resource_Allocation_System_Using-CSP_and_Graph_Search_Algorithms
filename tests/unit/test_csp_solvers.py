"""Comprehensive unit tests for Backtracking, CBJ, Min-Conflicts, and Heuristics."""

from core.csp import (
    BinaryConstraint,
    CSPFormulationBuilder,
    CSPProblem,
    CSPVariable,
    CSPSearchConfig,
    MatrixTravelOracle,
    RouteTravelInfo,
    UnaryConstraint,
    VariableKind,
    compare_csp_algorithms,
    compute_success_rates,
    order_domain_values,
    select_unassigned_variable,
    solve_backjumping,
    solve_backtracking,
    solve_local_search,
)
from core.models import (
    EmergencyRequest,
    EmergencyType,
    Hospital,
    HospitalCapability,
    RescueTeam,
    SeverityLevel,
    SolverStatus,
    TeamSpecialization,
    Vehicle,
    VehicleType,
)


def _build_realistic_3_emergency_csp():
    """Build a 3-emergency Dhaka CSP solvable by all solvers with tight fleet/beds."""
    e1 = EmergencyRequest(
        "E1", EmergencyType.MEDICAL, "N_FARMGATE", 23.7561, 90.3872,
        SeverityLevel.CRITICAL, affected_people=2, deadline_min=30.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )
    e2 = EmergencyRequest(
        "E2", EmergencyType.MEDICAL, "N_SHAHBAGH", 23.7389, 90.3958,
        SeverityLevel.HIGH, affected_people=1, deadline_min=35.0,
        required_vehicle_capabilities=frozenset({"basic_life_support"}),
        required_team_capabilities=frozenset({"first_aid"}),
        required_vehicle_types=(VehicleType.AMBULANCE,),
        required_team_skill=TeamSpecialization.PARAMEDIC,
        min_team_size=2,
        requires_hospital=True,
        required_hospital_capability=HospitalCapability.TRAUMA,
    )
    e3 = EmergencyRequest(
        "E3", EmergencyType.FIRE, "N_TEJGAON", 23.7638, 90.3992,
        SeverityLevel.HIGH, affected_people=0, deadline_min=40.0,
        required_vehicle_capabilities=frozenset({"fire_suppression"}),
        required_team_capabilities=frozenset({"firefighting"}),
        required_vehicle_types=(VehicleType.FIRE_BRIGADE,),
        required_team_skill=TeamSpecialization.FIREFIGHTER,
        min_team_size=4,
        requires_hospital=False,
    )

    vehicles = [
        Vehicle("V_AMB1", VehicleType.AMBULANCE, "N_MOHAKHALI", 23.7781, 90.3985, 2, frozenset({"basic_life_support"}), personnel_capacity=4, operating_cost=30.0),
        Vehicle("V_AMB2", VehicleType.AMBULANCE, "N_MOTIJHEEL", 23.7330, 90.4172, 2, frozenset({"basic_life_support"}), personnel_capacity=4, operating_cost=30.0),
        Vehicle("V_FIRE1", VehicleType.FIRE_BRIGADE, "N_TEJGAON", 23.7638, 90.3992, 1, frozenset({"fire_suppression"}), personnel_capacity=6, operating_cost=55.0),
    ]
    teams = [
        RescueTeam("T_MED1", TeamSpecialization.PARAMEDIC, "N_MOHAKHALI", 23.7781, 90.3985, 3, frozenset({"first_aid"})),
        RescueTeam("T_MED2", TeamSpecialization.PARAMEDIC, "N_MOTIJHEEL", 23.7330, 90.4172, 3, frozenset({"first_aid"})),
        RescueTeam("T_FIRE1", TeamSpecialization.FIREFIGHTER, "N_TEJGAON", 23.7638, 90.3992, 5, frozenset({"firefighting"})),
    ]
    hospitals = [
        Hospital("H_DMCH", "DMCH (Synthetic)", "N_CHANKHARPUL", "Old Dhaka", 23.7259, 90.3976, 100, 2, 10, 2, frozenset({HospitalCapability.TRAUMA})),
        Hospital("H_BSMMU", "BSMMU (Synthetic)", "N_SHAHBAGH", "Shahbagh", 23.7389, 90.3958, 100, 5, 10, 2, frozenset({HospitalCapability.TRAUMA})),
    ]
    oracle = MatrixTravelOracle(
        {
            ("N_MOHAKHALI", "N_FARMGATE"): RouteTravelInfo(True, 3.0, 8.0, ("N_MOHAKHALI", "N_FARMGATE")),
            ("N_MOHAKHALI", "N_SHAHBAGH"): RouteTravelInfo(True, 5.0, 14.0, ("N_MOHAKHALI", "N_SHAHBAGH")),
            ("N_MOTIJHEEL", "N_FARMGATE"): RouteTravelInfo(True, 4.5, 12.0, ("N_MOTIJHEEL", "N_FARMGATE")),
            ("N_MOTIJHEEL", "N_SHAHBAGH"): RouteTravelInfo(True, 3.2, 9.0, ("N_MOTIJHEEL", "N_SHAHBAGH")),
            ("N_FARMGATE", "N_CHANKHARPUL"): RouteTravelInfo(True, 4.0, 11.0, ("N_FARMGATE", "N_CHANKHARPUL")),
            ("N_FARMGATE", "N_SHAHBAGH"): RouteTravelInfo(True, 2.5, 7.0, ("N_FARMGATE", "N_SHAHBAGH")),
            ("N_SHAHBAGH", "N_CHANKHARPUL"): RouteTravelInfo(True, 1.8, 5.0, ("N_SHAHBAGH", "N_CHANKHARPUL")),
        }
    )

    problem = CSPFormulationBuilder().build(
        emergencies=[e1, e2, e3],
        vehicles=vehicles,
        rescue_teams=teams,
        hospitals=hospitals,
        travel_oracle=oracle,
    )
    return problem, oracle


def test_mrv_degree_and_lcv_heuristics() -> None:
    variables = {
        "X_HIGH_DEG": CSPVariable("X_HIGH_DEG", "E1", VariableKind.VEHICLE, 0, ["A", "B"]),
        "X_LOW_DEG": CSPVariable("X_LOW_DEG", "E2", VariableKind.VEHICLE, 0, ["A", "B"]),
        "X_SMALL_DOM": CSPVariable("X_SMALL_DOM", "E3", VariableKind.VEHICLE, 0, ["A"]),
        "X_NBR1": CSPVariable("X_NBR1", "E4", VariableKind.VEHICLE, 0, ["A", "C"]),
        "X_NBR2": CSPVariable("X_NBR2", "E5", VariableKind.VEHICLE, 0, ["A", "B"]),
    }
    binary = [
        BinaryConstraint("B1", "X_HIGH_DEG", "X_NBR1", "neq", lambda a, b: a != b),
        BinaryConstraint("B2", "X_HIGH_DEG", "X_NBR2", "neq", lambda a, b: a != b),
        BinaryConstraint("B3", "X_LOW_DEG", "X_NBR1", "neq", lambda a, b: a != b),
    ]
    problem = CSPProblem({}, {}, {}, {}, variables, binary_constraints=binary)
    domains = {k: list(v.domain) for k, v in variables.items()}
    unassigned = set(variables.keys())

    # MRV picks X_SMALL_DOM (domain size 1)
    assert select_unassigned_variable(problem, domains, unassigned, use_mrv=True, use_degree=True) == "X_SMALL_DOM"

    # Without X_SMALL_DOM, X_HIGH_DEG and X_LOW_DEG tie on MRV (size 2) -> Degree breaks tie for X_HIGH_DEG
    unassigned.remove("X_SMALL_DOM")
    assert select_unassigned_variable(problem, domains, unassigned, use_mrv=True, use_degree=True) == "X_HIGH_DEG"

    # LCV on X_HIGH_DEG: choosing 'A' rules out 'A' in BOTH X_NBR1 and X_NBR2 (2 ruled out),
    # whereas 'B' rules out 'B' only in X_NBR2 (1 ruled out) -> 'B' must come first!
    ordered, checks = order_domain_values(problem, domains, "X_HIGH_DEG", unassigned, use_lcv=True)
    assert ordered == ["B", "A"]
    assert checks > 0


def test_genuine_conflict_directed_backjumping_avoids_thrashing() -> None:
    """Prove CBJ backjumps over irrelevant intermediate variables X1, X2, X3 directly to X0."""
    # Static ordering: X0, X1, X2, X3, X4
    # Constraint: X0 != X4, and X4 only has {'A'} while X0 has ['A', 'B'].
    # X1, X2, X3 have 3 values each and NO constraints with X0 or X4!
    # Chronological BT tries all 3*3*3 = 27 combinations of X1, X2, X3 under X0='A' before changing X0!
    # CBJ fails at X4, sees conf[X4]={X0}, and jumps directly back to X0 in 1 backjump!
    variables = {
        "X0": CSPVariable("X0", "E", VariableKind.VEHICLE, 0, ["A", "B"]),
        "X1": CSPVariable("X1", "E", VariableKind.VEHICLE, 1, ["1", "2", "3"]),
        "X2": CSPVariable("X2", "E", VariableKind.VEHICLE, 2, ["1", "2", "3"]),
        "X3": CSPVariable("X3", "E", VariableKind.VEHICLE, 3, ["1", "2", "3"]),
        "X4": CSPVariable("X4", "E", VariableKind.VEHICLE, 4, ["A"]),
    }
    binary = [
        BinaryConstraint("C_0_4", "X0", "X4", "X0 != X4", lambda a, b: a != b),
    ]
    problem = CSPProblem({}, {}, {}, {}, variables, binary_constraints=binary)
    oracle = MatrixTravelOracle({})

    bt_cfg = CSPSearchConfig(
        algorithm="backtracking",
        use_node_consistency=False,
        use_arc_consistency=False,
        propagation_mode="none",
        use_mrv=False,
        use_degree=False,
        use_lcv=False,
    )
    cbj_cfg = CSPSearchConfig(
        algorithm="backjumping",
        use_node_consistency=False,
        use_arc_consistency=False,
        propagation_mode="none",
        use_mrv=False,
        use_degree=False,
        use_lcv=False,
    )

    # Note: problem.emergencies is empty so we run directly via solver internals / test assignment
    bt_res = solve_backtracking(problem, oracle, config=bt_cfg)
    cbj_res = solve_backjumping(problem, oracle, config=cbj_cfg)

    assert bt_res.status == SolverStatus.FEASIBLE
    assert cbj_res.status == SolverStatus.FEASIBLE
    assert cbj_res.assignment["X0"] == "B" and cbj_res.assignment["X4"] == "A"

    # Genuine backjumping proof: CBJ performs >= 1 backjump and dramatically fewer backtracks!
    assert cbj_res.backjumps >= 1
    assert bt_res.backtracks >= 27
    assert cbj_res.backtracks < 5
    assert cbj_res.explored_nodes < bt_res.explored_nodes


def test_backtracking_and_backjumping_infeasible_and_timeout() -> None:
    # Unsatisfiable 3-coloring of K4 over 3 colors (arc-consistent, yet UNSAT!)
    colors = ["R", "G", "B"]
    nodes = ["V0", "V1", "V2", "V3"]
    variables = {v: CSPVariable(v, "E", VariableKind.VEHICLE, i, list(colors)) for i, v in enumerate(nodes)}
    binary = [
        BinaryConstraint(f"C_{nodes[i]}_{nodes[j]}", nodes[i], nodes[j], "neq", lambda a, b: a != b)
        for i in range(4)
        for j in range(i + 1, 4)
    ]
    unsat_problem = CSPProblem({}, {}, {}, {}, variables, binary_constraints=binary)
    oracle = MatrixTravelOracle({})

    bt_unsat = solve_backtracking(unsat_problem, oracle, config=CSPSearchConfig(algorithm="backtracking"))
    cbj_unsat = solve_backjumping(unsat_problem, oracle, config=CSPSearchConfig(algorithm="backjumping", propagation_mode="none"))
    assert bt_unsat.status == SolverStatus.INFEASIBLE
    assert cbj_unsat.status == SolverStatus.INFEASIBLE
    assert not bt_unsat.guarantees_optimality
    assert not cbj_unsat.guarantees_optimality

    # Step-limit timeout check
    timeout_res = solve_backtracking(
        unsat_problem,
        oracle,
        config=CSPSearchConfig(algorithm="backtracking", max_steps=2),
    )
    assert timeout_res.status == SolverStatus.TIMEOUT


def test_local_search_reproducibility_success_and_honest_failure() -> None:
    problem, oracle = _build_realistic_3_emergency_csp()

    cfg_a = CSPSearchConfig(algorithm="local_search", seed=42, local_search_max_steps=500)
    cfg_b = CSPSearchConfig(algorithm="local_search", seed=42, local_search_max_steps=500)

    res_a = solve_local_search(problem, oracle, config=cfg_a)
    res_b = solve_local_search(problem, oracle, config=cfg_b)

    assert res_a.status == SolverStatus.FEASIBLE
    assert res_a.validation.is_valid
    assert res_a.assignment == res_b.assignment
    assert not res_a.is_complete_solver

    # Unsolvable K4 over 3 colors -> Local Search must fail honestly (never report valid!)
    colors = ["R", "G", "B"]
    nodes = ["V0", "V1", "V2", "V3"]
    variables = {v: CSPVariable(v, "E", VariableKind.VEHICLE, i, list(colors)) for i, v in enumerate(nodes)}
    binary = [
        BinaryConstraint(f"C_{nodes[i]}_{nodes[j]}", nodes[i], nodes[j], "neq", lambda a, b: a != b)
        for i in range(4)
        for j in range(i + 1, 4)
    ]
    unsat_problem = CSPProblem({}, {}, {}, {}, variables, binary_constraints=binary)
    ls_fail = solve_local_search(
        unsat_problem,
        MatrixTravelOracle({}),
        config=CSPSearchConfig(algorithm="local_search", local_search_max_steps=50, seed=42),
    )
    assert ls_fail.status == SolverStatus.TIMEOUT
    assert not ls_fail.validation.is_valid


def test_six_algorithm_comparison_on_identical_dhaka_csp() -> None:
    problem, oracle = _build_realistic_3_emergency_csp()
    rows = compare_csp_algorithms(problem, oracle)

    assert len(rows) == 6
    names = [r.name for r in rows]
    assert "1. Basic Backtracking" in names
    assert "4. Backtracking + MRV + Degree + LCV" in names
    assert "5. Conflict-Directed Backjumping" in names
    assert "6. Min-Conflicts Local Search" in names

    for row in rows:
        assert row.status == SolverStatus.FEASIBLE
        assert row.hard_constraints_valid is True
        assert row.assigned_emergencies == 3
        assert row.total_emergencies == 3
        assert row.objective_score is not None and 0.0 <= row.objective_score <= 1.0
        assert row.peak_memory_kb >= 0.0
        assert row.runtime_ms >= 0.0

    # Verify success rate calculation helper
    single_run = solve_backtracking(problem, oracle)
    rates = compute_success_rates({"backtracking": [single_run]})
    assert rates["backtracking"] == 1.0
