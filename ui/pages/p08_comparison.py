"""Page 8: Algorithm Comparison — Empirical CSP, Heuristics & Graph Search Benchmarks."""

import pandas as pd
import streamlit as st

from core.evaluation import run_csp_comparison_benchmark, run_graph_comparison_benchmark
from ui.components import bar_chart, render_disclaimer, render_empty_state, render_page_header
from ui.state import get_dataset, get_graph


def render() -> None:
    dataset = get_dataset()
    graph = get_graph()
    theme = st.session_state.get("theme_mode", "dark")

    render_page_header(
        "📈 Algorithm Comparison",
        "Fair side-by-side comparison on identical CSP instances and Dhaka graph queries.",
        badge_text="REPRODUCIBLE BENCHMARKS",
        badge_tone="blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        wave_size = st.slider("CSP Wave Size (Emergencies)", 2, min(20, len(dataset.emergencies)), 6)
    with c2:
        use_nc = st.checkbox("Preprocess Node Consistency", value=True)
    with c3:
        use_ac3 = st.checkbox("Preprocess AC-3", value=True)
    with c4:
        route_metric = st.selectbox("Graph Benchmark Metric", ["time", "distance", "cost"])

    if st.button("Run Standardized Algorithm Comparison", type="primary"):
        with st.spinner("Running all 6 CSP variants and 4 Graph Search algorithms..."):
            csp_rows, _ = run_csp_comparison_benchmark(
                dataset,
                graph,
                wave_size=wave_size,
                seed=dataset.metadata.seed,
                use_node_consistency=use_nc,
                use_arc_consistency=use_ac3,
            )
            graph_rows = run_graph_comparison_benchmark(
                dataset, graph, metric=route_metric, num_queries=10, seed=dataset.metadata.seed  # type: ignore[arg-type]
            )
            st.session_state["last_csp_comparison"] = csp_rows
            st.session_state["last_graph_comparison"] = graph_rows

    csp_rows = st.session_state.get("last_csp_comparison")
    graph_rows = st.session_state.get("last_graph_comparison")

    if not csp_rows and not graph_rows:
        render_empty_state(
            "No Benchmark Data Yet",
            "Click 'Run Standardized Algorithm Comparison' to execute all CSP and Graph Search algorithms on identical inputs.",
        )
        return

    if csp_rows:
        st.subheader("CSP Algorithms & Heuristics Comparison")
        csp_df = pd.DataFrame(
            [
                {
                    "Algorithm": r.algorithm_name,
                    "Status": r.status,
                    "Runtime (ms)": r.runtime_ms,
                    "Explored Nodes": r.explored_nodes,
                    "Backtracks": r.backtracks,
                    "Backjumps": r.backjumps,
                    "Peak Memory (KB)": r.peak_memory_kb,
                    "Valid": r.hard_constraints_valid,
                    "Objective": r.objective_score,
                    "Avg Resp (min)": r.avg_response_time_min,
                    "Utilization (%)": r.resource_utilization_pct,
                }
                for r in csp_rows
            ]
        )
        st.dataframe(csp_df, use_container_width=True, hide_index=True)

        ch1, ch2 = st.columns(2)
        with ch1:
            st.plotly_chart(
                bar_chart(csp_df, x="Algorithm", y="Runtime (ms)", title="CSP Execution Time (ms)", theme_mode=theme),
                use_container_width=True,
            )
        with ch2:
            st.plotly_chart(
                bar_chart(csp_df, x="Algorithm", y="Explored Nodes", title="CSP Explored Nodes", theme_mode=theme),
                use_container_width=True,
            )

        ch3, ch4 = st.columns(2)
        with ch3:
            st.plotly_chart(
                bar_chart(csp_df, x="Algorithm", y="Peak Memory (KB)", title="Peak Memory Usage (KB)", theme_mode=theme),
                use_container_width=True,
            )
        with ch4:
            if csp_df["Avg Resp (min)"].notna().any():
                st.plotly_chart(
                    bar_chart(
                        csp_df.dropna(subset=["Avg Resp (min)"]),
                        x="Algorithm",
                        y="Avg Resp (min)",
                        title="Avg Response Time (min)",
                        theme_mode=theme,
                    ),
                    use_container_width=True,
                )

    if graph_rows:
        st.subheader("Graph Search Algorithms Comparison")
        g_df = pd.DataFrame(
            [
                {
                    "Algorithm": g.algorithm,
                    "Metric": g.metric,
                    "Success (%)": g.success_rate,
                    "Avg Runtime (ms)": g.avg_runtime_ms,
                    "Avg Expanded": g.avg_nodes_expanded,
                    "Avg Cost": g.avg_path_cost,
                    "Avg Dist (km)": g.avg_distance_km,
                    "Avg Time (min)": g.avg_time_min,
                    "Avg Hops": g.avg_hops,
                    "Gap vs Dijkstra (%)": g.optimality_gap_pct,
                }
                for g in graph_rows
            ]
        )
        st.dataframe(g_df, use_container_width=True, hide_index=True)
        gh1, gh2 = st.columns(2)
        with gh1:
            st.plotly_chart(
                bar_chart(g_df, x="Algorithm", y="Avg Expanded", title="Avg Nodes Expanded (Graph Search)", theme_mode=theme),
                use_container_width=True,
            )
        with gh2:
            st.plotly_chart(
                bar_chart(g_df, x="Algorithm", y="Avg Time (min)", title="Avg Route Travel Time (min)", theme_mode=theme),
                use_container_width=True,
            )
