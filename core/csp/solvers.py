"""From-scratch CSP Search Solvers: Backtracking, Conflict-Directed Backjumping, and Min-Conflicts."""

from dataclasses import dataclass, field
import time
import tracemalloc
from typing import Literal

from config.weights import SoftObjectiveWeights
from core.csp.builder import (
    TravelOracle,
    _vehicle_effective_time,
    hospital_var_id,
    team_var_id,
    vehicle_var_id,
)
from core.csp.consistency import (
    ConsistencyPropagator,
    revise,
    snapshot_domains,
)
from core.csp.heuristics import order_domain_values, select_unassigned_variable
from core.csp.model import (
    BinaryConstraint,
    CSPProblem,
    GlobalConstraint,
    UnaryConstraint,
)
from core.csp.objective import ObjectiveBreakdown, ObjectiveEvaluator
from core.csp.validator import IndependentConstraintValidator
from core.models import (
    AllocationResult,
    SolverStatus,
    ValidationReport,
)
from utils.seed_manager import SeedManager

SolverAlgorithmType = Literal["backtracking", "backjumping", "local_search"]
PropagationModeType = Literal["none", "forward_checking", "mac"]


@dataclass(frozen=True)
class CSPSearchConfig:
    """Configuration for CSP search algorithms, heuristics, and termination."""

    algorithm: SolverAlgorithmType = "backtracking"
    use_node_consistency: bool = True
    use_arc_consistency: bool = True
    propagation_mode: PropagationModeType = "forward_checking"
    use_mrv: bool = True
    use_degree: bool = True
    use_lcv: bool = True
    max_steps: int = 50_000
    timeout_seconds: float = 10.0
    local_search_max_steps: int = 2_000
    local_search_noise_prob: float = 0.08
    seed: int = 42


@dataclass(frozen=True)
class CSPSolverResult:
    """Standardized output, metrics, and independent audit for a CSP solver run."""

    algorithm_label: str
    algorithm_key: str
    status: SolverStatus
    assignment: dict[str, str]
    allocations: list[AllocationResult]
    validation: ValidationReport
    objective: ObjectiveBreakdown
    runtime_ms: float
    explored_nodes: int
    backtracks: int
    backjumps: int
    constraint_checks: int
    peak_memory_kb: float
    pruned_preprocessing: int
    is_complete_solver: bool
    guarantees_optimality: bool
    notes: str = ""


@dataclass
class _SearchCounters:
    explored_nodes: int = 0
    backtracks: int = 0
    backjumps: int = 0
    constraint_checks: int = 0
    timed_out: bool = False


