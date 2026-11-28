"""Integrated Resource Allocation Engine combining Priority, Graph Search, and CSP."""

from dataclasses import dataclass, field, replace

from config.weights import PriorityWeights, SoftObjectiveWeights
from core.allocation.hospital import HospitalAllocationEngine, HospitalRecommendation
from core.allocation.priority import EmergencyPriorityEngine, PriorityBreakdown
from core.csp import (
    CSPFormulationBuilder,
    CSPSearchConfig,
    IndependentConstraintValidator,
    ObjectiveBreakdown,
    ObjectiveEvaluator,
    solve_csp,
)
from core.csp.builder import _beds_required, _vehicle_effective_time
from core.graph import DhakaRoadGraph, EdgeMetric, GraphTravelOracle, SearchAlgorithmName
from core.models import (
    AllocationPlan,
    AllocationResult,
    EmergencyRequest,
    Hospital,
    RescueTeam,
    ResourceStatus,
    SolverStatus,
    ValidationReport,
    Vehicle,
    VehicleType,
)


@dataclass(frozen=True)
class IntegratedAllocationConfig:
    """Configuration unifying route search, CSP solver, heuristics, and fallback."""

    route_algorithm: SearchAlgorithmName = "astar"
    route_metric: EdgeMetric = "time"
    csp_config: CSPSearchConfig = field(default_factory=CSPSearchConfig)
    priority_weights: PriorityWeights = field(default_factory=PriorityWeights)
    soft_weights: SoftObjectiveWeights = field(default_factory=SoftObjectiveWeights)
    allow_partial_priority_allocation: bool = False
    mutate_resource_state: bool = False


@dataclass(frozen=True)
class DetailedAllocationOutcome:
    """Full output of the 11-step allocation workflow including infeasibility diagnostics."""

    plan: AllocationPlan
    prioritized_emergencies: list[PriorityBreakdown]
    hospital_recommendations: dict[str, list[HospitalRecommendation]]
    objective_breakdown: ObjectiveBreakdown
    assigned_emergencies: list[str]
    pending_emergencies: list[str]
    unserved_emergencies: list[str]
    resource_shortages: dict[str, int]
    inaccessible_emergencies: list[str]
    deadline_violations: list[str]
    failure_reasons_by_emergency: dict[str, tuple[str, ...]]
    search_stats: dict[str, object]


