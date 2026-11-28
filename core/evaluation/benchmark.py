"""Reproducible algorithm comparison and Experiment Lab execution engine."""

from dataclasses import dataclass, replace
import time

from core.allocation import (
    IntegratedAllocationConfig,
    ResourceAllocationEngine,
)
from core.csp import (
    CSPFormulationBuilder,
    CSPSearchConfig,
    compare_csp_algorithms,
    default_comparison_configs,
)
from core.data import ScenarioDataset, ScenarioGenerator
from core.graph import (
    DhakaRoadGraph,
    EdgeMetric,
    GraphTravelOracle,
    compare_graph_search_algorithms,
)
from core.models import (
    EmergencyRequest,
    ExperimentResult,
    ResourceStatus,
    RouteResult,
    SeverityLevel,
)
from core.simulation import DynamicScenarioBuilder, SimulationConfig, SimulationEngine
from utils.seed_manager import SeedManager


@dataclass(frozen=True)
class ExperimentLabConfig:
    """Configurable parameters for reproducible Dhaka emergency experiments."""

    request_count: int = 100
    ambulance_count: int = 10
    fire_brigade_count: int = 5
    rescue_vehicle_count: int = 15
    road_blockage_pct: float = 0.0
    resource_availability_pct: float = 100.0
    severity_distribution: tuple[float, float, float, float] = (0.20, 0.35, 0.30, 0.15)
    deadline_minutes: float = 120.0
    horizon_minutes: float = 120.0
    seed: int = 42
    route_metric: EdgeMetric = "time"
    csp_wave_size: int = 8
    csp_max_steps: int = 10_000
    local_search_max_steps: int = 1_000


@dataclass(frozen=True)
class CSPComparisonSummary:
    """Extended comparison row including response time and resource utilization."""

    algorithm_name: str
    status: str
    runtime_ms: float
    explored_nodes: int
    backtracks: int
    backjumps: int
    constraint_checks: int
    peak_memory_kb: float
    hard_constraints_valid: bool
    objective_score: float | None
    avg_response_time_min: float | None
    resource_utilization_pct: float
    assigned_emergencies: int
    total_emergencies: int


@dataclass(frozen=True)
class GraphComparisonSummary:
    """Aggregated comparison metrics for BFS, UCS, Dijkstra, and A*."""

    algorithm: str
    metric: str
    queries_evaluated: int
    success_rate: float
    avg_runtime_ms: float
    avg_nodes_expanded: float
    avg_path_cost: float
    avg_distance_km: float
    avg_time_min: float
    avg_hops: float
    optimality_gap_pct: float


@dataclass(frozen=True)
class ExperimentSuiteReport:
    """Complete empirical output from an Experiment Lab run."""

    config: ExperimentLabConfig
    dataset_summary: dict[str, int]
    blocked_edge_count: int
    available_vehicle_count: int
    simulation_completed_count: int
    simulation_pending_count: int
    simulation_failed_count: int
    simulation_coverage_pct: float
    simulation_avg_response_min: float
    simulation_resource_utilization_pct: float
    simulation_history_valid: bool
    csp_comparison: list[CSPComparisonSummary]
    graph_comparison: list[GraphComparisonSummary]
    experiment_results: list[ExperimentResult]
    execution_wall_sec: float
    disclaimer: str


