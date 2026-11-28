"""Page 6: Route Optimization — Manual BFS, UCS, Dijkstra, and A* Routing & Map."""

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from core.graph import compare_graph_search_algorithms, find_route
from core.models import VehicleType
from ui.components import (
    bar_chart,
    create_command_center_map,
    render_disclaimer,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)
from ui.state import get_dataset, get_graph


def render() -> None:
    dataset = get_dataset()
    graph = get_graph()
    theme = st.session_state.get("theme_mode", "dark")

    render_page_header(
        "🧭 Route Optimization Engine",
        "Compute and compare manual BFS, UCS, Dijkstra, and A* paths across Dhaka City.",
        badge_text="FROM-SCRATCH GRAPH SEARCH",
        badge_tone="blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    nodes = [n.node_id for n in graph.get_all_nodes()]
    node_names = {n.node_id: f"{n.node_id} — {n.name}" for n in graph.get_all_nodes()}

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        origin = st.selectbox("Origin Node", options=nodes, format_func=lambda x: node_names[x], index=0)
    with c2:
        dest_idx = min(len(nodes) - 1, 10)
        destination = st.selectbox("Destination Node", options=nodes, format_func=lambda x: node_names[x], index=dest_idx)
    with c3:
        alg_label = st.selectbox("Primary Algorithm", options=["A* Search", "Dijkstra", "UCS", "BFS"])
        alg_map = {"A* Search": "astar", "Dijkstra": "dijkstra", "UCS": "ucs", "BFS": "bfs"}
        alg_key = alg_map[alg_label]
    with c4:
        metric = st.selectbox("Cost Objective", options=["time", "distance", "cost"])
        vtype_opt = st.selectbox(
            "Vehicle Accessibility Filter",
            options=["All Vehicles"] + [vt.value for vt in VehicleType],
        )
        vtype = None if vtype_opt == "All Vehicles" else VehicleType(vtype_opt)

    bc1, bc2 = st.columns(2)
    with bc1:
        if st.button("Compute Optimal Route", type="primary", use_container_width=True):
            res = find_route(graph, origin, destination, algorithm=alg_key, metric=metric, vehicle_type=vtype)  # type: ignore[arg-type]
            st.session_state["last_route_result"] = res
            st.session_state["last_route_comparisons"] = [res]
    with bc2:
        if st.button("Compare All 4 Algorithms", use_container_width=True):
            all_res = compare_graph_search_algorithms(graph, origin, destination, metric=metric, vehicle_type=vtype)  # type: ignore[arg-type]
            st.session_state["last_route_comparisons"] = all_res
            st.session_state["last_route_result"] = next((r for r in all_res if r.algorithm == alg_key), all_res[-1])

    route = st.session_state.get("last_route_result")
    comparisons = st.session_state.get("last_route_comparisons")

    if route is None:
        render_empty_state(
            "No Route Computed",
            "Choose an origin, destination, and search algorithm above to calculate and visualize the route.",
        )
        return

    if not route.found:
        st.error(f"No accessible route found from {route.start_node} to {route.goal_node} (check road blockages or one-way links).")

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Origin → Dest", f"{route.start_node} → {route.goal_node}", f"Algorithm: {route.algorithm.upper()}", tone="blue")
    with k2:
        render_kpi_card("Distance", f"{route.total_distance_km:.2f} km" if route.found else "∞", f"Hops: {route.hop_count}", tone="green" if route.found else "red")
    with k3:
        render_kpi_card("Est. Travel Time", f"{route.total_time_min:.2f} min" if route.found else "∞", f"Objective: {metric}", tone="orange" if route.found else "red")
    with k4:
        render_kpi_card("Path Cost", f"{route.total_cost:.2f}" if route.found else "∞", f"Runtime: {route.runtime_ms:.3f} ms", tone="slate")
    with k5:
        render_kpi_card("Explored Nodes", str(route.nodes_expanded), "Manual frontier expansions", tone="blue")

    if route.found:
        st.info("**Selected Path:** " + " → ".join(route.path))

    overlay_all = True
    if comparisons and len(comparisons) > 1:
        overlay_all = st.checkbox("Overlay All 4 Algorithm Routes on Map", value=True)
        st.markdown(
            '<div class="cc-legend">'
            '<span>🟦 <b>A*</b></span>'
            '<span>🟧 <b>Dijkstra</b></span>'
            '<span>🟩 <b>UCS</b></span>'
            '<span>🩵 <b>BFS</b></span>'
            '<span>▶️ <b>Origin</b></span>'
            '<span>🚩 <b>Destination</b></span>'
            '</div>',
            unsafe_allow_html=True,
        )

    map_col, tbl_col = st.columns([3, 2])
    with map_col:
        routes_for_map = [r for r in (comparisons if overlay_all and comparisons else [route]) if r.found]
        fmap = create_command_center_map(
            graph,
            hospitals=dataset.hospitals,
            stations=dataset.stations,
            highlighted_routes=routes_for_map,
            show_emergencies=False,
            show_ambulances=False,
            show_fire_brigades=False,
            show_rescue_vehicles=False,
            theme_mode=theme,
        )
        st_folium(fmap, width=None, height=460, use_container_width=True, returned_objects=[])

    with tbl_col:
        if comparisons:
            comp_df = pd.DataFrame(
                [
                    {
                        "Algorithm": r.algorithm.upper(),
                        "Found": r.found,
                        "Hops": r.hop_count,
                        "Distance (km)": round(r.total_distance_km, 2) if r.found else None,
                        "Time (min)": round(r.total_time_min, 2) if r.found else None,
                        "Cost": round(r.total_cost, 2) if r.found else None,
                        "Expanded": r.nodes_expanded,
                        "Runtime (ms)": r.runtime_ms,
                    }
                    for r in comparisons
                ]
            )
            st.dataframe(comp_df, use_container_width=True, hide_index=True)
            st.plotly_chart(
                bar_chart(comp_df, x="Algorithm", y="Expanded", title="Nodes Expanded per Search", theme_mode=theme),
                use_container_width=True,
            )