class ResourceAllocationEngine:
    """Orchestrates priority scoring, manual graph routing, CSP solving, and auditing."""

    def __init__(self, config: IntegratedAllocationConfig | None = None) -> None:
        self._config = config or IntegratedAllocationConfig()

    def _diagnose_emergency_feasibility(
        self,
        emg: EmergencyRequest,
        vehicles: list[Vehicle],
        teams: list[RescueTeam],
        hospitals: list[Hospital],
        oracle: GraphTravelOracle,
        current_time_min: float,
    ) -> tuple[bool, bool, tuple[str, ...]]:
        """Inspect why an emergency might fail: (inaccessible, deadline_miss, reasons)."""
        reasons: list[str] = []
        inaccessible = False
        deadline_miss = False

        # 1. Vehicle check
        avail_vehs = [v for v in vehicles if v.status == ResourceStatus.AVAILABLE]
        cap_vehs = [
            v
            for v in avail_vehs
            if v.resource_type in emg.required_vehicle_types
            and emg.required_vehicle_capabilities.issubset(v.capabilities)
        ]
        if len(cap_vehs) < emg.required_vehicle_count:
            reasons.append(
                f"Vehicle shortage: need {emg.required_vehicle_count} compatible "
                f"{[vt.value for vt in emg.required_vehicle_types]}, only {len(cap_vehs)} available."
            )
        else:
            reachable_vehs = [
                (v, oracle.query_route(v.current_node, emg.location_node, v.resource_type))
                for v in cap_vehs
            ]
            open_vehs = [(v, r) for v, r in reachable_vehs if r.reachable]
            if len(open_vehs) < emg.required_vehicle_count:
                inaccessible = True
                reasons.append(
                    f"Destination {emg.location_node} inaccessible for required vehicles (blocked/disconnected)."
                )
            else:
                on_time = []
                for v, r in open_vehs:
                    dispatch = max(current_time_min, v.available_at_min, emg.created_at_min)
                    arrival = dispatch + _vehicle_effective_time(r.travel_time_min, v)
                    if arrival <= emg.deadline_min and r.distance_km <= v.max_range_km:
                        on_time.append(v)
                if len(on_time) < emg.required_vehicle_count:
                    deadline_miss = True
                    reasons.append(
                        f"Deadline violation: reachable vehicles cannot reach {emg.location_node} "
                        f"by {emg.deadline_min:.1f} min."
                    )

        # 2. Team check
        avail_teams = [t for t in teams if t.status == ResourceStatus.AVAILABLE]
        cap_teams = [
            t
            for t in avail_teams
            if t.resource_type == emg.required_team_skill
            and emg.required_team_capabilities.issubset(t.capabilities)
        ]
        if len(cap_teams) < emg.required_team_count:
            reasons.append(
                f"Rescue team shortage: need {emg.required_team_count} {emg.required_team_skill.value} "
                f"team(s), only {len(cap_teams)} available."
            )
        else:
            reach_teams = [
                t for t in cap_teams if oracle.query_route(t.current_node, emg.location_node, None).reachable
            ]
            if len(reach_teams) < emg.required_team_count:
                inaccessible = True
                reasons.append(f"Rescue teams cannot reach {emg.location_node} due to road blockages.")

        # 3. Hospital check
        if emg.requires_hospital:
            beds_needed = _beds_required(emg)
            op_hosps = [
                h
                for h in hospitals
                if h.is_operational
                and (emg.required_hospital_capability in h.supported_capabilities)
                and h.available_beds >= beds_needed
                and (not emg.requires_icu or h.available_icu_beds >= beds_needed)
            ]
            if not op_hosps:
                reasons.append(
                    f"Hospital capacity/capability deficit: no operational hospital with "
                    f"{emg.required_hospital_capability.value if emg.required_hospital_capability else 'care'} "
                    f"and {beds_needed} beds (ICU={emg.requires_icu})."
                )
            else:
                reach_hosps = [
                    h for h in op_hosps if oracle.query_route(emg.location_node, h.node_id, None).reachable
                ]
                if not reach_hosps:
                    inaccessible = True
                    reasons.append(
                        f"No eligible hospital reachable from emergency node {emg.location_node}."
                    )

        return inaccessible, deadline_miss, tuple(reasons)

    @staticmethod
    def _compute_fleet_shortages(
        emergencies: list[EmergencyRequest],
        vehicles: list[Vehicle],
        teams: list[RescueTeam],
        hospitals: list[Hospital],
    ) -> dict[str, int]:
        shortages: dict[str, int] = {}
        avail_by_type = {
            vt: sum(1 for v in vehicles if v.status == ResourceStatus.AVAILABLE and v.resource_type == vt)
            for vt in VehicleType
        }
        # Track strict single-type vehicle demand vs flexible demand
        for vt in VehicleType:
            strict_demand = sum(
                e.required_vehicle_count
                for e in emergencies
                if e.required_vehicle_types == (vt,)
            )
            if strict_demand > avail_by_type[vt]:
                shortages[f"{vt.value}_deficit"] = strict_demand - avail_by_type[vt]

        total_veh_demand = sum(e.required_vehicle_count for e in emergencies)
        total_veh_avail = sum(avail_by_type.values())
        if total_veh_demand > total_veh_avail:
            shortages["total_vehicle_deficit"] = total_veh_demand - total_veh_avail

        total_team_demand = sum(e.required_team_count for e in emergencies)
        total_team_avail = sum(1 for t in teams if t.status == ResourceStatus.AVAILABLE)
        if total_team_demand > total_team_avail:
            shortages["total_team_deficit"] = total_team_demand - total_team_avail

        bed_demand = sum(_beds_required(e) for e in emergencies)
        bed_avail = sum(h.available_beds for h in hospitals if h.is_operational)
        if bed_demand > bed_avail:
            shortages["hospital_bed_deficit"] = bed_demand - bed_avail

        icu_demand = sum(_beds_required(e) for e in emergencies if e.requires_icu)
        icu_avail = sum(h.available_icu_beds for h in hospitals if h.is_operational)
        if icu_demand > icu_avail:
            shortages["hospital_icu_deficit"] = icu_demand - icu_avail

        return shortages

    def allocate(
        self,
        *,
        emergencies: list[EmergencyRequest],
        vehicles: list[Vehicle],
        rescue_teams: list[RescueTeam],
        hospitals: list[Hospital],
        graph: DhakaRoadGraph,
        current_time_min: float = 0.0,
        travel_oracle: GraphTravelOracle | None = None,
        include_hospital_recommendations: bool = True,
    ) -> DetailedAllocationOutcome:
        """Execute the complete 11-step priority + routing + CSP + validation pipeline."""
        cfg = self._config

        # Working copies unless caller explicitly opts into mutating live simulation state
        work_vehicles = vehicles if cfg.mutate_resource_state else [replace(v) for v in vehicles]
        work_teams = rescue_teams if cfg.mutate_resource_state else [replace(t) for t in rescue_teams]
        work_hospitals = hospitals if cfg.mutate_resource_state else [replace(h) for h in hospitals]
        work_emergencies = emergencies if cfg.mutate_resource_state else [replace(e) for e in emergencies]

        # Step 1-2: Receive requests and compute configurable priorities
        priority_engine = EmergencyPriorityEngine(cfg.priority_weights)
        ordered_emgs, priority_breakdowns = priority_engine.prioritize(
            work_emergencies, current_time_min=current_time_min, mutate_scores=True
        )

        # Step 3-6: Route oracle backed strictly by manual Graph Search Engine
        oracle = travel_oracle or GraphTravelOracle(
            graph,
            algorithm=cfg.route_algorithm,
            metric=cfg.route_metric,
            enable_cache=True,
        )
        hospital_engine = HospitalAllocationEngine()
        hosp_recs: dict[str, list[HospitalRecommendation]] = {}
        if include_hospital_recommendations:
            for emg in ordered_emgs:
                if emg.requires_hospital:
                    vtype = emg.required_vehicle_types[0] if len(emg.required_vehicle_types) == 1 else None
                    hosp_recs[emg.emergency_id] = hospital_engine.recommend_hospitals(
                        emg,
                        work_hospitals,
                        graph,
                        search_algorithm=cfg.route_algorithm,
                        metric=cfg.route_metric,
                        vehicle_type=vtype,
                    )

        # Fast pigeonhole check before constructing large O(N^2) binary mutex CSPs
        shortages = self._compute_fleet_shortages(
            ordered_emgs, work_vehicles, work_teams, work_hospitals
        )
        builder = CSPFormulationBuilder(priority_weights=cfg.priority_weights)
        solver_res = None
        full_problem = None

        if not shortages:
            full_problem = builder.build(
                emergencies=ordered_emgs,
                vehicles=work_vehicles,
                rescue_teams=work_teams,
                hospitals=work_hospitals,
                travel_oracle=oracle,
                current_time_min=current_time_min,
            )
            if full_problem.infeasibility_report.is_preliminary_feasible:
                solver_res = solve_csp(
                    full_problem,
                    oracle,
                    config=cfg.csp_config,
                    objective_weights=cfg.soft_weights,
                    current_time_min=current_time_min,
                )

        # Full-batch solution succeeded and passed independent validation
        if solver_res is not None and solver_res.status == SolverStatus.FEASIBLE and solver_res.validation.is_valid:
            if cfg.mutate_resource_state:
                self._commit_state(
                    solver_res.allocations,
                    {e.emergency_id: e for e in ordered_emgs},
                    {v.resource_id: v for v in work_vehicles},
                    {t.resource_id: t for t in work_teams},
                    {h.hospital_id: h for h in work_hospitals},
                    hospital_engine,
                )

            plan = AllocationPlan(
                status=solver_res.status,
                results=solver_res.allocations,
                unassigned_emergency_ids=[],
                validation=solver_res.validation,
                total_objective_cost=solver_res.objective.weighted_total_score,
                diagnostics={"mode": "full_batch", "csp_algorithm": solver_res.algorithm_label},
            )
            return DetailedAllocationOutcome(
                plan=plan,
                prioritized_emergencies=priority_breakdowns,
                hospital_recommendations=hosp_recs,
                objective_breakdown=solver_res.objective,
                assigned_emergencies=[e.emergency_id for e in ordered_emgs],
                pending_emergencies=[],
                unserved_emergencies=[],
                resource_shortages={},
                inaccessible_emergencies=[],
                deadline_violations=[],
                failure_reasons_by_emergency={},
                search_stats={
                    "route_algorithm": cfg.route_algorithm,
                    "csp_algorithm": solver_res.algorithm_label,
                    "runtime_ms": solver_res.runtime_ms,
                    "explored_nodes": solver_res.explored_nodes,
                    "backtracks": solver_res.backtracks,
                    "backjumps": solver_res.backjumps,
                    "constraint_checks": solver_res.constraint_checks,
                    "peak_memory_kb": solver_res.peak_memory_kb,
                },
            )

        # --- Full batch infeasible or timed out ---
        inaccessible_ids: list[str] = []
        deadline_ids: list[str] = []
        failure_reasons: dict[str, tuple[str, ...]] = {}

        # If partial priority allocation is NOT allowed, report full batch failure honestly
        if not cfg.allow_partial_priority_allocation:
            for emg in ordered_emgs:
                inacc, dline, reasons = self._diagnose_emergency_feasibility(
                    emg, work_vehicles, work_teams, work_hospitals, oracle, current_time_min
                )
                if inacc:
                    inaccessible_ids.append(emg.emergency_id)
                if dline:
                    deadline_ids.append(emg.emergency_id)
                if not reasons:
                    reasons = (
                        "Global resource/capacity contention across concurrent emergencies "
                        "prevented simultaneous full-batch assignment.",
                    )
                failure_reasons[emg.emergency_id] = reasons

            all_ids = [e.emergency_id for e in ordered_emgs]
            strict_status = solver_res.status if solver_res is not None else SolverStatus.INFEASIBLE
            strict_validation = (
                solver_res.validation
                if solver_res is not None
                else ValidationReport(
                    is_valid=False,
                    violations=("Full-batch CSP infeasible due to resource/domain deficits.",),
                    checked_assignments=0,
                )
            )
            empty_obj = (
                solver_res.objective
                if solver_res is not None
                else ObjectiveEvaluator(cfg.soft_weights).evaluate(
                    [], {e.emergency_id: e for e in ordered_emgs}, {h.hospital_id: h for h in work_hospitals},
                    current_time_min=current_time_min,
                )
            )
            plan = AllocationPlan(
                status=strict_status,
                results=[],
                unassigned_emergency_ids=all_ids,
                validation=strict_validation,
                total_objective_cost=0.0,
                diagnostics={
                    "mode": "strict_full_batch",
                    "shortages": shortages,
                    "empty_domain_vars": (
                        full_problem.infeasibility_report.empty_domain_vars if full_problem else ()
                    ),
                },
            )
            return DetailedAllocationOutcome(
                plan=plan,
                prioritized_emergencies=priority_breakdowns,
                hospital_recommendations=hosp_recs,
                objective_breakdown=empty_obj,
                assigned_emergencies=[],
                pending_emergencies=list(all_ids),
                unserved_emergencies=list(all_ids),
                resource_shortages=shortages,
                inaccessible_emergencies=inaccessible_ids,
                deadline_violations=deadline_ids,
                failure_reasons_by_emergency=failure_reasons,
                search_stats={
                    "route_algorithm": cfg.route_algorithm,
                    "csp_algorithm": (
                        solver_res.algorithm_label if solver_res is not None else cfg.csp_config.algorithm
                    ),
                    "runtime_ms": solver_res.runtime_ms if solver_res is not None else 0.0,
                    "explored_nodes": solver_res.explored_nodes if solver_res is not None else 0,
                    "backtracks": solver_res.backtracks if solver_res is not None else 0,
                    "backjumps": solver_res.backjumps if solver_res is not None else 0,
                    "constraint_checks": solver_res.constraint_checks if solver_res is not None else 0,
                    "peak_memory_kb": solver_res.peak_memory_kb if solver_res is not None else 0.0,
                },
            )

        # --- Explicit Priority-Ordered Partial Fallback (never violates hard constraints) ---
        committed_records: list[AllocationResult] = []
        assigned_ids: list[str] = []
        unserved_ids: list[str] = []

        # Maintain working copies of resources even if mutate_resource_state=False so committed beds/units are locked
        part_vehs = work_vehicles if cfg.mutate_resource_state else [replace(v) for v in work_vehicles]
        part_teams = work_teams if cfg.mutate_resource_state else [replace(t) for t in work_teams]
        part_hosps = work_hospitals if cfg.mutate_resource_state else [replace(h) for h in work_hospitals]

        veh_map = {v.resource_id: v for v in part_vehs}
        team_map = {t.resource_id: t for t in part_teams}
        hosp_map = {h.hospital_id: h for h in part_hosps}
        emg_map = {e.emergency_id: e for e in ordered_emgs}

        total_nodes = solver_res.explored_nodes if solver_res is not None else 0
        total_bt = solver_res.backtracks if solver_res is not None else 0
        total_bj = solver_res.backjumps if solver_res is not None else 0
        total_checks = solver_res.constraint_checks if solver_res is not None else 0
        total_ms = solver_res.runtime_ms if solver_res is not None else 0.0
        peak_kb = solver_res.peak_memory_kb if solver_res is not None else 0.0

        for emg in ordered_emgs:
            if not any(v.status == ResourceStatus.AVAILABLE for v in part_vehs) or not any(
                t.status == ResourceStatus.AVAILABLE for t in part_teams
            ):
                failure_reasons[emg.emergency_id] = (
                    "No remaining AVAILABLE vehicles or rescue teams in this wave.",
                )
                unserved_ids.append(emg.emergency_id)
                continue

            inacc, dline, pre_reasons = self._diagnose_emergency_feasibility(
                emg, part_vehs, part_teams, part_hosps, oracle, current_time_min
            )
            if pre_reasons:
                if inacc:
                    inaccessible_ids.append(emg.emergency_id)
                if dline:
                    deadline_ids.append(emg.emergency_id)
                failure_reasons[emg.emergency_id] = pre_reasons
                unserved_ids.append(emg.emergency_id)
                continue

            sub_problem = builder.build(
                emergencies=[emg],
                vehicles=part_vehs,
                rescue_teams=part_teams,
                hospitals=part_hosps,
                travel_oracle=oracle,
                current_time_min=current_time_min,
            )
            sub_res = solve_csp(
                sub_problem,
                oracle,
                config=cfg.csp_config,
                objective_weights=cfg.soft_weights,
                current_time_min=current_time_min,
            )
            total_nodes += sub_res.explored_nodes
            total_bt += sub_res.backtracks
            total_bj += sub_res.backjumps
            total_checks += sub_res.constraint_checks
            total_ms += sub_res.runtime_ms

            if sub_res.status == SolverStatus.FEASIBLE and sub_res.validation.is_valid:
                committed_records.extend(sub_res.allocations)
                assigned_ids.append(emg.emergency_id)
                self._commit_state(
                    sub_res.allocations,
                    emg_map,
                    veh_map,
                    team_map,
                    hosp_map,
                    hospital_engine,
                )
            else:
                unserved_ids.append(emg.emergency_id)
                failure_reasons[emg.emergency_id] = (
                    "No compatible vehicle-team-hospital combination satisfied all joint constraints.",
                )

        # Independently validate the entire committed partial plan against ORIGINAL snapshots
        final_validation = IndependentConstraintValidator().validate_plan(
            results=committed_records,
            emergencies=ordered_emgs,
            vehicles=vehicles if not cfg.mutate_resource_state else part_vehs,
            rescue_teams=rescue_teams if not cfg.mutate_resource_state else part_teams,
            hospitals=hospitals if not cfg.mutate_resource_state else part_hosps,
            travel_oracle=oracle,
            current_time_min=current_time_min,
            require_complete_coverage=False,
            allow_multi_trip=False,
        )
        if not final_validation.is_valid:
            committed_records = []
            assigned_ids = []
            unserved_ids = [e.emergency_id for e in ordered_emgs]
            final_status = SolverStatus.INFEASIBLE
        elif len(assigned_ids) == len(ordered_emgs):
            final_status = SolverStatus.FEASIBLE
        elif assigned_ids:
            final_status = SolverStatus.PARTIAL_FALLBACK
        else:
            final_status = SolverStatus.INFEASIBLE

        obj_breakdown = ObjectiveEvaluator(cfg.soft_weights).evaluate(
            committed_records,
            emg_map,
            {h.hospital_id: h for h in hospitals},
            current_time_min=current_time_min,
        )

        plan = AllocationPlan(
            status=final_status,
            results=committed_records,
            unassigned_emergency_ids=unserved_ids,
            validation=final_validation,
            total_objective_cost=obj_breakdown.weighted_total_score,
            diagnostics={
                "mode": "priority_partial_fallback",
                "shortages": shortages,
            },
        )
        return DetailedAllocationOutcome(
            plan=plan,
            prioritized_emergencies=priority_breakdowns,
            hospital_recommendations=hosp_recs,
            objective_breakdown=obj_breakdown,
            assigned_emergencies=assigned_ids,
            pending_emergencies=list(unserved_ids),
            unserved_emergencies=list(unserved_ids),
            resource_shortages=shortages,
            inaccessible_emergencies=inaccessible_ids,
            deadline_violations=deadline_ids,
            failure_reasons_by_emergency=failure_reasons,
            search_stats={
                "route_algorithm": cfg.route_algorithm,
                "csp_algorithm": cfg.csp_config.algorithm,
                "runtime_ms": round(total_ms, 4),
                "explored_nodes": total_nodes,
                "backtracks": total_bt,
                "backjumps": total_bj,
                "constraint_checks": total_checks,
                "peak_memory_kb": peak_kb,
            },
        )

    @staticmethod
    def _commit_state(
        records: list[AllocationResult],
        emg_map: dict[str, EmergencyRequest],
        veh_map: dict[str, Vehicle],
        team_map: dict[str, RescueTeam],
        hosp_map: dict[str, Hospital],
        hospital_engine: HospitalAllocationEngine,
    ) -> None:
        """Reserve assigned vehicles, teams, and hospital beds cleanly."""
        reserved_hosps: set[str] = set()
        for rec in records:
            veh = veh_map[rec.vehicle_id]
            veh.status = ResourceStatus.DISPATCHED
            veh.current_assignment = rec.emergency_id

            team = team_map[rec.team_id]
            team.status = ResourceStatus.DISPATCHED
            team.current_assignment = rec.emergency_id

            if rec.hospital_id and rec.emergency_id not in reserved_hosps:
                hospital_engine.reserve_capacity(hosp_map[rec.hospital_id], emg_map[rec.emergency_id])
                reserved_hosps.add(rec.emergency_id)