class _ConstraintIndex:
    """Fast lookup index over Unary, Binary, and Global constraints of a CSPProblem."""

    def __init__(self, problem: CSPProblem) -> None:
        self.problem = problem
        self.unary_by_var: dict[str, list[UnaryConstraint]] = {
            vid: [] for vid in problem.variables
        }
        for uc in problem.unary_constraints:
            self.unary_by_var.setdefault(uc.var_id, []).append(uc)

        self.binary_by_var: dict[str, list[tuple[str, BinaryConstraint]]] = {
            vid: [] for vid in problem.variables
        }
        for bc in problem.binary_constraints:
            self.binary_by_var.setdefault(bc.var_a, []).append((bc.var_b, bc))
            self.binary_by_var.setdefault(bc.var_b, []).append((bc.var_a, bc))

        self.global_by_var: dict[str, list[GlobalConstraint]] = {
            vid: [] for vid in problem.variables
        }
        for gc in problem.global_constraints:
            for vid in gc.scope:
                self.global_by_var.setdefault(vid, []).append(gc)

    def check_assignment(
        self,
        var_id: str,
        val: str,
        assignment: dict[str, str],
        counters: _SearchCounters,
    ) -> tuple[bool, set[str]]:
        """Check unary, binary, and global constraints for `var_id = val`.

        Returns (is_consistent, conflict_culprit_vars).
        """
        # 1. Unary constraints
        for uc in self.unary_by_var.get(var_id, ()):
            counters.constraint_checks += 1
            if not uc.predicate(val):
                return False, set()

        # 2. Binary constraints against already assigned variables
        for other_var, bc in self.binary_by_var.get(var_id, ()):
            if other_var in assignment:
                counters.constraint_checks += 1
                if not bc.check(var_id, val, assignment[other_var]):
                    return False, {other_var}

        # 3. Global constraints touching var_id
        globals_list = self.global_by_var.get(var_id, ())
        if globals_list:
            candidate = dict(assignment)
            candidate[var_id] = val
            for gc in globals_list:
                counters.constraint_checks += 1
                ok, _reason = gc.evaluator(candidate)
                if not ok:
                    culprits = {v for v in gc.scope if v in assignment and v != var_id}
                    return False, culprits

        return True, set()

    def count_var_conflicts(
        self,
        var_id: str,
        val: str,
        assignment: dict[str, str],
        counters: _SearchCounters,
    ) -> int:
        """Count total hard constraint violations for `var_id = val` in a full assignment."""
        conflicts = 0
        for uc in self.unary_by_var.get(var_id, ()):
            counters.constraint_checks += 1
            if not uc.predicate(val):
                conflicts += 1

        for other_var, bc in self.binary_by_var.get(var_id, ()):
            if other_var in assignment:
                counters.constraint_checks += 1
                if not bc.check(var_id, val, assignment[other_var]):
                    conflicts += 1

        globals_list = self.global_by_var.get(var_id, ())
        if globals_list:
            candidate = dict(assignment)
            candidate[var_id] = val
            for gc in globals_list:
                counters.constraint_checks += 1
                ok, _ = gc.evaluator(candidate)
                if not ok:
                    conflicts += 1

        return conflicts


def assignment_to_allocations(
    problem: CSPProblem,
    assignment: dict[str, str],
    travel_oracle: TravelOracle,
    *,
    current_time_min: float = 0.0,
) -> list[AllocationResult]:
    """Convert a complete variable assignment into domain AllocationResult objects."""
    if not assignment or len(assignment) < len(problem.variables):
        return []

    allocations: list[AllocationResult] = []
    for eid, emg in problem.emergencies.items():
        veh_ids = [
            assignment[vehicle_var_id(eid, s)]
            for s in range(emg.required_vehicle_count)
        ]
        team_ids = [
            assignment[team_var_id(eid, s)]
            for s in range(emg.required_team_count)
        ]
        hosp_id = assignment[hospital_var_id(eid)] if emg.requires_hospital else None
        hosp_node = problem.hospitals[hosp_id].node_id if hosp_id else None

        pair_count = max(len(veh_ids), len(team_ids))
        for idx in range(pair_count):
            vid = veh_ids[idx % len(veh_ids)]
            tid = team_ids[idx % len(team_ids)]
            veh = problem.vehicles[vid]
            team = problem.rescue_teams[tid]

            to_scene = travel_oracle.query_route(veh.current_node, emg.location_node, veh.resource_type)
            dispatch_start = max(
                current_time_min, veh.available_at_min, team.available_at_min, emg.created_at_min
            )
            scene_time = _vehicle_effective_time(to_scene.travel_time_min, veh) if to_scene.reachable else 0.0
            arrival_time = dispatch_start + scene_time

            to_hosp_path: tuple[str, ...] = ()
            hosp_dist = 0.0
            hosp_time = 0.0
            if hosp_node is not None:
                to_hosp = travel_oracle.query_route(emg.location_node, hosp_node, veh.resource_type)
                if to_hosp.reachable:
                    to_hosp_path = to_hosp.path
                    hosp_dist = to_hosp.distance_km
                    hosp_time = _vehicle_effective_time(to_hosp.travel_time_min, veh)

            total_dist = (to_scene.distance_km if to_scene.reachable else 0.0) + hosp_dist
            completion_time = arrival_time + emg.service_duration_min + hosp_time
            op_cost = veh.fixed_dispatch_cost + total_dist * veh.operating_cost + (
                ((completion_time - dispatch_start) / 60.0) * team.operating_cost
            )

            allocations.append(
                AllocationResult(
                    emergency_id=eid,
                    vehicle_id=vid,
                    team_id=tid,
                    hospital_id=hosp_id,
                    to_scene_path=to_scene.path,
                    to_hospital_path=to_hosp_path,
                    dispatch_time_min=round(dispatch_start, 4),
                    arrival_time_min=round(arrival_time, 4),
                    completion_time_min=round(completion_time, 4),
                    total_distance_km=round(total_dist, 4),
                    operating_cost=round(op_cost, 4),
                )
            )
    return allocations


