"""Page 4: Resource Management — Fleet, Rescue Teams, Hospitals & Breakdown Controls."""

import pandas as pd
import streamlit as st

from core.models import ResourceStatus
from ui.components import render_disclaimer, render_kpi_card, render_page_header
from ui.state import get_dataset


def render() -> None:
    dataset = get_dataset()

    render_page_header(
        "🚑 Resource & Fleet Management",
        "Inspect inventory, capacities, capabilities, assignments, and toggle operational status.",
        badge_text=f"{len(dataset.vehicles)} VEHICLES • {len(dataset.rescue_teams)} TEAMS",
        badge_tone="green",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    avail_v = sum(1 for v in dataset.vehicles if v.status == ResourceStatus.AVAILABLE)
    failed_v = sum(1 for v in dataset.vehicles if v.status == ResourceStatus.FAILED)
    avail_t = sum(1 for t in dataset.rescue_teams if t.status == ResourceStatus.AVAILABLE)
    avail_beds = sum(h.available_beds for h in dataset.hospitals if h.is_operational)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Available Vehicles", str(avail_v), f"Total: {len(dataset.vehicles)}", tone="green")
    with k2:
        render_kpi_card("Unavailable / Failed", str(failed_v), "Mechanical / offline", tone="red" if failed_v else "slate")
    with k3:
        render_kpi_card("Available Teams", str(avail_t), f"Total: {len(dataset.rescue_teams)}", tone="blue")
    with k4:
        render_kpi_card("Available Hospital Beds", str(avail_beds), f"{len(dataset.hospitals)} hospitals", tone="green")

    tab_v, tab_t, tab_h = st.tabs(["🚒 Vehicles Inventory", "🧑‍🚒 Rescue Teams", "🏥 Hospitals"])

    with tab_v:
        vf1, vf2 = st.columns([2, 1])
        with vf1:
            veh_search = st.text_input("Search Vehicle ID or Node", key="veh_search_q", placeholder="e.g., VEH_AMB_001")
        with vf2:
            v_types = sorted({v.resource_type.value for v in dataset.vehicles})
            veh_type_filter = st.multiselect("Filter Vehicle Type", options=v_types, default=v_types)

        filtered_vehs = [
            v
            for v in dataset.vehicles
            if v.resource_type.value in veh_type_filter
            and (
                not veh_search.strip()
                or veh_search.lower() in v.resource_id.lower()
                or veh_search.lower() in v.current_node.lower()
            )
        ]
        v_df = pd.DataFrame(
            [
                {
                    "Vehicle ID": v.resource_id,
                    "Type": v.resource_type.value,
                    "Location": v.current_node,
                    "Patient Cap": v.capacity,
                    "Crew Cap": v.personnel_capacity,
                    "Capabilities": ", ".join(sorted(v.capabilities)),
                    "Op Cost/km": v.operating_cost,
                    "Status": v.status.value,
                    "Assignment": v.current_assignment or "None",
                }
                for v in filtered_vehs
            ]
        )
        st.dataframe(v_df, use_container_width=True, hide_index=True)

        st.subheader("Vehicle Availability / Breakdown Control")
        vc1, vc2, vc3 = st.columns([2, 1, 1])
        with vc1:
            sel_vid = st.selectbox("Select Vehicle", [v.resource_id for v in dataset.vehicles])
        target_v = next(v for v in dataset.vehicles if v.resource_id == sel_vid)
        with vc2:
            if st.button("Mark Available", key="veh_avail", use_container_width=True):
                target_v.status = ResourceStatus.AVAILABLE
                target_v.current_assignment = None
                st.success(f"{sel_vid} marked AVAILABLE.")
                st.rerun()
        with vc3:
            if st.button("Simulate Breakdown", key="veh_fail", use_container_width=True):
                target_v.status = ResourceStatus.FAILED
                st.warning(f"{sel_vid} marked FAILED.")
                st.rerun()

    with tab_t:
        t_df = pd.DataFrame(
            [
                {
                    "Team ID": t.resource_id,
                    "Specialization": t.resource_type.value,
                    "Location": t.current_node,
                    "Team Size": t.capacity,
                    "Capabilities": ", ".join(sorted(t.capabilities)),
                    "Hourly Cost": t.operating_cost,
                    "Status": t.status.value,
                    "Assignment": t.current_assignment or "None",
                }
                for t in dataset.rescue_teams
            ]
        )
        st.dataframe(t_df, use_container_width=True, hide_index=True)

        st.subheader("Rescue Team Availability Control")
        tc1, tc2, tc3 = st.columns([2, 1, 1])
        with tc1:
            sel_tid = st.selectbox("Select Rescue Team", [t.resource_id for t in dataset.rescue_teams])
        target_t = next(t for t in dataset.rescue_teams if t.resource_id == sel_tid)
        with tc2:
            if st.button("Mark Team Available", key="team_avail", use_container_width=True):
                target_t.status = ResourceStatus.AVAILABLE
                target_t.current_assignment = None
                st.success(f"{sel_tid} marked AVAILABLE.")
                st.rerun()
        with tc3:
            if st.button("Mark Team Unavailable", key="team_fail", use_container_width=True):
                target_t.status = ResourceStatus.FAILED
                st.warning(f"{sel_tid} marked FAILED.")
                st.rerun()

    with tab_h:
        h_df = pd.DataFrame(
            [
                {
                    "Hospital ID": h.hospital_id,
                    "Name": h.name,
                    "Zone": h.zone,
                    "Available Beds": h.available_beds,
                    "Total Beds": h.total_beds,
                    "Occupancy": round(h.occupancy_ratio, 3),
                    "ICU (Avail/Total)": f"{h.available_icu_beds}/{h.total_icu_beds}",
                    "Capabilities": ", ".join(sorted(c.value for c in h.supported_capabilities)),
                    "Operational": h.is_operational,
                }
                for h in dataset.hospitals
            ]
        )
        st.dataframe(
            h_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Occupancy": st.column_config.ProgressColumn(
                    "Bed Occupancy",
                    min_value=0.0,
                    max_value=1.0,
                    format="%.0f%%" if False else "%.2f",
                )
            },
        )

        hc1, hc2, hc3, hc4 = st.columns([2, 1, 1, 1])
        with hc1:
            sel_hid = st.selectbox("Select Hospital", [h.hospital_id for h in dataset.hospitals])
        target_h = next(h for h in dataset.hospitals if h.hospital_id == sel_hid)
        with hc2:
            new_beds = st.number_input("Available Beds", 0, target_h.total_beds, target_h.available_beds)
        with hc3:
            new_icu = st.number_input("Available ICU", 0, target_h.total_icu_beds, target_h.available_icu_beds)
        with hc4:
            op_state = st.checkbox("Operational", value=target_h.is_operational)
        if st.button("Update Hospital Capacity", type="primary"):
            target_h.available_beds = int(new_beds)
            target_h.available_icu_beds = int(new_icu)
            target_h.is_operational = op_state
            st.success(f"Updated {sel_hid}.")
            st.rerun()
