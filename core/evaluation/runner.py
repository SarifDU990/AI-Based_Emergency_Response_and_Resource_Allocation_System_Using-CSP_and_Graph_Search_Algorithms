"""Reproducible experimental evaluation runner across scenarios, algorithms, and trials."""

from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import time

from core.allocation import IntegratedAllocationConfig
from core.csp import (
    CSPFormulationBuilder,
    default_comparison_configs,
    solve_csp,
)
from core.data import (
    ScenarioDataset,
    ScenarioGenerator,
    load_scenario_json,
    save_scenario_json,
)
from core.evaluation.benchmark import apply_experimental_conditions
from core.evaluation.metrics import (
    AggregatedStats,
    CSPRawRecord,
    EnvironmentMetadata,
    GraphRawRecord,
    SystemRawRecord,
    capture_environment_metadata,
    compute_stats,
    compute_system_metrics,
)
from core.graph import (
    DhakaRoadGraph,
    EdgeMetric,
    GraphTravelOracle,
    compare_graph_search_algorithms,
)
from core.models import ResourceStatus, SolverStatus
from core.simulation import SimulationConfig, SimulationEngine
from utils.seed_manager import SeedManager

SEVERITY_PRESETS: dict[str, tuple[float, float, float, float]] = {
    "low": (0.05, 0.15, 0.30, 0.50),
    "medium": (0.10, 0.25, 0.45, 0.20),
    "high": (0.45, 0.35, 0.15, 0.05),
    "mixed": (0.20, 0.35, 0.30, 0.15),
}


@dataclass(frozen=True)
class EvaluationMatrixConfig:
    """Full configuration for reproducible multi-scenario experimental matrices."""

    request_counts: tuple[int, ...] = (100, 150, 250)
    ambulance_count: int = 10
    fire_brigade_count: int = 5
    rescue_vehicle_count: int = 15
    road_blockage_pcts: tuple[float, ...] = (0.0, 10.0, 20.0, 30.0)
    resource_availability_pcts: tuple[float, ...] = (100.0, 75.0, 50.0)
    severity_presets: tuple[str, ...] = ("low", "medium", "high", "mixed")
    deadline_minutes: float = 120.0
    horizon_minutes: float = 120.0
    base_seed: int = 42
    stochastic_trials: int = 3
    deterministic_trials: int = 1
    csp_wave_size: int = 6
    csp_max_steps: int = 10_000
    csp_timeout_seconds: float = 5.0
    local_search_max_steps: int = 1_000
    graph_queries_per_scenario: int = 8
    route_metric: EdgeMetric = "time"
    persist_scenarios: bool = True
    output_dir: Path | None = None


@dataclass(frozen=True)
class CSPAggregateRow:
    """Aggregated statistics across trials/scenarios for one CSP algorithm."""

    algorithm_name: str
    trials: int
    success_rate_pct: float
    timeout_count: int
    failed_count: int
    runtime_ms: AggregatedStats
    explored_nodes: AggregatedStats
    backtracks: AggregatedStats
    backjumps: AggregatedStats
    peak_memory_kb: AggregatedStats
    objective_score: AggregatedStats


@dataclass(frozen=True)
class GraphAggregateRow:
    """Aggregated statistics across queries/scenarios for one Graph Search algorithm."""

    algorithm_name: str
    metric: str
    queries: int
    path_availability_pct: float
    execution_time_ms: AggregatedStats
    explored_nodes: AggregatedStats
    path_cost: AggregatedStats
    path_distance_km: AggregatedStats


@dataclass(frozen=True)
class ExperimentMatrixReport:
    """Complete saved output of a reproducible evaluation matrix."""

    config: EvaluationMatrixConfig
    environment: EnvironmentMetadata
    scenario_files: dict[str, str]
    csp_raw: list[CSPRawRecord]
    graph_raw: list[GraphRawRecord]
    system_raw: list[SystemRawRecord]
    csp_aggregates: list[CSPAggregateRow]
    graph_aggregates: list[GraphAggregateRow]
    total_wall_time_ms: float
    saved_artifacts: dict[str, str]


