"""Page 10: Reports and Exports — CSV, JSON, and Valid PDF Audit Downloads."""

import json

import streamlit as st

from core.evaluation import (
    ExperimentLabConfig,
    build_experiment_pdf_bytes,
    export_allocations_csv,
    export_event_log_csv,
    export_experiment_csv,
    export_experiment_json,
    generate_pdf_report_bytes,
    run_experiment_lab,
)
from ui.components import render_disclaimer, render_empty_state, render_page_header
from ui.state import get_dataset, get_last_experiment, get_last_outcome, get_simulation


def render() -> None:
    dataset = get_dataset()
    outcome = get_last_outcome()
    sim = get_simulation()
    exp_report = get_last_experiment()

    render_page_header(
        "📄 Reports and Exports",
        "Download audited CSV, JSON, and PDF reports directly from live backend outputs.",
        badge_text="AUDIT EXPORTS",
        badge_tone="slate",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Operations & Allocation Exports")
        alloc_records = (
            outcome.plan.results
            if outcome is not None and outcome.plan.results
            else (sim.completed_allocations + [r for recs in sim.active_allocations.values() for r in recs])
        )
        if alloc_records:
            csv_alloc = export_allocations_csv(alloc_records)
            st.download_button(
                "⬇ Download Allocations (CSV)",
                data=csv_alloc,
                file_name="dhaka_allocations.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.info("Run the CSP Solver or Simulation to enable Allocations CSV export.")

        if sim.event_log:
            csv_events = export_event_log_csv(sim.event_log)
            st.download_button(
                "⬇ Download Simulation Event Log (CSV)",
                data=csv_events,
                file_name="dhaka_simulation_events.csv",
                mime="text/csv",
                use_container_width=True,
            )
        else:
            st.info("Start the Simulation Control Center to export chronological event logs.")

        # System State Summary JSON & PDF always available for live dataset
        snapshot_json = json.dumps(
            {
                "scenario_id": dataset.metadata.scenario_id,
                "data_source": dataset.metadata.data_source,
                "disclaimer": dataset.metadata.disclaimer,
                "counts": dataset.summary_counts(),
                "simulation_status": sim.status.value,
                "simulation_time_min": sim.sim_time_min,
            },
            indent=2,
        )
        st.download_button(
            "⬇ Download Scenario Snapshot (JSON)",
            data=snapshot_json,
            file_name="dhaka_scenario_snapshot.json",
            mime="application/json",
            use_container_width=True,
        )

        sys_pdf = generate_pdf_report_bytes(
            "Dhaka Emergency AI - Operations Summary Report",
            [
                ("Dataset & Assumptions", [dataset.metadata.disclaimer, f"Summary: {dataset.summary_counts()}"]),
                (
                    "Simulation State",
                    [
                        f"Status: {sim.status.value} | Sim Time: {sim.sim_time_min:.1f} min",
                        f"Completed: {len(sim.completed_allocations)} | Events Logged: {len(sim.event_log)}",
                        f"Hard-Constraint History Valid: {sim.validate_simulation_history().is_valid}",
                    ],
                ),
            ],
        )
        st.download_button(
            "⬇ Download Operations Summary (PDF)",
            data=sys_pdf,
            file_name="dhaka_operations_summary.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    with c2:
        st.subheader("Experiment Lab Reports")
        if exp_report is None:
            render_empty_state(
                "No Experiment Report Generated Yet",
                "Run an experiment on the Experiment Lab page, or click below to run a default 100-request benchmark.",
            )
            if st.button("Generate Default Experiment Report Now", type="primary"):
                with st.spinner("Running 100-request Experiment Lab suite..."):
                    exp_report = run_experiment_lab(
                        ExperimentLabConfig(
                            request_count=dataset.metadata.request_count,
                            seed=dataset.metadata.seed,
                        )
                    )
                    st.session_state["last_experiment_report"] = exp_report
                st.rerun()
        else:
            st.success(
                f"Experiment Report ready: {exp_report.config.request_count} requests "
                f"(Seed {exp_report.config.seed}, Coverage {exp_report.simulation_coverage_pct}%)."
            )
            st.download_button(
                "⬇ Download Experiment Metrics (CSV)",
                data=export_experiment_csv(exp_report),
                file_name="dhaka_experiment_metrics.csv",
                mime="text/csv",
                use_container_width=True,
            )
            exp_json_str = export_experiment_json(exp_report)
            st.download_button(
                "⬇ Download Experiment Report (JSON)",
                data=exp_json_str,
                file_name="dhaka_experiment_report.json",
                mime="application/json",
                use_container_width=True,
            )
            st.download_button(
                "⬇ Download Full Experiment Report (PDF)",
                data=build_experiment_pdf_bytes(exp_report),
                file_name="dhaka_experiment_report.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
            with st.expander("Preview Experiment JSON Report"):
                st.code(exp_json_str[:2500], language="json")