def _finalize_result(
    *,
    problem: CSPProblem,
    assignment: dict[str, str],
    status: SolverStatus,
    algorithm_label: str,
    algorithm_key: str,
    counters: _SearchCounters,
    start_time_perf: float,
    peak_bytes: int,
    pruned_preprocessing: int,
    travel_oracle: TravelOracle,
    objective_weights: SoftObjectiveWeights | None,
    current_time_min: float,
    is_complete_solver: bool,
    notes: str,
) -> CSPSolverResult:
    runtime_ms = (time.perf_counter() - start_time_perf) * 1000.0
    peak_kb = peak_bytes / 1024.0

    allocations: list[AllocationResult] = []
    if status == SolverStatus.FEASIBLE and len(assignment) == len(problem.variables):
        if problem.emergencies:
            allocations = assignment_to_allocations(
                problem, assignment, travel_oracle, current_time_min=current_time_min
            )
            validation = IndependentConstraintValidator().validate_plan(
                results=allocations,
                emergencies=list(problem.emergencies.values()),
                vehicles=list(problem.vehicles.values()),
                rescue_teams=list(problem.rescue_teams.values()),
                hospitals=list(problem.hospitals.values()),
                travel_oracle=travel_oracle,
                current_time_min=current_time_min,
                require_complete_coverage=True,
                allow_multi_trip=False,
            )
        else:
            # Independent raw-constraint verification for abstract CSP instances
            raw_violations: list[str] = []
            for uc in problem.unary_constraints:
                if not uc.predicate(assignment[uc.var_id]):
                    raw_violations.append(f"Unary {uc.constraint_id} failed on {uc.var_id}.")
            for bc in problem.binary_constraints:
                if not bc.predicate(assignment[bc.var_a], assignment[bc.var_b]):
                    raw_violations.append(f"Binary {bc.constraint_id} failed on ({bc.var_a}, {bc.var_b}).")
            for gc in problem.global_constraints:
                ok, reason = gc.evaluator(assignment)
                if not ok:
                    raw_violations.append(f"Global {gc.constraint_id} failed: {reason}")
            validation = ValidationReport(
                is_valid=len(raw_violations) == 0,
                violations=tuple(raw_violations),
                checked_assignments=len(assignment),
            )
        if not validation.is_valid:
            status = SolverStatus.INFEASIBLE
            allocations = []
            assignment = {}
    else:
        validation = ValidationReport(
            is_valid=False,
            violations=(f"Solver finished with status={status.value} without a complete valid plan.",),
            checked_assignments=0,
        )

    objective = ObjectiveEvaluator(objective_weights).evaluate(
        allocations,
        problem.emergencies,
        problem.hospitals,
        current_time_min=current_time_min,
    )

    return CSPSolverResult(
        algorithm_label=algorithm_label,
        algorithm_key=algorithm_key,
        status=status,
        assignment=dict(assignment),
        allocations=allocations,
        validation=validation,
        objective=objective,
        runtime_ms=round(runtime_ms, 4),
        explored_nodes=counters.explored_nodes,
        backtracks=counters.backtracks,
        backjumps=counters.backjumps,
        constraint_checks=counters.constraint_checks,
        peak_memory_kb=round(peak_kb, 3),
        pruned_preprocessing=pruned_preprocessing,
        is_complete_solver=is_complete_solver,
        guarantees_optimality=False,  # Feasibility CSP search does not prove global optimality
        notes=notes,
    )


def _run_with_memory_trace(fn):
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    else:
        tracemalloc.reset_peak()
    try:
        result = fn()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        if not was_tracing:
            tracemalloc.stop()
    return result, peak


# ==============================================================================
# A. BACKTRACKING SEARCH
# ==============================================================================