class ReproducibleExperimentRunner:
    """Executes identical-input, multi-trial experimental evaluations and saves artifacts."""

    def __init__(self, config: EvaluationMatrixConfig | None = None) -> None:
        self._config = config or EvaluationMatrixConfig()

    def _prepare_scenario_snapshot(
        self,
        *,
        req_count: int,
        blockage_pct: float,
        availability_pct: float,
        severity_preset: str,
        scenarios_dir: Path | None,
    ) -> tuple[ScenarioDataset, DhakaRoadGraph, str | None]:
        """Generate (and optionally freeze to JSON) a deterministic scenario & reload it."""
        if severity_preset not in SEVERITY_PRESETS:
            raise ValueError(f"Unknown severity preset: {severity_preset!r}")

        cfg = self._config
        scenario_id = (
            f"exp_n{req_count}_blk{int(blockage_pct)}_avail{int(availability_pct)}"
            f"_{severity_preset}_seed{cfg.base_seed}"
        )
        seed_mgr = SeedManager(cfg.base_seed)
        base_ds = ScenarioGenerator(seed_mgr).generate_scenario(
            request_count=req_count,
            ambulance_count=cfg.ambulance_count,
            fire_brigade_count=cfg.fire_brigade_count,
            rescue_vehicle_count=cfg.rescue_vehicle_count,
            deadline_minutes=cfg.deadline_minutes,
            horizon_minutes=cfg.horizon_minutes,
            scenario_id=scenario_id,
        )
        ds, graph = apply_experimental_conditions(
            base_ds,
            road_blockage_pct=blockage_pct,
            resource_availability_pct=availability_pct,
            severity_distribution=SEVERITY_PRESETS[severity_preset],
            seed=cfg.base_seed,
        )

        # Persist & reload frozen JSON scenario file so all algorithms share the exact file!
        saved_path_str: str | None = None
        if cfg.persist_scenarios and scenarios_dir is not None:
            # Persist edge blockage states directly on ScenarioDataset edges before saving
            blocked_lookup = {(e.u, e.v): (e.is_blocked, e.blockage_reason) for e in graph.get_all_edges()}
            for edge in ds.edges:
                blk, reason = blocked_lookup.get((edge.u, edge.v), (False, None))
                edge.is_blocked = blk
                edge.blockage_reason = reason
            file_path = scenarios_dir / f"{scenario_id}.json"
            save_scenario_json(ds, file_path)
            ds = load_scenario_json(file_path)
            graph = DhakaRoadGraph.from_dataset(ds)
            saved_path_str = str(file_path)

        return ds, graph, saved_path_str

    def run(self) -> ExperimentMatrixReport:
        """Execute full reproducible matrix over configured scenarios and trials."""
        suite_t0 = time.perf_counter()
        cfg = self._config
        env = capture_environment_metadata()

        out_dir = cfg.output_dir
        scenarios_dir = (out_dir / "scenarios") if (out_dir is not None and cfg.persist_scenarios) else None

        scenario_files: dict[str, str] = {}
        csp_raw: list[CSPRawRecord] = []
        graph_raw: list[GraphRawRecord] = []
        system_raw: list[SystemRawRecord] = []

        veh_quantities = {
            "ambulance": cfg.ambulance_count,
            "fire_brigade": cfg.fire_brigade_count,
            "rescue_vehicle": cfg.rescue_vehicle_count,
        }

        for req_count in cfg.request_counts:
            for blk_pct in cfg.road_blockage_pcts:
                for avail_pct in cfg.resource_availability_pcts:
                    for sev_preset in cfg.severity_presets:
                        ds, graph, file_ref = self._prepare_scenario_snapshot(
                            req_count=req_count,
                            blockage_pct=blk_pct,
                            availability_pct=avail_pct,
                            severity_preset=sev_preset,
                            scenarios_dir=scenarios_dir,
                        )
                        sid = ds.metadata.scenario_id
                        if file_ref is not None:
                            scenario_files[sid] = file_ref

                        # --- 1. Graph Search Evaluation (Identical OD pairs) ---
                        query_rng = SeedManager(cfg.base_seed).get_python_rng(f"od_{sid}")
                        all_nodes = graph.get_all_nodes()
                        if len(all_nodes) >= 2:
                            for q_idx in range(1, cfg.graph_queries_per_scenario + 1):
                                u_n, v_n = query_rng.sample(all_nodes, 2)
                                results = compare_graph_search_algorithms(
                                    graph, u_n.node_id, v_n.node_id, metric=cfg.route_metric
                                )
                                for res in results:
                                    graph_raw.append(
                                        GraphRawRecord(
                                            scenario_id=sid,
                                            dataset_id=ds.metadata.scenario_id,
                                            query_index=q_idx,
                                            seed=cfg.base_seed,
                                            request_count=req_count,
                                            road_blockage_pct=blk_pct,
                                            algorithm_name=res.algorithm.upper(),
                                            metric=cfg.route_metric,
                                            start_node=u_n.node_id,
                                            goal_node=v_n.node_id,
                                            path_available=res.found,
                                            execution_time_ms=res.runtime_ms,
                                            explored_nodes=res.nodes_expanded,
                                            path_cost=res.total_cost if res.found else None,
                                            path_distance_km=res.total_distance_km if res.found else None,
                                            path_time_min=res.total_time_min if res.found else None,
                                            hop_count=res.hop_count,
                                        )
                                    )

                        # --- 2. CSP Evaluation (Identical CSP instance, multi-trial stochastic) ---
                        avail_vehs = [v for v in ds.vehicles if v.status == ResourceStatus.AVAILABLE]
                        avail_teams = [t for t in ds.rescue_teams if t.status == ResourceStatus.AVAILABLE]
                        wave_n = max(1, min(cfg.csp_wave_size, len(ds.emergencies), max(1, len(avail_vehs))))
                        wave_emgs = [replace(e, created_at_min=0.0) for e in ds.emergencies[:wave_n]]

                        sys_csp_t0 = time.perf_counter()
                        oracle = GraphTravelOracle(graph, algorithm="astar", metric=cfg.route_metric, enable_cache=True)
                        problem = CSPFormulationBuilder().build(
                            emergencies=wave_emgs,
                            vehicles=avail_vehs,
                            rescue_teams=avail_teams,
                            hospitals=ds.hospitals,
                            travel_oracle=oracle,
                            current_time_min=0.0,
                        )
                        csp_build_ms = (time.perf_counter() - sys_csp_t0) * 1000.0

                        base_configs = default_comparison_configs(
                            seed=cfg.base_seed,
                            max_steps=cfg.csp_max_steps,
                            timeout_seconds=cfg.csp_timeout_seconds,
                            local_search_max_steps=cfg.local_search_max_steps,
                        )
                        for alg_name, base_cfg in base_configs:
                            n_trials = (
                                cfg.stochastic_trials
                                if base_cfg.algorithm == "local_search"
                                else cfg.deterministic_trials
                            )
                            for trial in range(1, n_trials + 1):
                                trial_seed = cfg.base_seed + trial - 1
                                trial_cfg = replace(base_cfg, seed=trial_seed)
                                t_sys_0 = time.perf_counter()
                                res = solve_csp(problem, oracle, config=trial_cfg)
                                solve_wall_ms = (time.perf_counter() - t_sys_0) * 1000.0
                                total_sys_ms = round(csp_build_ms + solve_wall_ms, 4)

                                is_timeout = res.status == SolverStatus.TIMEOUT
                                is_failed = not res.validation.is_valid
                                csp_raw.append(
                                    CSPRawRecord(
                                        scenario_id=sid,
                                        dataset_id=ds.metadata.scenario_id,
                                        trial_number=trial,
                                        seed=trial_seed,
                                        request_count=req_count,
                                        vehicle_quantities=veh_quantities,
                                        road_blockage_pct=blk_pct,
                                        resource_availability_pct=avail_pct,
                                        severity_preset=sev_preset,
                                        algorithm_name=alg_name,
                                        algorithm_config={
                                            "algorithm": trial_cfg.algorithm,
                                            "propagation_mode": trial_cfg.propagation_mode,
                                            "max_steps": trial_cfg.max_steps,
                                            "local_search_max_steps": trial_cfg.local_search_max_steps,
                                        },
                                        heuristic_config={
                                            "node_consistency": trial_cfg.use_node_consistency,
                                            "arc_consistency": trial_cfg.use_arc_consistency,
                                            "mrv": trial_cfg.use_mrv,
                                            "degree": trial_cfg.use_degree,
                                            "lcv": trial_cfg.use_lcv,
                                        },
                                        status=res.status.value,
                                        timed_out=is_timeout,
                                        failed=is_failed,
                                        algorithm_runtime_ms=res.runtime_ms,
                                        system_runtime_ms=total_sys_ms,
                                        explored_nodes=res.explored_nodes,
                                        backtracks=res.backtracks,
                                        backjumps=res.backjumps,
                                        constraint_checks=res.constraint_checks,
                                        peak_memory_kb=res.peak_memory_kb,
                                        hard_constraints_valid=res.validation.is_valid,
                                        objective_score=(
                                            res.objective.weighted_total_score
                                            if res.validation.is_valid
                                            else None
                                        ),
                                        assigned_emergencies=len({a.emergency_id for a in res.allocations}),
                                        total_emergencies=len(wave_emgs),
                                    )
                                )

                        # --- 3. Full System Simulation Evaluation ---
                        sys_t0 = time.perf_counter()
                        sim_cfg = SimulationConfig(
                            horizon_minutes=cfg.horizon_minutes,
                            default_step_minutes=15.0,
                            allocation_config=IntegratedAllocationConfig(
                                route_algorithm="astar",
                                route_metric=cfg.route_metric,
                                allow_partial_priority_allocation=True,
                            ),
                        )
                        sim = SimulationEngine(ds, config=sim_cfg)
                        sim.run_to_end()
                        sys_ms = (time.perf_counter() - sys_t0) * 1000.0
                        hist_valid = sim.validate_simulation_history().is_valid
                        active_recs = [r for recs in sim.active_allocations.values() for r in recs]
                        system_raw.append(
                            compute_system_metrics(
                                scenario_id=sid,
                                dataset_id=ds.metadata.scenario_id,
                                trial_number=1,
                                seed=cfg.base_seed,
                                vehicle_quantities=veh_quantities,
                                road_blockage_pct=blk_pct,
                                resource_availability_pct=avail_pct,
                                severity_preset=sev_preset,
                                emergencies=list(sim.emergencies.values()),
                                initial_vehicles=ds.vehicles,
                                completed_allocations=sim.completed_allocations,
                                active_allocations=active_recs,
                                system_execution_time_ms=sys_ms,
                                hard_constraints_valid=hist_valid,
                            )
                        )

        csp_aggs = self._aggregate_csp(csp_raw)
        graph_aggs = self._aggregate_graph(graph_raw)
        total_wall_ms = round((time.perf_counter() - suite_t0) * 1000.0, 3)

        report = ExperimentMatrixReport(
            config=cfg,
            environment=env,
            scenario_files=scenario_files,
            csp_raw=csp_raw,
            graph_raw=graph_raw,
            system_raw=system_raw,
            csp_aggregates=csp_aggs,
            graph_aggregates=graph_aggs,
            total_wall_time_ms=total_wall_ms,
            saved_artifacts={},
        )

        if out_dir is not None:
            saved = save_experiment_matrix_artifacts(report, out_dir)
            report = replace(report, saved_artifacts=saved)

        return report

    @staticmethod
    def _aggregate_csp(records: list[CSPRawRecord]) -> list[CSPAggregateRow]:
        by_alg: dict[str, list[CSPRawRecord]] = {}
        for rec in records:
            by_alg.setdefault(rec.algorithm_name, []).append(rec)

        rows: list[CSPAggregateRow] = []
        for alg_name, recs in by_alg.items():
            n = len(recs)
            success_cnt = sum(1 for r in recs if r.hard_constraints_valid)
            timeout_cnt = sum(1 for r in recs if r.timed_out)
            failed_cnt = sum(1 for r in recs if r.failed)
            obj_vals = [r.objective_score for r in recs if r.objective_score is not None]
            rows.append(
                CSPAggregateRow(
                    algorithm_name=alg_name,
                    trials=n,
                    success_rate_pct=round((success_cnt / max(1, n)) * 100.0, 2),
                    timeout_count=timeout_cnt,
                    failed_count=failed_cnt,
                    runtime_ms=compute_stats([r.algorithm_runtime_ms for r in recs]),
                    explored_nodes=compute_stats([float(r.explored_nodes) for r in recs]),
                    backtracks=compute_stats([float(r.backtracks) for r in recs]),
                    backjumps=compute_stats([float(r.backjumps) for r in recs]),
                    peak_memory_kb=compute_stats([r.peak_memory_kb for r in recs]),
                    objective_score=compute_stats(obj_vals),
                )
            )
        return rows

    @staticmethod
    def _aggregate_graph(records: list[GraphRawRecord]) -> list[GraphAggregateRow]:
        by_alg: dict[str, list[GraphRawRecord]] = {}
        for rec in records:
            by_alg.setdefault(rec.algorithm_name, []).append(rec)

        rows: list[GraphAggregateRow] = []
        for alg_name, recs in by_alg.items():
            n = len(recs)
            avail = [r for r in recs if r.path_available]
            rows.append(
                GraphAggregateRow(
                    algorithm_name=alg_name,
                    metric=recs[0].metric if recs else "time",
                    queries=n,
                    path_availability_pct=round((len(avail) / max(1, n)) * 100.0, 2),
                    execution_time_ms=compute_stats([r.execution_time_ms for r in recs]),
                    explored_nodes=compute_stats([float(r.explored_nodes) for r in recs]),
                    path_cost=compute_stats([r.path_cost for r in avail if r.path_cost is not None]),
                    path_distance_km=compute_stats(
                        [r.path_distance_km for r in avail if r.path_distance_km is not None]
                    ),
                )
            )
        return rows