def apply_experimental_conditions(
    dataset: ScenarioDataset,
    *,
    road_blockage_pct: float,
    resource_availability_pct: float,
    severity_distribution: tuple[float, float, float, float],
    seed: int,
) -> tuple[ScenarioDataset, DhakaRoadGraph]:
    """Apply deterministic blockage %, availability %, and severity distribution."""
    rng = SeedManager(seed).get_python_rng("experiment_conditions")

    # 1. Re-sample severities if custom distribution provided
    sevs = (
        SeverityLevel.CRITICAL,
        SeverityLevel.HIGH,
        SeverityLevel.MEDIUM,
        SeverityLevel.LOW,
    )
    total_w = sum(severity_distribution)
    norm_weights = severity_distribution if total_w > 0 else (0.25, 0.25, 0.25, 0.25)

    updated_emergencies: list[EmergencyRequest] = []
    for emg in dataset.emergencies:
        new_sev = rng.choices(sevs, weights=norm_weights, k=1)[0]
        updated_emergencies.append(replace(emg, severity=new_sev))

    # 2. Apply resource availability % (keeping at least 1 vehicle & 1 team available)
    avail_ratio = max(0.05, min(1.0, resource_availability_pct / 100.0))
    updated_vehicles = [replace(v) for v in dataset.vehicles]
    updated_teams = [replace(t) for t in dataset.rescue_teams]

    target_veh_avail = max(1, round(len(updated_vehicles) * avail_ratio))
    veh_indices = list(range(len(updated_vehicles)))
    rng.shuffle(veh_indices)
    for idx in veh_indices[target_veh_avail:]:
        updated_vehicles[idx].status = ResourceStatus.FAILED

    target_team_avail = max(1, round(len(updated_teams) * avail_ratio))
    team_indices = list(range(len(updated_teams)))
    rng.shuffle(team_indices)
    for idx in team_indices[target_team_avail:]:
        updated_teams[idx].status = ResourceStatus.FAILED

    modified_ds = ScenarioDataset(
        metadata=dataset.metadata,
        nodes=list(dataset.nodes),
        edges=[replace(e) for e in dataset.edges],
        stations=list(dataset.stations),
        hospitals=list(dataset.hospitals),
        vehicles=updated_vehicles,
        rescue_teams=updated_teams,
        emergencies=updated_emergencies,
    )
    graph = DhakaRoadGraph.from_dataset(modified_ds)

    # 3. Block requested percentage of edges deterministically
    block_ratio = max(0.0, min(0.8, road_blockage_pct / 100.0))
    all_edges = graph.get_all_edges()
    target_blocked = round(len(all_edges) * block_ratio)
    if target_blocked > 0:
        edge_indices = list(range(len(all_edges)))
        rng.shuffle(edge_indices)
        for idx in edge_indices[:target_blocked]:
            edge = all_edges[idx]
            graph.block_road(edge.u, edge.v, reason="Experimental blockage", both_directions=False)

    return modified_ds, graph


def run_csp_comparison_benchmark(
    dataset: ScenarioDataset,
    graph: DhakaRoadGraph,
    *,
    wave_size: int = 8,
    seed: int = 42,
    max_steps: int = 10_000,
    local_search_max_steps: int = 1_000,
    use_node_consistency: bool = True,
    use_arc_consistency: bool = True,
) -> tuple[list[CSPComparisonSummary], list[ExperimentResult]]:
    """Run all 6 CSP algorithm/heuristic variants on the exact same feasible/test wave."""
    avail_vehicles = [v for v in dataset.vehicles if v.status == ResourceStatus.AVAILABLE]
    avail_teams = [t for t in dataset.rescue_teams if t.status == ResourceStatus.AVAILABLE]
    oracle = GraphTravelOracle(graph, algorithm="astar", metric="time", enable_cache=True)

    # Select up to `wave_size` emergencies capped by available fleet for meaningful comparison
    sample_cap = max(1, min(wave_size, len(dataset.emergencies), max(1, len(avail_vehicles))))
    wave_emergencies = [replace(e, created_at_min=0.0) for e in dataset.emergencies[:sample_cap]]

    problem = CSPFormulationBuilder().build(
        emergencies=wave_emergencies,
        vehicles=avail_vehicles,
        rescue_teams=avail_teams,
        hospitals=dataset.hospitals,
        travel_oracle=oracle,
        current_time_min=0.0,
    )

    configs = default_comparison_configs(
        seed=seed,
        use_node_consistency=use_node_consistency,
        use_arc_consistency=use_arc_consistency,
        max_steps=max_steps,
        local_search_max_steps=local_search_max_steps,
    )
    raw_rows = compare_csp_algorithms(problem, oracle, configs=configs)

    # Re-evaluate per-solver allocations for response time & utilization using same problem
    from core.csp import solve_csp

    summaries: list[CSPComparisonSummary] = []
    exp_results: list[ExperimentResult] = []
    total_avail_veh = max(1, len(avail_vehicles))

    for idx, (label, cfg) in enumerate(configs):
        row = raw_rows[idx]
        res = solve_csp(problem, oracle, config=cfg)
        if res.validation.is_valid and res.allocations:
            resp_times = [
                max(0.0, a.arrival_time_min - problem.emergencies[a.emergency_id].created_at_min)
                for a in res.allocations
            ]
            avg_resp = round(sum(resp_times) / len(resp_times), 3)
            used_vehs = len({a.vehicle_id for a in res.allocations})
            util_pct = round((used_vehs / total_avail_veh) * 100.0, 2)
        else:
            avg_resp = None
            util_pct = 0.0

        summaries.append(
            CSPComparisonSummary(
                algorithm_name=label,
                status=row.status.value,
                runtime_ms=row.runtime_ms,
                explored_nodes=row.explored_nodes,
                backtracks=row.backtracks,
                backjumps=row.backjumps,
                constraint_checks=row.constraint_checks,
                peak_memory_kb=row.peak_memory_kb,
                hard_constraints_valid=row.hard_constraints_valid,
                objective_score=row.objective_score,
                avg_response_time_min=avg_resp,
                resource_utilization_pct=util_pct,
                assigned_emergencies=row.assigned_emergencies,
                total_emergencies=row.total_emergencies,
            )
        )
        exp_results.append(
            ExperimentResult(
                run_id=f"{dataset.metadata.scenario_id}_csp_{idx + 1}",
                algorithm_name=label,
                heuristic_config=f"MRV={cfg.use_mrv},Deg={cfg.use_degree},LCV={cfg.use_lcv}",
                dataset_id=dataset.metadata.scenario_id,
                seed=seed,
                runtime_ms=row.runtime_ms,
                nodes_expanded=row.explored_nodes,
                backtracks=row.backtracks,
                domain_prunings=res.pruned_preprocessing,
                feasible=row.hard_constraints_valid,
                assigned_count=row.assigned_emergencies,
                total_requests=row.total_emergencies,
                avg_response_time_min=avg_resp or 0.0,
                total_cost=row.objective_score or 0.0,
                hard_constraints_valid=row.hard_constraints_valid,
            )
        )

    return summaries, exp_results