def solve_backtracking(
    problem: CSPProblem,
    travel_oracle: TravelOracle,
    *,
    config: CSPSearchConfig | None = None,
    objective_weights: SoftObjectiveWeights | None = None,
    current_time_min: float = 0.0,
) -> CSPSolverResult:
    """Solve CSP using chronological Backtracking with optional FC/MAC & MRV/Degree/LCV."""
    cfg = config or CSPSearchConfig(algorithm="backtracking")
    start_perf = time.perf_counter()
    counters = _SearchCounters()
    ordered_ids = tuple(problem.variables.keys())
    c_index = _ConstraintIndex(problem)

    def _execute() -> tuple[SolverStatus, dict[str, str], int]:
        pre_res = ConsistencyPropagator.preprocess(
            problem,
            use_node_consistency=cfg.use_node_consistency,
            use_arc_consistency=cfg.use_arc_consistency,
            in_place=False,
        )
        if not pre_res.is_consistent:
            return SolverStatus.INFEASIBLE, {}, pre_res.total_pruned

        init_domains = {vid: list(vals) for vid, vals in pre_res.domains_after.items()}
        unassigned = set(ordered_ids)
        assignment: dict[str, str] = {}

        def _backtrack(domains: dict[str, list[str]]) -> bool:
            if not unassigned:
                return True

            if (
                counters.explored_nodes >= cfg.max_steps
                or (time.perf_counter() - start_perf) >= cfg.timeout_seconds
            ):
                counters.timed_out = True
                return False

            var_id = select_unassigned_variable(
                problem,
                domains,
                unassigned,
                use_mrv=cfg.use_mrv,
                use_degree=cfg.use_degree,
                ordered_var_ids=ordered_ids,
            )

            ordered_vals, lcv_checks = order_domain_values(
                problem, domains, var_id, unassigned, use_lcv=cfg.use_lcv
            )
            counters.constraint_checks += lcv_checks

            for val in ordered_vals:
                if counters.timed_out:
                    return False

                counters.explored_nodes += 1
                consistent, _ = c_index.check_assignment(var_id, val, assignment, counters)
                if not consistent:
                    continue

                assignment[var_id] = val
                unassigned.remove(var_id)

                if cfg.propagation_mode == "none":
                    next_domains = domains
                    prop_ok = True
                else:
                    prop_ok, next_domains, _ = ConsistencyPropagator.propagate_assignment(
                        problem,
                        domains,
                        var_id,
                        val,
                        unassigned_vars=unassigned,
                        maintain_arc_consistency=(cfg.propagation_mode == "mac"),
                    )

                if prop_ok and _backtrack(next_domains):
                    return True

                del assignment[var_id]
                unassigned.add(var_id)
                if counters.timed_out:
                    return False
                counters.backtracks += 1

            return False

        solved = _backtrack(init_domains)
        if solved:
            return SolverStatus.FEASIBLE, assignment, pre_res.total_pruned
        if counters.timed_out:
            return SolverStatus.TIMEOUT, {}, pre_res.total_pruned
        return SolverStatus.INFEASIBLE, {}, pre_res.total_pruned

    (status, assignment, pruned_pre), peak_bytes = _run_with_memory_trace(_execute)

    parts = ["Backtracking"]
    if cfg.use_mrv:
        parts.append("MRV")
    if cfg.use_degree:
        parts.append("Degree")
    if cfg.use_lcv:
        parts.append("LCV")
    label = " + ".join(parts)

    return _finalize_result(
        problem=problem,
        assignment=assignment,
        status=status,
        algorithm_label=label,
        algorithm_key="backtracking",
        counters=counters,
        start_time_perf=start_perf,
        peak_bytes=peak_bytes,
        pruned_preprocessing=pruned_pre,
        travel_oracle=travel_oracle,
        objective_weights=objective_weights,
        current_time_min=current_time_min,
        is_complete_solver=True,
        notes="Complete chronological backtracking search (stops at first hard-valid solution; not guaranteed global optimum).",
    )


# ==============================================================================
# B. GENUINE CONFLICT-DIRECTED BACKJUMPING (CBJ)
# ==============================================================================

