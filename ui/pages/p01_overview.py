"""Page 1: Overview Dashboard — Live Command Center KPIs & Backend Analytics."""

import pandas as pd
import streamlit as st

from core.allocation import EmergencyPriorityEngine
from core.models import EmergencyStatus, ResourceStatus
from ui.components import (
    bar_chart,
    donut_chart,
    render_disclaimer,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)
from ui.state import get_dataset, get_last_outcome, get_simulation


def render() -> None:
    dataset = get_dataset()
    sim = get_simulation()
    outcome = get_last_outcome()
    theme = st.session_state.get("theme_mode", "dark")

    render_page_header(
        "📊 Emergency Operations Overview",
        "Real-time Dhaka dispatch command metrics, fleet readiness, and live backend analytics.",
        badge_text=f"{dataset.metadata.data_source} • SEED {dataset.metadata.seed}",
        badge_tone="blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    # Compute live KPIs strictly from backend state
    emergencies = list(sim.emergencies.values()) if sim.event_log else dataset.emergencies
    vehicles = list(sim.vehicles.values()) if sim.event_log else dataset.vehicles

    total_requests = len(emergencies)
    pending_count = sum(1 for e in emergencies if e.status == EmergencyStatus.PENDING)
    completed_count = sum(1 for e in emergencies if e.status == EmergencyStatus.COMPLETED)

    if sim.event_log:
        active_count = len(sim.active_allocations)
        assigned_veh_count = sum(1 for v in vehicles if v.current_assignment is not None)
        avail_veh_count = sum(1 for v in vehicles if v.status == ResourceStatus.AVAILABLE)
        records = list(sim.completed_allocations) + [
            r for recs in sim.active_allocations.values() for r in recs
        ]
        covered = completed_count + active_count
    elif outcome is not None:
        active_count = len(outcome.assigned_emergencies)
        assigned_veh_count = len({r.vehicle_id for r in outcome.plan.results})
        avail_veh_count = max(
            0,
            sum(1 for v in vehicles if v.status == ResourceStatus.AVAILABLE) - assigned_veh_count,
        )
        records = outcome.plan.results
        covered = active_count
    else:
        active_count = sum(
            1
            for e in emergencies
            if e.status in (EmergencyStatus.ASSIGNED, EmergencyStatus.EN_ROUTE, EmergencyStatus.ON_SCENE)
        )
        assigned_veh_count = sum(1 for v in vehicles if v.current_assignment is not None)
        avail_veh_count = sum(1 for v in vehicles if v.status == ResourceStatus.AVAILABLE)
        records = []
        covered = active_count + completed_count

    if records:
        emg_map = {e.emergency_id: e for e in emergencies}
        resp_times = [
            max(0.0, r.arrival_time_min - emg_map[r.emergency_id].created_at_min)
            for r in records
            if r.emergency_id in emg_map
        ]
        avg_resp_str = f"{(sum(resp_times) / len(resp_times)):.1f} min" if resp_times else "N/A"
    else:
        avg_resp_str = "N/A"

    coverage_pct = (covered / total_requests * 100.0) if total_requests else 0.0
    total_veh = max(1, len(vehicles))
    util_pct = (
        (len({r.vehicle_id for r in records}) / total_veh * 100.0)
        if records
        else (assigned_veh_count / total_veh * 100.0)
    )

    # KPI Row 1
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Total Requests", str(total_requests), f"Seed {dataset.metadata.seed}", tone="blue")
    with c2:
        render_kpi_card("Active Emergencies", str(active_count), f"Completed: {completed_count}", tone="red")
    with c3:
        render_kpi_card("Assigned Vehicles", str(assigned_veh_count), f"Total Fleet: {len(vehicles)}", tone="orange")
    with c4:
        render_kpi_card("Available Vehicles", str(avail_veh_count), "Ready for dispatch", tone="green")

    # KPI Row 2
    c5, c6, c7, c8 = st.columns(4)
    with c5:
        render_kpi_card("Pending Emergencies", str(pending_count), "Awaiting allocation", tone="yellow")
    with c6:
        render_kpi_card("Avg Response Time", avg_resp_str, "Arrival - creation", tone="blue")
    with c7:
        render_kpi_card("Coverage Rate", f"{coverage_pct:.1f}%", f"{covered}/{total_requests} covered", tone="green")
    with c8:
        render_kpi_card("Resource Utilization", f"{util_pct:.1f}%", "Unique fleet engaged", tone="slate")

    # Score emergencies dynamically via EmergencyPriorityEngine
    EmergencyPriorityEngine().prioritize(emergencies, mutate_scores=True)

    # Charts Row
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        type_counts = pd.Series([e.emergency_type.value.replace("_", " ").title() for e in emergencies]).value_counts().reset_index()
        type_counts.columns = ["Type", "Count"]
        st.plotly_chart(
            donut_chart(
                type_counts,
                names="Type",
                values="Count",
                title="Emergency Distribution by Type",
                theme_mode=theme,
                color_discrete_map={
                    "Medical": "#3b82f6",
                    "Fire": "#ef4444",
                    "Road Accident": "#f97316",
                    "Flood": "#eab308",
                },
            ),
            use_container_width=True,
        )

    with col_b:
        sev_counts = pd.Series([e.severity.value.title() for e in emergencies]).value_counts().reset_index()
        sev_counts.columns = ["Severity", "Count"]
        st.plotly_chart(
            bar_chart(
                sev_counts,
                x="Severity",
                y="Count",
                title="Priority / Severity Distribution",
                theme_mode=theme,
                color="Severity",
                color_discrete_map={
                    "Critical": "#ef4444",
                    "High": "#f97316",
                    "Medium": "#eab308",
                    "Low": "#3b82f6",
                },
            ),
            use_container_width=True,
        )

    with col_c:
        veh_df = pd.DataFrame(
            [
                {
                    "Vehicle Type": v.resource_type.value.replace("_", " ").title(),
                    "Status": v.status.value.title(),
                }
                for v in vehicles
            ]
        )
        veh_grp = veh_df.groupby(["Vehicle Type", "Status"]).size().reset_index(name="Count")
        st.plotly_chart(
            bar_chart(
                veh_grp,
                x="Vehicle Type",
                y="Count",
                title="Vehicle Availability & Status",
                theme_mode=theme,
                color="Status",
                color_discrete_map={
                    "Available": "#10b981",
                    "Dispatched": "#3b82f6",
                    "Failed": "#ef4444",
                },
            ),
            use_container_width=True,
        )

    # Recent Activities Section
    st.subheader("Recent Operations & Event Log")
    if sim.event_log:
        log_rows = [
            {
                "Time (min)": ev.time_min,
                "Event ID": ev.event_id,
                "Type": ev.event_type.value,
                "Description": ev.description,
                "Reallocation": ev.reallocation_reason or "-",
            }
            for ev in reversed(sim.event_log[-15:])
        ]
        st.dataframe(pd.DataFrame(log_rows), use_container_width=True, hide_index=True)
    elif outcome is not None and outcome.plan.results:
        alloc_rows = [
            {
                "Emergency": r.emergency_id,
                "Vehicle": r.vehicle_id,
                "Team": r.team_id,
                "Hospital": r.hospital_id or "None",
                "Arrival (min)": r.arrival_time_min,
                "Distance (km)": r.total_distance_km,
            }
            for r in outcome.plan.results[:15]
        ]
        st.dataframe(pd.DataFrame(alloc_rows), use_container_width=True, hide_index=True)
    else:
        render_empty_state(
            "No Active Dispatch Events Yet",
            "Run the CSP Solver or start the Simulation Control Center to generate live dispatch activity.",
        )
