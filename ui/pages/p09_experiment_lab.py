"""Page 9: Experiment Lab — Multi-Parameter Reproducible Experiment Runner."""

import pandas as pd
import streamlit as st

from core.evaluation import ExperimentLabConfig, run_experiment_lab
from ui.components import bar_chart, render_disclaimer, render_empty_state, render_kpi_card, render_page_header
from ui.state import get_dataset


def render() -> None:
    dataset = get_dataset()
    theme = st.session_state.get("theme_mode", "dark")

    render_page_header(
        "🧪 Experiment Lab",
        "Run reproducible stress experiments across 100 / 150 / 250 requests, fleet sizes, blockages, and seeds.",
        badge_text="CONFIGURABLE LAB",
        badge_tone="blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    with st.form("experiment_lab_form"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            req_tier = st.selectbox("Emergency Requests", options=[100, 150, 250], index=0)
            seed = st.number_input("Random Seed", min_value=0, max_value=999_999, value=42)
        with c2:
            amb_cnt = st.number_input("Ambulances", min_value=1, max_value=100, value=10)
            fire_cnt = st.number_input("Fire Brigades", min_value=1, max_value=100, value=5)
            res_cnt = st.number_input("Rescue Vehicles", min_value=1, max_value=100, value=15)
        with c3:
            block_pct = st.slider("Road Blockage (%)", 0, 60, 10)
            avail_pct = st.slider("Resource Availability (%)", 20, 100, 90)
            deadline_min = st.number_input("Deadline Horizon (min)", 30.0, 240.0, 120.0)
        with c4:
            w_crit = st.slider("Critical Weight", 0.05, 0.80, 0.20, 0.05)
            w_high = st.slider("High Weight", 0.05, 0.80, 0.35, 0.05)
            w_med = st.slider("Medium Weight", 0.05, 0.80, 0.30, 0.05)
            w_low = st.slider("Low Weight", 0.05, 0.80, 0.15, 0.05)
            w_sum = w_crit + w_high + w_med + w_low
            st.caption(
                f"Normalized mix: {w_crit/w_sum:.0%} Crit / {w_high/w_sum:.0%} High / "
                f"{w_med/w_sum:.0%} Med / {w_low/w_sum:.0%} Low"
            )

        run_btn = st.form_submit_button("Execute Reproducible Experiment", type="primary")
        if run_btn:
            cfg = ExperimentLabConfig(
                request_count=int(req_tier),
                ambulance_count=int(amb_cnt),
                fire_brigade_count=int(fire_cnt),
                rescue_vehicle_count=int(res_cnt),
                road_blockage_pct=float(block_pct),
                resource_availability_pct=float(avail_pct),
                severity_distribution=(w_crit, w_high, w_med, w_low),
                deadline_minutes=float(deadline_min),
                horizon_minutes=float(deadline_min),
                seed=int(seed),
            )
            with st.spinner(f"Executing {req_tier}-request experiment (seed={seed})..."):
                report = run_experiment_lab(cfg)
            st.session_state["last_experiment_report"] = report

    report = st.session_state.get("last_experiment_report")
    if report is None:
        render_empty_state(
            "Experiment Lab Ready",
            "Configure experimental variables above and click 'Execute Reproducible Experiment'.",
        )
        return

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Completed", f"{report.simulation_completed_count}/{report.config.request_count}", f"Coverage: {report.simulation_coverage_pct}%", tone="green")
    with k2:
        render_kpi_card("Avg Response", f"{report.simulation_avg_response_min:.1f} min", f"Wall time: {report.execution_wall_sec:.2f}s", tone="blue")
    with k3:
        render_kpi_card("Fleet Util.", f"{report.simulation_resource_utilization_pct:.1f}%", f"Avail vehicles: {report.available_vehicle_count}", tone="orange")
    with k4:
        render_kpi_card("Blocked Edges", str(report.blocked_edge_count), f"{report.config.road_blockage_pct}% target", tone="red" if report.blocked_edge_count else "slate")
    with k5:
        render_kpi_card("Hard Constraints", "VALID" if report.simulation_history_valid else "INVALID", f"Seed: {report.config.seed}", tone="green" if report.simulation_history_valid else "red")

    csp_df = pd.DataFrame(
        [
            {
                "Algorithm": r.algorithm_name,
                "Status": r.status,
                "Runtime (ms)": r.runtime_ms,
                "Nodes": r.explored_nodes,
                "Backtracks": r.backtracks,
                "Backjumps": r.backjumps,
                "Valid": r.hard_constraints_valid,
                "Objective": r.objective_score,
            }
            for r in report.csp_comparison
        ]
    )
    st.subheader("Wave CSP Comparison under Experiment Conditions")
    st.dataframe(csp_df, use_container_width=True, hide_index=True)

    g_df = pd.DataFrame(
        [
            {
                "Algorithm": g.algorithm,
                "Success (%)": g.success_rate,
                "Avg ms": g.avg_runtime_ms,
                "Avg Expanded": g.avg_nodes_expanded,
                "Avg Time (min)": g.avg_time_min,
                "Gap vs Dijkstra (%)": g.optimality_gap_pct,
            }
            for g in report.graph_comparison
        ]
    )
    st.subheader("Graph Search Performance under Experiment Conditions")
    st.dataframe(g_df, use_container_width=True, hide_index=True)
    st.plotly_chart(
        bar_chart(csp_df, x="Algorithm", y="Nodes", title="CSP Explored Nodes (Experiment Wave)", theme_mode=theme),
        use_container_width=True,
    )