def solve_backjumping(
    problem: CSPProblem,
    travel_oracle: TravelOracle,
    *,
    config: CSPSearchConfig | None = None,
    objective_weights: SoftObjectiveWeights | None = None,
    current_time_min: float = 0.0,
) -> CSPSolverResult:
    """Solve CSP using genuine Conflict-Directed Backjumping (Prosser 1993).

    Maintains explicit conflict sets conf[X] recording which assigned ancestor
    variables caused X's domain values to fail, jumps directly to the deepest
    culprit variable on dead-end, and merges conflict sets on backjump.
    """
    cfg = config or CSPSearchConfig(algorithm="backjumping", propagation_mode="none")
    start_perf = time.perf_counter()
    counters = _SearchCounters()
    ordered_ids = tuple(problem.variables.keys())
    c_index = _ConstraintIndex(problem)

    def _execute() -> tuple[SolverStatus, dict[str, str], int]:
        pre_res = ConsistencyPropagator.preprocess(
            problem,
            use_node_consistency=cfg.use_node_consistency,
            use_arc_consistency=cfg.use_arc_consistency,
            in_place=False,
        )
        if not pre_res.is_consistent:
            return SolverStatus.INFEASIBLE, {}, pre_res.total_pruned

        base_domains = {vid: list(vals) for vid, vals in pre_res.domains_after.items()}
        if not ordered_ids:
            return SolverStatus.FEASIBLE, {}, pre_res.total_pruned

        assignment: dict[str, str] = {}
        unassigned = set(ordered_ids)
        decision_stack: list[str] = []
        depth_of: dict[str, int] = {}
        conflict_sets: dict[str, set[str]] = {vid: set() for vid in ordered_ids}

        def _cbj(domains: dict[str, list[str]]) -> tuple[bool, str | None]:
            if not unassigned:
                return True, None

            if (
                counters.explored_nodes >= cfg.max_steps
                or (time.perf_counter() - start_perf) >= cfg.timeout_seconds
            ):
                counters.timed_out = True
                return False, None

            var_id = select_unassigned_variable(
                problem,
                domains,
                unassigned,
                use_mrv=cfg.use_mrv,
                use_degree=cfg.use_degree,
                ordered_var_ids=ordered_ids,
            )

            depth = len(decision_stack)
            decision_stack.append(var_id)
            depth_of[var_id] = depth
            conflict_sets[var_id] = set()

            ordered_vals, lcv_checks = order_domain_values(
                problem, domains, var_id, unassigned, use_lcv=cfg.use_lcv
            )
            counters.constraint_checks += lcv_checks

            for val in ordered_vals:
                if counters.timed_out:
                    decision_stack.pop()
                    depth_of.pop(var_id, None)
                    return False, None

                counters.explored_nodes += 1
                consistent, direct_culprits = c_index.check_assignment(
                    var_id, val, assignment, counters
                )
                if not consistent:
                    conflict_sets[var_id].update(direct_culprits)
                    continue

                assignment[var_id] = val
                unassigned.remove(var_id)

                # Optional Forward Checking with culprit tracking
                next_domains = domains
                fc_wipeout_var: str | None = None
                if cfg.propagation_mode != "none":
                    next_domains = {vid: list(vals) for vid, vals in domains.items()}
                    next_domains[var_id] = [val]
                    for nbr in problem.binary_neighbors(var_id):
                        if nbr in unassigned:
                            revise(problem, next_domains, nbr, var_id)
                            if not next_domains[nbr]:
                                fc_wipeout_var = nbr
                                break

                if fc_wipeout_var is not None:
                    # The failure of fc_wipeout_var involves var_id and all ancestors connected to it
                    wipeout_culprits = {
                        anc
                        for anc in problem.binary_neighbors(fc_wipeout_var)
                        if anc in assignment
                    }
                    conflict_sets[var_id].update(wipeout_culprits - {var_id})
                    del assignment[var_id]
                    unassigned.add(var_id)
                    counters.backtracks += 1
                    continue

                solved, jump_target = _cbj(next_domains)
                if solved:
                    return True, None

                del assignment[var_id]
                unassigned.add(var_id)

                if counters.timed_out:
                    decision_stack.pop()
                    depth_of.pop(var_id, None)
                    return False, None

                # If a descendant hit root-level UNSAT (no culprits) or jumped past var_id, propagate upward
                if jump_target is None:
                    decision_stack.pop()
                    depth_of.pop(var_id, None)
                    return False, None

                if jump_target != var_id:
                    decision_stack.pop()
                    depth_of.pop(var_id, None)
                    return False, jump_target

                counters.backtracks += 1

            # All values of var_id exhausted -> determine deepest conflicting ancestor
            decision_stack.pop()
            depth_of.pop(var_id, None)

            culprits = conflict_sets[var_id]
            if not culprits:
                return False, None  # Unsatisfiable at root level

            deepest_culprit = max(culprits, key=lambda v: depth_of[v])
            parent_var = decision_stack[-1] if decision_stack else None

            # Merge conflict sets: conf[culprit] |= (conf[var_id] - {culprit})
            conflict_sets[deepest_culprit].update(culprits - {deepest_culprit})

            if parent_var is not None and deepest_culprit != parent_var:
                counters.backjumps += 1

            return False, deepest_culprit

        solved, _ = _cbj(base_domains)
        if solved:
            return SolverStatus.FEASIBLE, assignment, pre_res.total_pruned
        if counters.timed_out:
            return SolverStatus.TIMEOUT, {}, pre_res.total_pruned
        return SolverStatus.INFEASIBLE, {}, pre_res.total_pruned

    (status, assignment, pruned_pre), peak_bytes = _run_with_memory_trace(_execute)

    return _finalize_result(
        problem=problem,
        assignment=assignment,
        status=status,
        algorithm_label="Conflict-Directed Backjumping (CBJ)",
        algorithm_key="backjumping",
        counters=counters,
        start_time_perf=start_perf,
        peak_bytes=peak_bytes,
        pruned_preprocessing=pruned_pre,
        travel_oracle=travel_oracle,
        objective_weights=objective_weights,
        current_time_min=current_time_min,
        is_complete_solver=True,
        notes=(
            "Complete Conflict-Directed Backjumping (CBJ): tracks culprit conflict sets, "
            "jumps over non-conflicting intermediate variables, and merges conflict sets. "
            "Stops at first hard-valid solution."
        ),
    )


