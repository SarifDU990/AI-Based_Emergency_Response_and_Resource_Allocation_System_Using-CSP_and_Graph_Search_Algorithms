"""Performance evaluation, reproducible benchmarking, and report export engine."""

from core.evaluation.benchmark import (
    CSPComparisonSummary,
    ExperimentLabConfig,
    ExperimentSuiteReport,
    GraphComparisonSummary,
    apply_experimental_conditions,
    run_csp_comparison_benchmark,
    run_experiment_lab,
    run_graph_comparison_benchmark,
)
from core.evaluation.reports import (
    build_experiment_pdf_bytes,
    export_allocations_csv,
    export_event_log_csv,
    export_experiment_csv,
    export_experiment_json,
    generate_pdf_report_bytes,
)

__all__ = [
    "CSPComparisonSummary",
    "ExperimentLabConfig",
    "ExperimentSuiteReport",
    "GraphComparisonSummary",
    "apply_experimental_conditions",
    "build_experiment_pdf_bytes",
    "export_allocations_csv",
    "export_event_log_csv",
    "export_experiment_csv",
    "export_experiment_json",
    "generate_pdf_report_bytes",
    "run_csp_comparison_benchmark",
    "run_experiment_lab",
    "run_graph_comparison_benchmark",
]
