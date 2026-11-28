"""Tests for the complete reproducible experimental evaluation framework."""

import csv
import json
from pathlib import Path

import plotly.graph_objects as go

from core.evaluation import (
    EvaluationMatrixConfig,
    ReproducibleExperimentRunner,
    build_comparison_tables,
    build_csp_comparison_bar,
    build_graph_comparison_bar,
    build_performance_summary_markdown,
    build_scaling_line_chart,
    build_scenario_comparison_chart,
    compute_stats,
)


def test_stats_aggregator_and_full_matrix_reproducibility(tmp_path: Path) -> None:
    stats = compute_stats([10.0, 20.0, 30.0])
    assert stats.count == 3
    assert stats.mean == 20.0
    assert stats.min_val == 10.0
    assert stats.max_val == 30.0
    assert stats.std == 10.0

    # Test request tiers 100/150/250, road blockage levels, availability levels, and severity presets
    out_a = tmp_path / "run_a"
    out_b = tmp_path / "run_b"

    cfg_a = EvaluationMatrixConfig(
        request_counts=(100, 150, 250),
        road_blockage_pcts=(0.0, 10.0),
        resource_availability_pcts=(100.0, 75.0),
        severity_presets=("mixed",),
        stochastic_trials=3,
        deterministic_trials=1,
        csp_wave_size=5,
        graph_queries_per_scenario=4,
        base_seed=42,
        persist_scenarios=True,
        output_dir=out_a,
    )
    cfg_b = EvaluationMatrixConfig(
        request_counts=(100,),
        road_blockage_pcts=(0.0,),
        resource_availability_pcts=(100.0,),
        severity_presets=("mixed",),
        stochastic_trials=3,
        deterministic_trials=1,
        csp_wave_size=5,
        graph_queries_per_scenario=4,
        base_seed=42,
        persist_scenarios=True,
        output_dir=out_b,
    )

    rep_a = ReproducibleExperimentRunner(cfg_a).run()
    rep_b = ReproducibleExperimentRunner(cfg_b).run()

    # 3 request tiers * 2 blockages * 2 availabilities * 1 severity = 12 scenarios
    assert len(rep_a.system_raw) == 12
    assert len(rep_a.scenario_files) == 12
    assert len(rep_a.csp_aggregates) == 6
    assert len(rep_a.graph_aggregates) == 4

    # Check multi-trial counts for Local Search vs deterministic solvers
    ls_agg = next(a for a in rep_a.csp_aggregates if "Local Search" in a.algorithm_name)
    bt_agg = next(a for a in rep_a.csp_aggregates if "1. Basic Backtracking" in a.algorithm_name)
    assert ls_agg.trials == 12 * 3
    assert bt_agg.trials == 12 * 1

    # Reproducibility check for identical scenario (100, 0%, 100%, mixed)
    sys_a0 = rep_a.system_raw[0]
    sys_b0 = rep_b.system_raw[0]
    assert sys_a0.completed_requests == sys_b0.completed_requests
    assert sys_a0.avg_response_time_min == sys_b0.avg_response_time_min
    assert sys_a0.total_operational_cost == sys_b0.total_operational_cost

    # Verify saved artifacts & required stored metadata fields
    assert (out_a / "experiment_config.json").exists()
    assert (out_a / "raw_csp_results.csv").exists()
    assert (out_a / "raw_graph_results.csv").exists()
    assert (out_a / "raw_system_results.csv").exists()
    assert (out_a / "raw_results.json").exists()

    saved_cfg = json.loads((out_a / "experiment_config.json").read_text(encoding="utf-8"))
    assert "python_version" in saved_cfg["environment"]
    assert "networkx" in saved_cfg["environment"]["library_versions"]

    with (out_a / "raw_csp_results.csv").open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        assert len(rows) == len(rep_a.csp_raw)
        first = rows[0]
        for required_col in (
            "seed",
            "dataset_id",
            "algorithm_name",
            "algorithm_config",
            "heuristic_config",
            "request_count",
            "vehicle_quantities",
            "road_blockage_pct",
            "resource_availability_pct",
            "trial_number",
            "algorithm_runtime_ms",
            "system_runtime_ms",
        ):
            assert required_col in first

    # Verify all chart, table, and summary generators
    tables = build_comparison_tables(rep_a)
    assert len(tables["csp_summary"]) == 6
    assert len(tables["graph_summary"]) == 4
    assert len(tables["system_scenarios"]) == 12

    assert isinstance(build_csp_comparison_bar(tables["csp_summary"]), go.Figure)
    assert isinstance(build_graph_comparison_bar(tables["graph_summary"]), go.Figure)
    assert isinstance(build_scaling_line_chart(tables["system_scenarios"]), go.Figure)
    assert isinstance(build_scenario_comparison_chart(tables["system_scenarios"]), go.Figure)

    summary_md = build_performance_summary_markdown(rep_a)
    assert "No Universal Winner" in summary_md
    assert "incomplete" in summary_md.lower()


def test_severity_presets_and_high_blockage_coverage(tmp_path: Path) -> None:
    cfg = EvaluationMatrixConfig(
        request_counts=(100,),
        road_blockage_pcts=(20.0, 30.0),
        resource_availability_pcts=(50.0,),
        severity_presets=("low", "medium", "high", "mixed"),
        stochastic_trials=2,
        csp_wave_size=4,
        graph_queries_per_scenario=3,
        output_dir=tmp_path / "sev_matrix",
    )
    report = ReproducibleExperimentRunner(cfg).run()
    assert len(report.system_raw) == 8  # 2 blockages * 4 severity presets
    assert all(r.resource_availability_pct == 50.0 for r in report.system_raw)
    assert all(r.hard_constraints_valid for r in report.system_raw)