# ==============================================================================
# C. LOCAL SEARCH (MIN-CONFLICTS)
# ==============================================================================

def solve_local_search(
    problem: CSPProblem,
    travel_oracle: TravelOracle,
    *,
    config: CSPSearchConfig | None = None,
    objective_weights: SoftObjectiveWeights | None = None,
    current_time_min: float = 0.0,
) -> CSPSolverResult:
    """Solve CSP using Min-Conflicts Local Search with reproducible seeding.

    Incomplete anytime heuristic search: may fail to find a valid solution within
    `local_search_max_steps` and cannot prove unsatisfiability.
    """
    cfg = config or CSPSearchConfig(algorithm="local_search")
    start_perf = time.perf_counter()
    counters = _SearchCounters()
    rng = SeedManager(cfg.seed).get_python_rng("csp_min_conflicts")
    c_index = _ConstraintIndex(problem)

    def _execute() -> tuple[SolverStatus, dict[str, str], int]:
        pre_res = ConsistencyPropagator.preprocess(
            problem,
            use_node_consistency=cfg.use_node_consistency,
            use_arc_consistency=cfg.use_arc_consistency,
            in_place=False,
        )
        if not pre_res.is_consistent:
            return SolverStatus.INFEASIBLE, {}, pre_res.total_pruned

        domains = {vid: list(vals) for vid, vals in pre_res.domains_after.items()}
        var_ids = list(problem.variables.keys())
        if not var_ids:
            return SolverStatus.FEASIBLE, {}, pre_res.total_pruned

        # Build initial complete assignment greedily with seeded tie-breaking
        assignment: dict[str, str] = {}
        for vid in var_ids:
            vals = list(domains[vid])
            rng.shuffle(vals)
            best_val = min(
                vals,
                key=lambda v: c_index.count_var_conflicts(vid, v, assignment, counters),
            )
            assignment[vid] = best_val

        for step in range(cfg.local_search_max_steps):
            if (time.perf_counter() - start_perf) >= cfg.timeout_seconds:
                counters.timed_out = True
                break

            counters.explored_nodes += 1
            conflicted = [
                vid
                for vid in var_ids
                if c_index.count_var_conflicts(vid, assignment[vid], assignment, counters) > 0
            ]
            if not conflicted:
                return SolverStatus.FEASIBLE, assignment, pre_res.total_pruned

            chosen_var = rng.choice(conflicted)
            candidates = domains[chosen_var]

            if len(candidates) > 1 and rng.random() < cfg.local_search_noise_prob:
                # Random walk step to escape local plateau
                others = [v for v in candidates if v != assignment[chosen_var]]
                assignment[chosen_var] = rng.choice(others)
                continue

            best_score: int | None = None
            best_vals: list[str] = []
            for val in candidates:
                score = c_index.count_var_conflicts(chosen_var, val, assignment, counters)
                if best_score is None or score < best_score:
                    best_score = score
                    best_vals = [val]
                elif score == best_score:
                    best_vals.append(val)

            assignment[chosen_var] = rng.choice(best_vals)

        # Final zero-conflict verification at step budget boundary
        remaining_conflicts = sum(
            c_index.count_var_conflicts(vid, assignment[vid], assignment, counters)
            for vid in var_ids
        )
        if remaining_conflicts == 0:
            return SolverStatus.FEASIBLE, assignment, pre_res.total_pruned

        return SolverStatus.TIMEOUT, {}, pre_res.total_pruned

    (status, assignment, pruned_pre), peak_bytes = _run_with_memory_trace(_execute)

    return _finalize_result(
        problem=problem,
        assignment=assignment,
        status=status,
        algorithm_label="Min-Conflicts Local Search",
        algorithm_key="local_search",
        counters=counters,
        start_time_perf=start_perf,
        peak_bytes=peak_bytes,
        pruned_preprocessing=pruned_pre,
        travel_oracle=travel_oracle,
        objective_weights=objective_weights,
        current_time_min=current_time_min,
        is_complete_solver=False,  # Incomplete stochastic local search
        notes=(
            "Incomplete Min-Conflicts local search: can stall in local minima or reach "
            "max_steps without finding a solution, and cannot prove UNSAT."
        ),
    )


