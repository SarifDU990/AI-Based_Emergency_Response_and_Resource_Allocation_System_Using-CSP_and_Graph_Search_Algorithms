"""Page 2: Live Emergency Map — Interactive Folium Multi-Layer Operations Map."""

import streamlit as st
from streamlit_folium import st_folium

from core.models import SeverityLevel
from ui.components import create_command_center_map, render_disclaimer, render_page_header
from ui.state import get_dataset, get_graph, get_last_outcome, get_last_route, get_simulation


def render() -> None:
    dataset = get_dataset()
    graph = get_graph()
    sim = get_simulation()
    outcome = get_last_outcome()
    last_route = get_last_route()
    theme = st.session_state.get("theme_mode", "dark")

    # Prefer live simulation state if simulation has started
    use_sim = len(sim.event_log) > 0
    active_graph = sim.graph if use_sim else graph
    emergencies = list(sim.emergencies.values()) if use_sim else dataset.emergencies
    vehicles = list(sim.vehicles.values()) if use_sim else dataset.vehicles
    hospitals = list(sim.hospitals.values()) if use_sim else dataset.hospitals
    allocations = (
        [r for recs in sim.active_allocations.values() for r in recs]
        if use_sim
        else (outcome.plan.results if outcome is not None else [])
    )

    render_page_header(
        "🗺️ Live Emergency Map",
        "Interactive Dhaka road topology, vehicles, stations, hospitals, blockages, and active routes.",
        badge_text=f"{active_graph.node_count} NODES • {len(active_graph.blocked_edges())} BLOCKED",
        badge_tone="red" if active_graph.blocked_edges() else "green",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    with st.expander("Map Layer & Severity Filters", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            show_emg = st.checkbox("Emergency Locations", value=True)
            show_roads = st.checkbox("Road Network", value=True)
        with c2:
            show_amb = st.checkbox("Ambulances", value=True)
            show_fire = st.checkbox("Fire Brigades", value=True)
        with c3:
            show_res = st.checkbox("Rescue Vehicles", value=True)
            show_stns = st.checkbox("Fire & Emergency Stations", value=True)
        with c4:
            show_hosp = st.checkbox("Hospitals", value=True)
            show_routes = st.checkbox("Selected Routes & Blocked", value=True)

        sev_filter = st.multiselect(
            "Filter Emergencies by Severity",
            options=[s.value for s in SeverityLevel],
            default=[s.value for s in SeverityLevel],
        )

    filtered_emgs = [e for e in emergencies if e.severity.value in sev_filter]
    routes_to_plot = [last_route] if (last_route is not None and last_route.found) else []

    st.markdown(
        """
        <div class="cc-legend">
            <span>🔴 <b>Critical / Fire / Blocked</b></span>
            <span>🟠 <b>High / Hospital Transfer</b></span>
            <span>🟡 <b>Medium / Congested</b></span>
            <span>🔵 <b>Low / Rescue / Open Road</b></span>
            <span>🟢 <b>Ambulance / Hospital / Dispatch Route</b></span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        f"Showing {len(filtered_emgs)} emergencies • {len(vehicles)} vehicles • "
        f"{len(hospitals)} hospitals • {len(dataset.stations)} stations • "
        f"{len(active_graph.blocked_edges())} blocked road edges"
    )

    fmap = create_command_center_map(
        active_graph,
        emergencies=filtered_emgs,
        vehicles=vehicles,
        hospitals=hospitals,
        stations=dataset.stations,
        allocations=allocations,
        highlighted_routes=routes_to_plot,
        show_roads=show_roads,
        show_blocked=show_routes,
        show_emergencies=show_emg,
        show_ambulances=show_amb,
        show_fire_brigades=show_fire,
        show_rescue_vehicles=show_res,
        show_fire_stations=show_stns,
        show_hospitals=show_hosp,
        show_routes=show_routes,
        theme_mode=theme,
    )

    st_folium(fmap, width=None, height=560, use_container_width=True, returned_objects=[])
