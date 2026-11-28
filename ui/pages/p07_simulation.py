"""Page 7: Simulation Control Center — Playback, Live Disruptions & Event Log."""

import pandas as pd
import streamlit as st

from core.models import (
    EmergencyRequest,
    EmergencyType,
    EventType,
    HospitalCapability,
    SeverityLevel,
    SimulationEvent,
    SimulationStatus,
    TeamSpecialization,
    VehicleType,
)
from ui.components import (
    line_chart,
    render_disclaimer,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)
from ui.state import get_dataset, get_simulation


def render() -> None:
    dataset = get_dataset()
    sim = get_simulation()
    theme = st.session_state.get("theme_mode", "dark")

    render_page_header(
        "⏱️ Simulation Control Center",
        "Control event-driven discrete simulation, inject Dhaka disruptions, and audit reallocations.",
        badge_text=f"SIM {sim.status.value.upper()} • t={sim.sim_time_min:.1f}m",
        badge_tone="green" if sim.status == SimulationStatus.RUNNING else "blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    # Playback controls bar
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        if st.button("▶ Start", use_container_width=True, disabled=sim.status != SimulationStatus.IDLE):
            sim.start()
            st.rerun()
    with c2:
        if st.button("⏸ Pause", use_container_width=True, disabled=sim.status != SimulationStatus.RUNNING):
            sim.pause()
            st.rerun()
    with c3:
        if st.button("⏯ Resume", use_container_width=True, disabled=sim.status != SimulationStatus.PAUSED):
            sim.resume()
            st.rerun()
    with c4:
        if st.button("⏭ Step", use_container_width=True, disabled=sim.status in (SimulationStatus.PAUSED, SimulationStatus.COMPLETED)):
            sim.step(apply_speed=True)
            st.rerun()
    with c5:
        if st.button("⏩ Run To End", use_container_width=True, disabled=sim.status in (SimulationStatus.PAUSED, SimulationStatus.COMPLETED)):
            with st.spinner("Running simulation to horizon..."):
                sim.run_to_end()
            st.rerun()
    with c6:
        if st.button("🔄 Reset", use_container_width=True):
            st.session_state["confirm_reset_sim"] = True

    if st.session_state.get("confirm_reset_sim"):
        st.warning("Resetting clears simulation event logs and restores initial state. Confirm?")
        rc1, rc2 = st.columns(2)
        with rc1:
            if st.button("Confirm Reset", type="primary"):
                sim.reset()
                st.session_state["confirm_reset_sim"] = False
                st.rerun()
        with rc2:
            if st.button("Cancel Reset"):
                st.session_state["confirm_reset_sim"] = False
                st.rerun()

    speed = st.select_slider(
        "Simulation Speed Multiplier",
        options=[0.5, 1.0, 2.0, 4.0, 8.0],
        value=float(sim.speed_multiplier) if sim.speed_multiplier in (0.5, 1.0, 2.0, 4.0, 8.0) else 1.0,
    )
    if speed != sim.speed_multiplier:
        sim.set_speed(float(speed))

    # Live simulation KPIs (Sim time vs Wall clock explicitly separated!)
    snap = sim.snapshots[-1]
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Sim Clock", f"{sim.sim_time_min:.1f} min", f"Wall CPU: {sim.wall_clock_elapsed_sec:.3f}s", tone="blue")
    with k2:
        render_kpi_card("Active Dispatches", str(snap.active_count), f"Completed: {snap.completed_count}", tone="green")
    with k3:
        render_kpi_card("Pending / Waiting", str(snap.pending_count), f"Failed: {snap.unassignable_count}", tone="yellow")
    with k4:
        render_kpi_card("Fleet Avail / Failed", f"{snap.available_vehicles} / {snap.failed_vehicles}", f"Blocked roads: {snap.blocked_edges}", tone="orange")
    with k5:
        hist_valid = sim.validate_simulation_history().is_valid
        render_kpi_card("Hard Constraints", "VALID" if hist_valid else "VIOLATION", f"Free beds: {snap.total_available_beds}", tone="green" if hist_valid else "red")

    # Live Disruption Injection Panel
    st.subheader("Inject Live Dynamic Events")
    t_emg, t_road, t_veh, t_hosp = st.tabs(
        ["🚨 Add Emergency", "🚧 Block / Reopen Road", "🚑 Vehicle Breakdown", "🏥 Hospital Capacity"]
    )
    nodes = [n.node_id for n in sim.graph.get_all_nodes()]
    node_map = {n.node_id: n for n in sim.graph.get_all_nodes()}
    next_ev_t = round(sim.sim_time_min + 0.1, 2)

    with t_emg:
        with st.form("sim_add_emg"):
            ec1, ec2, ec3 = st.columns(3)
            with ec1:
                dyn_node = st.selectbox("Node", nodes, key="sim_node")
                dyn_type = st.selectbox("Type", [t.value for t in EmergencyType], key="sim_etype")
            with ec2:
                dyn_sev = st.selectbox("Severity", [s.value for s in SeverityLevel], key="sim_sev")
                dyn_dl = st.number_input("Deadline Offset (min)", 10.0, 120.0, 40.0)
            with ec3:
                dyn_aff = st.number_input("Affected People", 1, 10, 1)
            if st.form_submit_button("Inject New Emergency Now", type="primary"):
                if sim.status == SimulationStatus.IDLE:
                    sim.start()
                nd = node_map[dyn_node]
                et = EmergencyType(dyn_type)
                emg_id = f"EMG_SIM_{len(sim.emergencies) + 1:04d}"
                req = EmergencyRequest(
                    emergency_id=emg_id,
                    emergency_type=et,
                    location_node=nd.node_id,
                    lat=nd.lat,
                    lon=nd.lon,
                    severity=SeverityLevel(dyn_sev),
                    affected_people=int(dyn_aff),
                    deadline_min=sim.sim_time_min + float(dyn_dl),
                    created_at_min=sim.sim_time_min,
                    required_vehicle_types=(
                        (VehicleType.FIRE_BRIGADE,)
                        if et == EmergencyType.FIRE
                        else (
                            (VehicleType.RESCUE_VEHICLE,)
                            if et == EmergencyType.FLOOD
                            else (VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE)
                        )
                    ),
                    required_vehicle_capabilities=(
                        frozenset({"fire_suppression"})
                        if et == EmergencyType.FIRE
                        else (
                            frozenset({"flood_boat"})
                            if et == EmergencyType.FLOOD
                            else frozenset({"patient_transport"})
                        )
                    ),
                    required_team_skill=(
                        TeamSpecialization.FIREFIGHTER
                        if et == EmergencyType.FIRE
                        else (
                            TeamSpecialization.FLOOD_RESPONSE
                            if et == EmergencyType.FLOOD
                            else TeamSpecialization.PARAMEDIC
                        )
                    ),
                    required_team_capabilities=(
                        frozenset({"firefighting"})
                        if et == EmergencyType.FIRE
                        else (
                            frozenset({"water_rescue"})
                            if et == EmergencyType.FLOOD
                            else frozenset({"first_aid"})
                        )
                    ),
                    requires_hospital=et in (EmergencyType.MEDICAL, EmergencyType.ROAD_ACCIDENT),
                    required_hospital_capability=(
                        HospitalCapability.GENERAL_EMERGENCY
                        if et in (EmergencyType.MEDICAL, EmergencyType.ROAD_ACCIDENT)
                        else None
                    ),
                )
                sim.schedule_event(
                    SimulationEvent(f"UI_EMG_{len(sim.event_log) + 1}", next_ev_t, EventType.NEW_EMERGENCY, f"Injected {emg_id}", {"emergency": req})
                )
                sim.step(dt_min=0.2)
                st.success(f"Injected {emg_id} and triggered reallocation.")
                st.rerun()

    with t_road:
        edge_opts = [f"{e.edge_id}: {e.u} -> {e.v} ({'BLOCKED' if e.is_blocked else 'OPEN'})" for e in sim.graph.get_all_edges()]
        sel_edge_str = st.selectbox("Select Road Segment", edge_opts)
        sel_edge_id = sel_edge_str.split(":")[0]
        sel_edge = sim.graph.get_edge_by_id(sel_edge_id)
        rc1, rc2 = st.columns(2)
        with rc1:
            if st.button("Block Selected Road", use_container_width=True):
                if sim.status == SimulationStatus.IDLE:
                    sim.start()
                sim.schedule_event(
                    SimulationEvent(
                        f"UI_BLK_{len(sim.event_log) + 1}",
                        next_ev_t,
                        EventType.ROAD_BLOCKED,
                        f"Operator blocked {sel_edge.u}->{sel_edge.v}",
                        {"u": sel_edge.u, "v": sel_edge.v, "both_directions": True, "reason": "Operator blockage"},
                    )
                )
                sim.step(dt_min=0.2)
                st.rerun()
        with rc2:
            if st.button("Reopen Selected Road", use_container_width=True):
                if sim.status == SimulationStatus.IDLE:
                    sim.start()
                sim.schedule_event(
                    SimulationEvent(
                        f"UI_REOPEN_{len(sim.event_log) + 1}",
                        next_ev_t,
                        EventType.ROAD_REOPENED,
                        f"Operator reopened {sel_edge.u}->{sel_edge.v}",
                        {"u": sel_edge.u, "v": sel_edge.v, "both_directions": True},
                    )
                )
                sim.step(dt_min=0.2)
                st.rerun()

    with t_veh:
        v_ids = [f"{v.resource_id} ({v.status.value})" for v in sim.vehicles.values()]
        sel_v = st.selectbox("Select Vehicle", v_ids).split(" ")[0]
        vc1, vc2 = st.columns(2)
        with vc1:
            if st.button("Trigger Vehicle Breakdown", use_container_width=True):
                if sim.status == SimulationStatus.IDLE:
                    sim.start()
                sim.schedule_event(
                    SimulationEvent(
                        f"UI_VBRK_{len(sim.event_log) + 1}",
                        next_ev_t,
                        EventType.VEHICLE_BREAKDOWN,
                        f"Breakdown on {sel_v}",
                        {"vehicle_id": sel_v},
                    )
                )
                sim.step(dt_min=0.2)
                st.rerun()
        with vc2:
            if st.button("Restore Vehicle Available", use_container_width=True):
                if sim.status == SimulationStatus.IDLE:
                    sim.start()
                sim.schedule_event(
                    SimulationEvent(
                        f"UI_VAVAIL_{len(sim.event_log) + 1}",
                        next_ev_t,
                        EventType.VEHICLE_AVAILABLE,
                        f"Restored {sel_v}",
                        {"vehicle_id": sel_v},
                    )
                )
                sim.step(dt_min=0.2)
                st.rerun()

    with t_hosp:
        h_ids = [f"{h.hospital_id} (Beds: {h.available_beds}/{h.total_beds})" for h in sim.hospitals.values()]
        sel_h = st.selectbox("Select Hospital", h_ids).split(" ")[0]
        bed_delta = st.number_input("Bed Capacity Delta (+/-)", -20, 50, 5)
        if st.button("Apply Hospital Capacity Event", type="primary"):
            if sim.status == SimulationStatus.IDLE:
                sim.start()
            sim.schedule_event(
                SimulationEvent(
                    f"UI_HOSP_{len(sim.event_log) + 1}",
                    next_ev_t,
                    EventType.HOSPITAL_CAPACITY_CHANGED,
                    f"Capacity delta {bed_delta:+d} on {sel_h}",
                    {"hospital_id": sel_h, "bed_delta": int(bed_delta)},
                )
            )
            sim.step(dt_min=0.2)
            st.rerun()

    # Chronological Event Log, Active Dispatches & Timeline Chart
    tab_log, tab_active, tab_chart = st.tabs(
        ["📜 Chronological Event Log", "🚒 Active Dispatches", "📉 Simulation Timeline"]
    )

    with tab_log:
        if not sim.event_log:
            render_empty_state("Simulation Idle", "Click '▶ Start' to begin processing events and dispatches.")
        else:
            ev_df = pd.DataFrame(
                [
                    {
                        "Event ID": ev.event_id,
                        "Sim Time (m)": ev.time_min,
                        "Event Type": ev.event_type.value,
                        "Affected": ", ".join(ev.affected_resources) or "-",
                        "Allocation Changes": " | ".join(ev.allocation_changes) or "-",
                        "Reallocation Reason": ev.reallocation_reason or "-",
                    }
                    for ev in sim.event_log
                ]
            )
            st.dataframe(ev_df, use_container_width=True, hide_index=True)

    with tab_active:
        active_rows = [
            {
                "Emergency": r.emergency_id,
                "Vehicle": r.vehicle_id,
                "Team": r.team_id,
                "Hospital": r.hospital_id or "None",
                "Arrival (m)": r.arrival_time_min,
                "Completion (m)": r.completion_time_min,
                "Route": " -> ".join(r.to_scene_path),
            }
            for recs in sim.active_allocations.values()
            for r in recs
        ]
        if not active_rows:
            render_empty_state("No Active Dispatches", "No vehicles are currently mid-mission at this simulation timestamp.")
        else:
            st.dataframe(pd.DataFrame(active_rows), use_container_width=True, hide_index=True)

    with tab_chart:
        if len(sim.snapshots) <= 1:
            render_empty_state("Timeline Pending", "Advance the simulation with '⏭ Step' or '⏩ Run To End' to plot metrics over time.")
        else:
            snap_df = pd.DataFrame(
                [
                    {
                        "Sim Time (min)": s.time_min,
                        "Pending": s.pending_count,
                        "Active": s.active_count,
                        "Completed": s.completed_count,
                        "Available Vehicles": s.available_vehicles,
                    }
                    for s in sim.snapshots
                ]
            )
            st.plotly_chart(
                line_chart(
                    snap_df,
                    x="Sim Time (min)",
                    y_cols=["Pending", "Active", "Completed", "Available Vehicles"],
                    title="Emergency Queue & Fleet Dynamics Over Simulation Time",
                    theme_mode=theme,
                    color_discrete_map={
                        "Pending": "#eab308",
                        "Active": "#3b82f6",
                        "Completed": "#10b981",
                        "Available Vehicles": "#f97316",
                    },
                ),
                use_container_width=True,
            )
