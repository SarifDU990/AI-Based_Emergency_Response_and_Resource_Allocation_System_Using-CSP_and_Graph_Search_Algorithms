"""Page 3: Emergency Management — Add, Edit, Cancel, Search & Priority Table."""

import pandas as pd
import streamlit as st

from core.allocation import EmergencyPriorityEngine
from core.models import (
    EmergencyRequest,
    EmergencyStatus,
    EmergencyType,
    HospitalCapability,
    SeverityLevel,
    TeamSpecialization,
    VehicleType,
)
from ui.components import render_disclaimer, render_empty_state, render_page_header
from ui.state import get_dataset, get_graph, sync_graph_from_dataset


def render() -> None:
    dataset = get_dataset()
    graph = get_graph()

    render_page_header(
        "🚨 Emergency Management",
        "Create, edit, search, prioritize, and cancel emergency incidents with validation.",
        badge_text=f"{len(dataset.emergencies)} REQUESTS",
        badge_tone="orange",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    EmergencyPriorityEngine().prioritize(dataset.emergencies, mutate_scores=True)
    node_options = [n.node_id for n in graph.get_all_nodes()]
    node_map = {n.node_id: n for n in graph.get_all_nodes()}

    tab_list, tab_add, tab_edit = st.tabs(["📋 Search & Filter Table", "➕ Add Emergency", "✏️ Edit / Cancel"])

    with tab_list:
        f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
        with f1:
            search_q = st.text_input("Search by ID or Node", placeholder="e.g., EMG_0001 or N_FARMGATE")
        with f2:
            type_f = st.multiselect(
                "Emergency Type",
                options=[t.value for t in EmergencyType],
                default=[t.value for t in EmergencyType],
            )
        with f3:
            sev_f = st.multiselect(
                "Severity",
                options=[s.value for s in SeverityLevel],
                default=[s.value for s in SeverityLevel],
            )
        with f4:
            status_f = st.multiselect(
                "Status",
                options=[s.value for s in EmergencyStatus],
                default=[s.value for s in EmergencyStatus],
            )

        filtered = [
            e
            for e in dataset.emergencies
            if (
                not search_q.strip()
                or search_q.lower() in e.emergency_id.lower()
                or search_q.lower() in e.location_node.lower()
            )
            and e.emergency_type.value in type_f
            and e.severity.value in sev_f
            and e.status.value in status_f
        ]
        filtered.sort(key=lambda e: (-e.priority_score, e.deadline_min, e.emergency_id))

        if not filtered:
            render_empty_state("No Matching Emergencies", "Adjust your search query or status filters.")
        else:
            df = pd.DataFrame(
                [
                    {
                        "Emergency ID": e.emergency_id,
                        "Type": e.emergency_type.value,
                        "Severity": e.severity.value.upper(),
                        "Location": e.location_node,
                        "Affected": e.affected_people,
                        "Deadline (m)": e.deadline_min,
                        "Veh Qty": e.required_vehicle_count,
                        "Team Qty": e.required_team_count,
                        "Priority": round(e.priority_score, 3),
                        "Status": e.status.value,
                    }
                    for e in filtered
                ]
            )
            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Priority": st.column_config.ProgressColumn(
                        "Priority",
                        help="Normalized urgency score [0.0 – 1.0]",
                        min_value=0.0,
                        max_value=1.0,
                        format="%.2f",
                    ),
                    "Deadline (m)": st.column_config.NumberColumn("Deadline (m)", format="%.1f"),
                },
            )

    with tab_add:
        with st.form("add_emergency_form"):
            c1, c2, c3 = st.columns(3)
            with c1:
                new_id = st.text_input("Emergency ID", value=f"EMG_CUSTOM_{len(dataset.emergencies) + 1:03d}")
                etype = st.selectbox("Emergency Type", options=[t.value for t in EmergencyType])
                sev = st.selectbox("Severity", options=[s.value for s in SeverityLevel], index=0)
            with c2:
                loc_node = st.selectbox(
                    "Location Node",
                    options=node_options,
                    format_func=lambda nid: f"{nid} — {node_map[nid].name} ({node_map[nid].zone})",
                )
                affected = st.number_input("Affected People", min_value=0, max_value=50, value=2)
                deadline = st.number_input("Deadline (minutes)", min_value=5.0, max_value=360.0, value=45.0)
            with c3:
                veh_cnt = st.number_input("Required Vehicles", min_value=1, max_value=5, value=1)
                team_cnt = st.number_input("Required Rescue Teams", min_value=1, max_value=5, value=1)
                needs_hosp = st.checkbox("Requires Hospital Transport", value=True)
                needs_icu = st.checkbox("Requires ICU Bed", value=False)

            submitted = st.form_submit_button("Add Emergency Request", type="primary")
            if submitted:
                if any(e.emergency_id == new_id.strip() for e in dataset.emergencies):
                    st.error(f"Emergency ID '{new_id.strip()}' already exists.")
                else:
                    node = node_map[loc_node]
                    et_enum = EmergencyType(etype)
                    req_veh_types = (
                        (VehicleType.FIRE_BRIGADE,)
                        if et_enum == EmergencyType.FIRE
                        else (
                            (VehicleType.RESCUE_VEHICLE,)
                            if et_enum == EmergencyType.FLOOD
                            else (VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE)
                        )
                    )
                    req_veh_caps = (
                        frozenset({"fire_suppression"})
                        if et_enum == EmergencyType.FIRE
                        else (
                            frozenset({"flood_boat"})
                            if et_enum == EmergencyType.FLOOD
                            else frozenset({"patient_transport"})
                        )
                    )
                    req_team_skill = (
                        TeamSpecialization.FIREFIGHTER
                        if et_enum == EmergencyType.FIRE
                        else (
                            TeamSpecialization.FLOOD_RESPONSE
                            if et_enum == EmergencyType.FLOOD
                            else TeamSpecialization.PARAMEDIC
                        )
                    )
                    req_team_caps = (
                        frozenset({"firefighting"})
                        if et_enum == EmergencyType.FIRE
                        else (
                            frozenset({"water_rescue"})
                            if et_enum == EmergencyType.FLOOD
                            else frozenset({"first_aid"})
                        )
                    )
                    try:
                        new_req = EmergencyRequest(
                            emergency_id=new_id.strip(),
                            emergency_type=et_enum,
                            location_node=node.node_id,
                            lat=node.lat,
                            lon=node.lon,
                            severity=SeverityLevel(sev),
                            affected_people=int(affected),
                            deadline_min=float(deadline),
                            required_vehicle_capabilities=req_veh_caps,
                            required_team_capabilities=req_team_caps,
                            required_vehicle_types=req_veh_types,
                            required_team_skill=req_team_skill,
                            required_vehicle_count=int(veh_cnt),
                            required_team_count=int(team_cnt),
                            requires_hospital=needs_hosp,
                            requires_icu=needs_icu and needs_hosp,
                            required_hospital_capability=(
                                HospitalCapability.GENERAL_EMERGENCY if needs_hosp else None
                            ),
                        )
                        dataset.emergencies.append(new_req)
                        sync_graph_from_dataset()
                        st.success(f"Added emergency {new_req.emergency_id}.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Validation error: {exc}")

    with tab_edit:
        if not dataset.emergencies:
            render_empty_state("No Emergencies", "Add an emergency first.")
            return

        selected_id = st.selectbox(
            "Select Emergency to Edit or Cancel",
            options=[e.emergency_id for e in dataset.emergencies],
        )
        target = next(e for e in dataset.emergencies if e.emergency_id == selected_id)

        with st.form("edit_emergency_form"):
            ec1, ec2, ec3 = st.columns(3)
            with ec1:
                new_sev = st.selectbox(
                    "Severity",
                    options=[s.value for s in SeverityLevel],
                    index=[s.value for s in SeverityLevel].index(target.severity.value),
                )
            with ec2:
                new_aff = st.number_input("Affected People", min_value=0, max_value=50, value=target.affected_people)
            with ec3:
                new_dl = st.number_input("Deadline (min)", min_value=5.0, max_value=360.0, value=float(target.deadline_min))

            ec4, ec5 = st.columns(2)
            with ec4:
                new_vc = st.number_input("Required Vehicles", min_value=1, max_value=5, value=target.required_vehicle_count)
            with ec5:
                new_tc = st.number_input("Required Teams", min_value=1, max_value=5, value=target.required_team_count)

            save_btn = st.form_submit_button("Save Changes", type="primary")
            if save_btn:
                target.severity = SeverityLevel(new_sev)
                target.affected_people = int(new_aff)
                target.deadline_min = float(new_dl)
                target.required_vehicle_count = int(new_vc)
                target.required_team_count = int(new_tc)
                st.success(f"Updated {target.emergency_id}.")
                st.rerun()

        st.divider()
        if st.button("Cancel Selected Emergency", type="secondary"):
            st.session_state["confirm_cancel_id"] = target.emergency_id

        if st.session_state.get("confirm_cancel_id") == target.emergency_id:
            st.warning(f"Confirm cancellation of emergency **{target.emergency_id}**?")
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("Confirm Cancel", type="primary"):
                    target.status = EmergencyStatus.CANCELLED
                    st.session_state["confirm_cancel_id"] = None
                    st.success(f"Emergency {target.emergency_id} marked CANCELLED.")
                    st.rerun()
            with cc2:
                if st.button("Keep Active"):
                    st.session_state["confirm_cancel_id"] = None
                    st.rerun()