def run_graph_comparison_benchmark(
    dataset: ScenarioDataset,
    graph: DhakaRoadGraph,
    *,
    metric: EdgeMetric = "time",
    num_queries: int = 8,
    seed: int = 42,
) -> list[GraphComparisonSummary]:
    """Compare BFS, UCS, Dijkstra, and A* over identical OD pairs."""
    rng = SeedManager(seed).get_python_rng("graph_benchmark")
    nodes = graph.get_all_nodes()
    if len(nodes) < 2:
        return []

    pairs: list[tuple[str, str]] = []
    for _ in range(num_queries):
        u, v = rng.sample(nodes, 2)
        pairs.append((u.node_id, v.node_id))

    by_alg: dict[str, list[RouteResult]] = {"bfs": [], "ucs": [], "dijkstra": [], "astar": []}
    for u_id, v_id in pairs:
        for res in compare_graph_search_algorithms(graph, u_id, v_id, metric=metric):
            by_alg[res.algorithm].append(res)

    dijk_costs = [r.total_cost for r in by_alg["dijkstra"]]
    summaries: list[GraphComparisonSummary] = []

    for alg in ("bfs", "ucs", "dijkstra", "astar"):
        runs = by_alg[alg]
        found_runs = [r for r in runs if r.found]
        success_rate = len(found_runs) / len(runs) if runs else 0.0
        avg_ms = sum(r.runtime_ms for r in runs) / len(runs) if runs else 0.0
        avg_exp = sum(r.nodes_expanded for r in runs) / len(runs) if runs else 0.0

        if found_runs:
            avg_cost = sum(r.total_cost for r in found_runs) / len(found_runs)
            avg_dist = sum(r.total_distance_km for r in found_runs) / len(found_runs)
            avg_time = sum(r.total_time_min for r in found_runs) / len(found_runs)
            avg_hops = sum(r.hop_count for r in found_runs) / len(found_runs)
            gaps = [
                ((r.total_cost - d_cost) / d_cost) * 100.0
                for r, d_cost in zip(runs, dijk_costs)
                if r.found and d_cost > 0 and d_cost != float("inf")
            ]
            avg_gap = sum(gaps) / len(gaps) if gaps else 0.0
        else:
            avg_cost = avg_dist = avg_time = avg_hops = avg_gap = 0.0

        summaries.append(
            GraphComparisonSummary(
                algorithm=alg.upper(),
                metric=metric,
                queries_evaluated=len(runs),
                success_rate=round(success_rate * 100.0, 2),
                avg_runtime_ms=round(avg_ms, 4),
                avg_nodes_expanded=round(avg_exp, 2),
                avg_path_cost=round(avg_cost, 3),
                avg_distance_km=round(avg_dist, 3),
                avg_time_min=round(avg_time, 3),
                avg_hops=round(avg_hops, 2),
                optimality_gap_pct=round(avg_gap, 3),
            )
        )
    return summaries


