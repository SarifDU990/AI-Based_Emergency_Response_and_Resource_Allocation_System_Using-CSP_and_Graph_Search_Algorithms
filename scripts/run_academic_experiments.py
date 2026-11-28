"""Run reproducible evaluation matrices and save raw CSV/JSON/summary artifacts."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.evaluation import (
    EvaluationMatrixConfig,
    ReproducibleExperimentRunner,
    build_comparison_tables,
    build_performance_summary_markdown,
)


def main() -> None:
    out_base = PROJECT_ROOT / "docs" / "experiment_results"

    # Matrix A: Request Tiers (100, 150, 250) x Road Blockage (0%, 10%, 20%, 30%)
    cfg_scaling = EvaluationMatrixConfig(
        request_counts=(100, 150, 250),
        road_blockage_pcts=(0.0, 10.0, 20.0, 30.0),
        resource_availability_pcts=(100.0,),
        severity_presets=("mixed",),
        stochastic_trials=3,
        deterministic_trials=1,
        csp_wave_size=6,
        graph_queries_per_scenario=6,
        base_seed=42,
        persist_scenarios=True,
        output_dir=out_base / "matrix_scaling_blockage",
    )
    rep_a = ReproducibleExperimentRunner(cfg_scaling).run()
    (out_base / "matrix_scaling_blockage" / "performance_summary.md").write_text(
        build_performance_summary_markdown(rep_a), encoding="utf-8"
    )

    # Matrix B: Resource Availability (100%, 75%, 50%) x Severity (low, medium, high, mixed)
    cfg_stress = EvaluationMatrixConfig(
        request_counts=(100,),
        road_blockage_pcts=(0.0, 10.0),
        resource_availability_pcts=(100.0, 75.0, 50.0),
        severity_presets=("low", "medium", "high", "mixed"),
        stochastic_trials=3,
        deterministic_trials=1,
        csp_wave_size=6,
        graph_queries_per_scenario=6,
        base_seed=42,
        persist_scenarios=True,
        output_dir=out_base / "matrix_availability_severity",
    )
    rep_b = ReproducibleExperimentRunner(cfg_stress).run()
    (out_base / "matrix_availability_severity" / "performance_summary.md").write_text(
        build_performance_summary_markdown(rep_b), encoding="utf-8"
    )

    tables_a = build_comparison_tables(rep_a)
    tables_b = build_comparison_tables(rep_b)

    print("=== MATRIX A (100/150/250 x Blockage 0/10/20/30%) ===")
    print("System scenarios:", len(rep_a.system_raw), "Wall ms:", rep_a.total_wall_time_ms)
    print(tables_a["csp_summary"].to_string(index=False))
    print(tables_a["graph_summary"].to_string(index=False))
    print(
        tables_a["system_scenarios"][
            [
                "request_count",
                "road_blockage_pct",
                "avg_response_time_min",
                "max_response_time_min",
                "emergency_coverage_rate_pct",
                "deadline_violation_rate_pct",
                "resource_utilization_pct",
                "total_operational_cost",
                "pending_requests",
            ]
        ].to_string(index=False)
    )

    print("\n=== MATRIX B (Availability 100/75/50% x Severity low/medium/high/mixed) ===")
    print("System scenarios:", len(rep_b.system_raw), "Wall ms:", rep_b.total_wall_time_ms)
    print(
        tables_b["system_scenarios"][
            [
                "road_blockage_pct",
                "resource_availability_pct",
                "severity_preset",
                "avg_response_time_min",
                "emergency_coverage_rate_pct",
                "deadline_violation_rate_pct",
                "resource_utilization_pct",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
