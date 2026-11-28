"""Visualization, comparison tables, and honest performance summary generators."""

from dataclasses import asdict

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from core.evaluation.runner import ExperimentMatrixReport


def build_comparison_tables(report: ExperimentMatrixReport) -> dict[str, pd.DataFrame]:
    """Convert raw and aggregated evaluation records into clean comparison DataFrames."""
    csp_agg_df = pd.DataFrame(
        [
            {
                "Algorithm": row.algorithm_name,
                "Trials": row.trials,
                "Success Rate (%)": row.success_rate_pct,
                "Timeouts": row.timeout_count,
                "Failed": row.failed_count,
                "Runtime Mean (ms)": row.runtime_ms.mean,
                "Runtime Std (ms)": row.runtime_ms.std,
                "Runtime Min (ms)": row.runtime_ms.min_val,
                "Runtime Max (ms)": row.runtime_ms.max_val,
                "Nodes Mean": row.explored_nodes.mean,
                "Nodes Std": row.explored_nodes.std,
                "Backtracks Mean": row.backtracks.mean,
                "Backjumps Mean": row.backjumps.mean,
                "Peak Mem Mean (KB)": row.peak_memory_kb.mean,
                "Objective Mean": row.objective_score.mean,
            }
            for row in report.csp_aggregates
        ]
    )

    graph_agg_df = pd.DataFrame(
        [
            {
                "Algorithm": row.algorithm_name,
                "Metric": row.metric,
                "Queries": row.queries,
                "Availability (%)": row.path_availability_pct,
                "Runtime Mean (ms)": row.execution_time_ms.mean,
                "Runtime Std (ms)": row.execution_time_ms.std,
                "Nodes Mean": row.explored_nodes.mean,
                "Nodes Std": row.explored_nodes.std,
                "Path Cost Mean": row.path_cost.mean,
                "Path Cost Min": row.path_cost.min_val,
                "Path Cost Max": row.path_cost.max_val,
                "Distance Mean (km)": row.path_distance_km.mean,
            }
            for row in report.graph_aggregates
        ]
    )

    system_df = pd.DataFrame([asdict(r) for r in report.system_raw])
    return {
        "csp_summary": csp_agg_df,
        "graph_summary": graph_agg_df,
        "system_scenarios": system_df,
    }


def build_csp_comparison_bar(
    csp_agg_df: pd.DataFrame,
    *,
    y_col: str = "Runtime Mean (ms)",
    title: str = "CSP Algorithm Comparison",
) -> go.Figure:
    """Create a comparison bar chart across all 6 CSP solver variants."""
    fig = px.bar(
        csp_agg_df,
        x="Algorithm",
        y=y_col,
        text_auto=".3s",
        title=title,
        color="Algorithm",
    )
    fig.update_layout(showlegend=False, xaxis_tickangle=-15)
    return fig


def build_graph_comparison_bar(
    graph_agg_df: pd.DataFrame,
    *,
    y_col: str = "Nodes Mean",
    title: str = "Graph Search Comparison",
) -> go.Figure:
    """Create a comparison bar chart across BFS, UCS, Dijkstra, and A*."""
    fig = px.bar(
        graph_agg_df,
        x="Algorithm",
        y=y_col,
        text_auto=".3s",
        title=title,
        color="Algorithm",
    )
    fig.update_layout(showlegend=False)
    return fig


def build_scaling_line_chart(
    system_df: pd.DataFrame,
    *,
    x_col: str = "request_count",
    y_col: str = "avg_response_time_min",
    color_col: str = "road_blockage_pct",
    title: str = "System Scaling Across Request Sizes & Road Conditions",
) -> go.Figure:
    """Create a line chart showing metric trends across scenario parameters."""
    if system_df.empty:
        return go.Figure()
    plot_df = system_df.copy()
    plot_df[color_col] = plot_df[color_col].astype(str)
    fig = px.line(
        plot_df,
        x=x_col,
        y=y_col,
        color=color_col,
        markers=True,
        title=title,
    )
    return fig


def build_scenario_comparison_chart(
    system_df: pd.DataFrame,
    *,
    title: str = "Scenario Impact: Coverage Rate Across Blockage & Availability",
) -> go.Figure:
    """Create grouped scenario comparison chart across blockage % and availability %."""
    if system_df.empty:
        return go.Figure()
    plot_df = system_df.copy()
    plot_df["Availability (%)"] = plot_df["resource_availability_pct"].astype(str) + "%"
    fig = px.bar(
        plot_df,
        x="road_blockage_pct",
        y="emergency_coverage_rate_pct",
        color="Availability (%)",
        barmode="group",
        facet_col="request_count" if plot_df["request_count"].nunique() > 1 else None,
        title=title,
        text_auto=".1f",
    )
    return fig


def _df_to_markdown(df: pd.DataFrame) -> str:
    if df.empty:
        return "_No records._"
    cols = [str(c) for c in df.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join(["---"] * len(cols)) + " |"
    rows = [
        "| " + " | ".join(str(v) for v in row) + " |"
        for row in df.itertuples(index=False, name=None)
    ]
    return "\n".join([header, sep, *rows])


def build_performance_summary_markdown(report: ExperimentMatrixReport) -> str:
    """Generate a factual, non-overclaiming Markdown summary of experimental findings."""
    tables = build_comparison_tables(report)
    env = report.environment
    lines: list[str] = [
        "# Experimental Evaluation Performance Summary",
        "",
        "## 1. Environment & Reproducibility Metadata",
        f"- **Python**: `{env.python_version}` | **OS**: `{env.platform_system} {env.platform_release}` | **CPUs**: `{env.cpu_count}`",
        f"- **Base Seed**: `{report.config.base_seed}` | **Stochastic Trials**: `{report.config.stochastic_trials}`",
        f"- **Request Sizes**: `{list(report.config.request_counts)}` | **Fleet**: `{report.config.ambulance_count}` Amb / `{report.config.fire_brigade_count}` Fire / `{report.config.rescue_vehicle_count}` Rescue",
        f"- **Total Wall Time**: `{report.total_wall_time_ms:.2f} ms`",
        "",
        "## 2. CSP Algorithm Summary (Mean ± Std)",
        _df_to_markdown(tables["csp_summary"]),
        "",
        "## 3. Graph Search Summary (Mean ± Std)",
        _df_to_markdown(tables["graph_summary"]),
        "",
        "## 4. Algorithmic Completeness, Optimality & Limitations",
        "- **No Universal Winner**: Algorithm selection depends on problem structure, constraint tightness, and latency budgets:",
        "  - **Basic Backtracking & Heuristic Variants (MRV/Degree/LCV)** and **Conflict-Directed Backjumping (CBJ)** are **complete** within step/time budgets and **sound**, but stop at the first hard-valid solution (`guarantees_optimality = False`).",
        "  - **Min-Conflicts Local Search** is **incomplete**; it can repair conflicts quickly on loosely constrained waves over multiple seeded trials, yet may time out on tight instances and cannot prove unsatisfiability.",
        "  - **BFS** minimizes hop count ($O(|V|+|E|)$) and is **not optimal** for travel time, distance, or operational cost on weighted Dhaka roads.",
        "  - **UCS**, **Dijkstra**, and **A*** with an admissible Haversine lower-bound heuristic guarantee identical optimal path costs for non-negative edge weights, while A* typically expands fewer nodes when road geometry aligns with edge costs.",
    ]
    return "\n".join(lines)