def save_experiment_matrix_artifacts(
    report: ExperimentMatrixReport,
    output_dir: Path,
) -> dict[str, str]:
    """Save separate config JSON, raw CSVs, raw JSON, and summary Markdown."""
    import csv

    output_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, str] = {}

    # 1. Separate experiment configuration + environment metadata JSON
    cfg_path = output_dir / "experiment_config.json"
    cfg_dict = asdict(report.config)
    cfg_dict["output_dir"] = str(report.config.output_dir) if report.config.output_dir else None
    cfg_path.write_text(
        json.dumps(
            {
                "experiment_config": cfg_dict,
                "environment": asdict(report.environment),
                "scenario_files": report.scenario_files,
                "total_wall_time_ms": report.total_wall_time_ms,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    saved["experiment_config_json"] = str(cfg_path)

    # 2. Raw CSVs
    def _dump_csv(path: Path, items: list[object]) -> None:
        if not items:
            path.write_text("", encoding="utf-8")
            return
        rows = [asdict(item) for item in items]  # type: ignore[arg-type]
        for row in rows:
            for k, v in list(row.items()):
                if isinstance(v, dict):
                    row[k] = json.dumps(v)
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    csp_csv = output_dir / "raw_csp_results.csv"
    _dump_csv(csp_csv, report.csp_raw)  # type: ignore[arg-type]
    saved["raw_csp_csv"] = str(csp_csv)

    graph_csv = output_dir / "raw_graph_results.csv"
    _dump_csv(graph_csv, report.graph_raw)  # type: ignore[arg-type]
    saved["raw_graph_csv"] = str(graph_csv)

    sys_csv = output_dir / "raw_system_results.csv"
    _dump_csv(sys_csv, report.system_raw)  # type: ignore[arg-type]
    saved["raw_system_csv"] = str(sys_csv)

    # 3. Full raw + aggregated JSON
    raw_json = output_dir / "raw_results.json"
    raw_json.write_text(
        json.dumps(
            {
                "environment": asdict(report.environment),
                "csp_raw": [asdict(r) for r in report.csp_raw],
                "graph_raw": [asdict(r) for r in report.graph_raw],
                "system_raw": [asdict(r) for r in report.system_raw],
                "csp_aggregates": [asdict(a) for a in report.csp_aggregates],
                "graph_aggregates": [asdict(g) for g in report.graph_aggregates],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    saved["raw_results_json"] = str(raw_json)

    return saved