# ==============================================================================
# UNIFIED DISPATCHER & 6-ALGORITHM COMPARISON
# ==============================================================================

def solve_csp(
    problem: CSPProblem,
    travel_oracle: TravelOracle,
    *,
    config: CSPSearchConfig | None = None,
    objective_weights: SoftObjectiveWeights | None = None,
    current_time_min: float = 0.0,
) -> CSPSolverResult:
    """Dispatch to Backtracking, Backjumping, or Local Search per CSPSearchConfig."""
    cfg = config or CSPSearchConfig()
    if cfg.algorithm == "backtracking":
        return solve_backtracking(
            problem, travel_oracle, config=cfg,
            objective_weights=objective_weights, current_time_min=current_time_min,
        )
    if cfg.algorithm == "backjumping":
        return solve_backjumping(
            problem, travel_oracle, config=cfg,
            objective_weights=objective_weights, current_time_min=current_time_min,
        )
    if cfg.algorithm == "local_search":
        return solve_local_search(
            problem, travel_oracle, config=cfg,
            objective_weights=objective_weights, current_time_min=current_time_min,
        )
    raise ValueError(f"Unsupported solver algorithm: {cfg.algorithm!r}")


def default_comparison_configs(
    *,
    seed: int = 42,
    use_node_consistency: bool = True,
    use_arc_consistency: bool = True,
    propagation_mode: PropagationModeType = "forward_checking",
    max_steps: int = 50_000,
    timeout_seconds: float = 10.0,
    local_search_max_steps: int = 2_000,
) -> list[tuple[str, CSPSearchConfig]]:
    """Return the 6 mandatory CSP algorithm & heuristic configurations for fair comparison."""
    return [
        (
            "1. Basic Backtracking",
            CSPSearchConfig(
                algorithm="backtracking",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                propagation_mode=propagation_mode,
                use_mrv=False,
                use_degree=False,
                use_lcv=False,
                max_steps=max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
        (
            "2. Backtracking + MRV",
            CSPSearchConfig(
                algorithm="backtracking",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                propagation_mode=propagation_mode,
                use_mrv=True,
                use_degree=False,
                use_lcv=False,
                max_steps=max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
        (
            "3. Backtracking + MRV + Degree",
            CSPSearchConfig(
                algorithm="backtracking",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                propagation_mode=propagation_mode,
                use_mrv=True,
                use_degree=True,
                use_lcv=False,
                max_steps=max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
        (
            "4. Backtracking + MRV + Degree + LCV",
            CSPSearchConfig(
                algorithm="backtracking",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                propagation_mode=propagation_mode,
                use_mrv=True,
                use_degree=True,
                use_lcv=True,
                max_steps=max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
        (
            "5. Conflict-Directed Backjumping",
            CSPSearchConfig(
                algorithm="backjumping",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                propagation_mode="none",  # Pure CBJ exposes genuine conflict-set backjumps clearly
                use_mrv=True,
                use_degree=True,
                use_lcv=True,
                max_steps=max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
        (
            "6. Min-Conflicts Local Search",
            CSPSearchConfig(
                algorithm="local_search",
                use_node_consistency=use_node_consistency,
                use_arc_consistency=use_arc_consistency,
                local_search_max_steps=local_search_max_steps,
                timeout_seconds=timeout_seconds,
                seed=seed,
            ),
        ),
    ]


@dataclass(frozen=True)
class SolverComparisonRow:
    """Single row of the standardized 6-algorithm CSP comparison report."""

    name: str
    status: SolverStatus
    runtime_ms: float
    explored_nodes: int
    backtracks: int
    backjumps: int
    constraint_checks: int
    peak_memory_kb: float
    hard_constraints_valid: bool
    objective_score: float | None
    assigned_emergencies: int
    total_emergencies: int


def compare_csp_algorithms(
    problem: CSPProblem,
    travel_oracle: TravelOracle,
    *,
    configs: list[tuple[str, CSPSearchConfig]] | None = None,
    objective_weights: SoftObjectiveWeights | None = None,
    current_time_min: float = 0.0,
) -> list[SolverComparisonRow]:
    """Run all configured CSP solvers on identical copies of the same CSPProblem."""
    suite = configs or default_comparison_configs()
    rows: list[SolverComparisonRow] = []

    for name, cfg in suite:
        # Preserve original problem domains across runs
        saved = snapshot_domains(problem)
        res = solve_csp(
            problem,
            travel_oracle,
            config=cfg,
            objective_weights=objective_weights,
            current_time_min=current_time_min,
        )
        # Ensure original problem domains remain intact
        for vid, vals in saved.items():
            problem.variables[vid].domain = vals

        rows.append(
            SolverComparisonRow(
                name=name,
                status=res.status,
                runtime_ms=res.runtime_ms,
                explored_nodes=res.explored_nodes,
                backtracks=res.backtracks,
                backjumps=res.backjumps,
                constraint_checks=res.constraint_checks,
                peak_memory_kb=res.peak_memory_kb,
                hard_constraints_valid=res.validation.is_valid,
                objective_score=(
                    res.objective.weighted_total_score if res.validation.is_valid else None
                ),
                assigned_emergencies=len({a.emergency_id for a in res.allocations}),
                total_emergencies=len(problem.emergencies),
            )
        )
    return rows


def compute_success_rates(
    runs_by_algorithm: dict[str, list[CSPSolverResult]],
) -> dict[str, float]:
    """Compute fraction of runs yielding a hard-constraint-valid solution per algorithm."""
    rates: dict[str, float] = {}
    for alg_name, results in runs_by_algorithm.items():
        if not results:
            rates[alg_name] = 0.0
        else:
            valid_count = sum(1 for r in results if r.validation.is_valid)
            rates[alg_name] = round(valid_count / len(results), 4)
    return rates