def run_experiment_lab(config: ExperimentLabConfig) -> ExperimentSuiteReport:
    """Execute a complete reproducible Experiment Lab run across all engines."""
    t0 = time.perf_counter()
    seed_mgr = SeedManager(config.seed)
    base_ds = ScenarioGenerator(seed_mgr).generate_scenario(
        request_count=config.request_count,
        ambulance_count=config.ambulance_count,
        fire_brigade_count=config.fire_brigade_count,
        rescue_vehicle_count=config.rescue_vehicle_count,
        deadline_minutes=config.deadline_minutes,
        horizon_minutes=config.horizon_minutes,
    )
    ds, graph = apply_experimental_conditions(
        base_ds,
        road_blockage_pct=config.road_blockage_pct,
        resource_availability_pct=config.resource_availability_pct,
        severity_distribution=config.severity_distribution,
        seed=config.seed,
    )

    # 1. Run full-horizon dynamic multi-trip simulation on the configured dataset
    sim_cfg = SimulationConfig(
        horizon_minutes=config.horizon_minutes,
        default_step_minutes=15.0,
        allocation_config=IntegratedAllocationConfig(
            route_algorithm="astar",
            route_metric=config.route_metric,
            allow_partial_priority_allocation=True,
        ),
    )
    sim = SimulationEngine(ds, config=sim_cfg)
    snaps = sim.run_to_end()
    final_snap = snaps[-1]
    hist_valid = sim.validate_simulation_history().is_valid

    completed_recs = sim.completed_allocations
    resp_times = [
        max(0.0, rec.arrival_time_min - sim.emergencies[rec.emergency_id].created_at_min)
        for rec in completed_recs
    ]
    avg_resp = round(sum(resp_times) / len(resp_times), 3) if resp_times else 0.0
    avail_veh_count = sum(1 for v in ds.vehicles if v.status == ResourceStatus.AVAILABLE)
    used_unique_vehs = len({r.vehicle_id for r in completed_recs})
    util_pct = round((used_unique_vehs / max(1, avail_veh_count)) * 100.0, 2)
    cov_pct = round((final_snap.completed_count / max(1, config.request_count)) * 100.0, 2)

    # 2. Run 6-algorithm CSP comparison on the synchronized active wave
    csp_comp, exp_records = run_csp_comparison_benchmark(
        ds,
        graph,
        wave_size=config.csp_wave_size,
        seed=config.seed,
        max_steps=config.csp_max_steps,
        local_search_max_steps=config.local_search_max_steps,
    )

    # 3. Run Graph Search comparison across OD pairs
    graph_comp = run_graph_comparison_benchmark(
        ds, graph, metric=config.route_metric, num_queries=8, seed=config.seed
    )

    wall_sec = round(time.perf_counter() - t0, 4)

    return ExperimentSuiteReport(
        config=config,
        dataset_summary=ds.summary_counts(),
        blocked_edge_count=len(graph.blocked_edges()),
        available_vehicle_count=avail_veh_count,
        simulation_completed_count=final_snap.completed_count,
        simulation_pending_count=final_snap.pending_count,
        simulation_failed_count=final_snap.unassignable_count,
        simulation_coverage_pct=cov_pct,
        simulation_avg_response_min=avg_resp,
        simulation_resource_utilization_pct=util_pct,
        simulation_history_valid=hist_valid,
        csp_comparison=csp_comp,
        graph_comparison=graph_comp,
        experiment_results=exp_records,
        execution_wall_sec=wall_sec,
        disclaimer=ds.metadata.disclaimer,
    )
