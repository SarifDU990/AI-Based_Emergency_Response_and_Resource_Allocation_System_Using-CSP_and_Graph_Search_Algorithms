"""Interactive Folium command-center map builder supporting all entity and route layers."""

import math

import folium

from core.graph import DhakaRoadGraph
from core.models import (
    AllocationResult,
    EmergencyRequest,
    EmergencyStation,
    Hospital,
    RouteResult,
    StationType,
    Vehicle,
    VehicleType,
)


def _spiral_offset(index_at_node: int) -> tuple[float, float]:
    """Deterministic small geographic offset so co-located markers stay individually clickable."""
    if index_at_node == 0:
        return 0.0, 0.0
    angle = index_at_node * 2.39996  # Golden angle radians
    radius = 0.00045 * math.sqrt(index_at_node)
    return radius * math.sin(angle), radius * math.cos(angle)


def create_command_center_map(
    graph: DhakaRoadGraph,
    *,
    emergencies: list[EmergencyRequest] = (),  # type: ignore[assignment]
    vehicles: list[Vehicle] = (),  # type: ignore[assignment]
    hospitals: list[Hospital] = (),  # type: ignore[assignment]
    stations: list[EmergencyStation] = (),  # type: ignore[assignment]
    allocations: list[AllocationResult] = (),  # type: ignore[assignment]
    highlighted_routes: list[RouteResult] = (),  # type: ignore[assignment]
    show_roads: bool = True,
    show_blocked: bool = True,
    show_emergencies: bool = True,
    show_ambulances: bool = True,
    show_fire_brigades: bool = True,
    show_rescue_vehicles: bool = True,
    show_fire_stations: bool = True,
    show_hospitals: bool = True,
    show_routes: bool = True,
    theme_mode: str = "dark",
) -> folium.Map:
    """Build a multi-layer Folium map with clickable popups for Dhaka operations."""
    nodes = graph.get_all_nodes()
    center = (
        [sum(n.lat for n in nodes) / len(nodes), sum(n.lon for n in nodes) / len(nodes)]
        if nodes
        else [23.7561, 90.3872]
    )

    fmap = folium.Map(location=center, zoom_start=12, tiles="OpenStreetMap")

    # 1. Road Network (open / congested)
    if show_roads:
        fg_roads = folium.FeatureGroup(name="Road Network")
        for edge in graph.open_edges():
            u_n = graph.get_node(edge.u)
            v_n = graph.get_node(edge.v)
            color = "#eab308" if edge.road_status.value == "congested" else "#3b82f6"
            folium.PolyLine(
                locations=[[u_n.lat, u_n.lon], [v_n.lat, v_n.lon]],
                color=color,
                weight=2.5,
                opacity=0.65,
                popup=folium.Popup(
                    f"<b>{edge.edge_id}</b> ({edge.u} → {edge.v})<br>"
                    f"Class: {edge.road_class.value} | Len: {edge.length_km:.2f} km<br>"
                    f"Est Time: {edge.travel_time_minutes:.1f} min | Status: {edge.road_status.value}",
                    max_width=280,
                ),
            ).add_to(fg_roads)
        fg_roads.add_to(fmap)

    # 2. Blocked Roads
    if show_blocked:
        fg_blocked = folium.FeatureGroup(name="Blocked Roads")
        for edge in graph.blocked_edges():
            u_n = graph.get_node(edge.u)
            v_n = graph.get_node(edge.v)
            folium.PolyLine(
                locations=[[u_n.lat, u_n.lon], [v_n.lat, v_n.lon]],
                color="#ef4444",
                weight=4.5,
                dash_array="6, 6",
                popup=folium.Popup(
                    f"<b>BLOCKED: {edge.edge_id}</b> ({edge.u} → {edge.v})<br>"
                    f"Reason: {edge.blockage_reason or 'Blocked'}",
                    max_width=260,
                ),
            ).add_to(fg_blocked)
        fg_blocked.add_to(fmap)

    # 3. Stations (including Fire Stations & Depots)
    if show_fire_stations:
        fg_stations = folium.FeatureGroup(name="Emergency & Fire Stations")
        for stn in stations:
            icon_color = "red" if stn.station_type == StationType.FIRE_STATION else "darkblue"
            icon_name = "fire" if stn.station_type == StationType.FIRE_STATION else "home"
            folium.Marker(
                location=[stn.lat, stn.lon],
                popup=folium.Popup(
                    f"<b>{stn.name}</b><br>ID: {stn.station_id}<br>"
                    f"Type: {stn.station_type.value}<br>Zone: {stn.zone}<br>Capacity: {stn.capacity}",
                    max_width=260,
                ),
                tooltip=f"{stn.station_id} ({stn.station_type.value})",
                icon=folium.Icon(color=icon_color, icon=icon_name),
            ).add_to(fg_stations)
        fg_stations.add_to(fmap)

    # 4. Hospitals
    if show_hospitals:
        fg_hosps = folium.FeatureGroup(name="Hospitals")
        for hosp in hospitals:
            caps = ", ".join(sorted(c.value for c in hosp.supported_capabilities))
            folium.Marker(
                location=[hosp.lat, hosp.lon],
                popup=folium.Popup(
                    f"<b>{hosp.name}</b><br>ID: {hosp.hospital_id}<br>"
                    f"Beds: {hosp.available_beds}/{hosp.total_beds} | "
                    f"ICU: {hosp.available_icu_beds}/{hosp.total_icu_beds}<br>"
                    f"Capabilities: {caps}<br>Operational: {hosp.is_operational}",
                    max_width=280,
                ),
                tooltip=f"{hosp.hospital_id}: {hosp.available_beds} beds",
                icon=folium.Icon(color="green" if hosp.is_operational else "gray", icon="plus-sign"),
            ).add_to(fg_hosps)
        fg_hosps.add_to(fmap)

    # 5. Vehicles split by type (with spiral offset per node so markers never stack invisibly)
    fg_vehs = folium.FeatureGroup(name="Vehicles")
    veh_style = {
        VehicleType.AMBULANCE: ("#10b981", "Ambulance"),
        VehicleType.FIRE_BRIGADE: ("#ef4444", "Fire Brigade"),
        VehicleType.RESCUE_VEHICLE: ("#3b82f6", "Rescue Vehicle"),
    }
    veh_node_counts: dict[str, int] = {}
    for veh in vehicles:
        if veh.resource_type == VehicleType.AMBULANCE and not show_ambulances:
            continue
        if veh.resource_type == VehicleType.FIRE_BRIGADE and not show_fire_brigades:
            continue
        if veh.resource_type == VehicleType.RESCUE_VEHICLE and not show_rescue_vehicles:
            continue
        idx_at = veh_node_counts.get(veh.current_node, 0)
        veh_node_counts[veh.current_node] = idx_at + 1
        dlat, dlon = _spiral_offset(idx_at)
        color, label = veh_style[veh.resource_type]
        if veh.status.value == "failed":
            color = "#64748b"
        folium.CircleMarker(
            location=[veh.lat + dlat, veh.lon + dlon],
            radius=6,
            color=color,
            fill=True,
            fill_opacity=0.9,
            popup=folium.Popup(
                f"<b>{veh.resource_id}</b> ({label})<br>"
                f"Status: {veh.status.value}<br>Location: {veh.current_node}<br>"
                f"Assignment: {veh.current_assignment or 'None'}",
                max_width=240,
            ),
            tooltip=f"{veh.resource_id} ({veh.status.value})",
        ).add_to(fg_vehs)
    fg_vehs.add_to(fmap)

    # 6. Emergencies (with spiral offset per node for clickability)
    if show_emergencies:
        fg_emgs = folium.FeatureGroup(name="Emergencies")
        sev_colors = {
            "critical": "red",
            "high": "orange",
            "medium": "beige",
            "low": "blue",
        }
        emg_node_counts: dict[str, int] = {}
        for emg in emergencies:
            idx_at = emg_node_counts.get(emg.location_node, 0)
            emg_node_counts[emg.location_node] = idx_at + 1
            dlat, dlon = _spiral_offset(idx_at)
            folium.Marker(
                location=[emg.lat + dlat, emg.lon + dlon],
                popup=folium.Popup(
                    f"<b>{emg.emergency_id}</b> ({emg.emergency_type.value})<br>"
                    f"Severity: {emg.severity.value.upper()} | Status: {emg.status.value}<br>"
                    f"Affected: {emg.affected_people} | Deadline: {emg.deadline_min:.1f} min<br>"
                    f"Priority Score: {emg.priority_score:.3f}",
                    max_width=260,
                ),
                tooltip=f"{emg.emergency_id} ({emg.severity.value})",
                icon=folium.Icon(
                    color=sev_colors.get(emg.severity.value, "blue"),
                    icon="exclamation-sign",
                ),
            ).add_to(fg_emgs)
        fg_emgs.add_to(fmap)

    # 7. Selected Routes (from Allocations or Route Optimization)
    if show_routes:
        fg_routes = folium.FeatureGroup(name="Selected Routes")
        for rec in allocations:
            if len(rec.to_scene_path) >= 2:
                coords = [[graph.get_node(n).lat, graph.get_node(n).lon] for n in rec.to_scene_path]
                folium.PolyLine(
                    locations=coords,
                    color="#10b981",
                    weight=4.5,
                    opacity=0.9,
                    tooltip=f"Dispatch {rec.vehicle_id} → {rec.emergency_id} ({rec.arrival_time_min:.1f}m)",
                ).add_to(fg_routes)
            if len(rec.to_hospital_path) >= 2:
                h_coords = [[graph.get_node(n).lat, graph.get_node(n).lon] for n in rec.to_hospital_path]
                folium.PolyLine(
                    locations=h_coords,
                    color="#f97316",
                    weight=4.0,
                    opacity=0.85,
                    dash_array="4, 4",
                    tooltip=f"Hospital Transfer {rec.emergency_id} → {rec.hospital_id}",
                ).add_to(fg_routes)

        alg_colors = {
            "bfs": "#06b6d4",
            "ucs": "#10b981",
            "dijkstra": "#f97316",
            "astar": "#3b82f6",
        }
        for idx, route in enumerate(highlighted_routes):
            if route.found and len(route.path) >= 2:
                coords = [[graph.get_node(n).lat, graph.get_node(n).lon] for n in route.path]
                color = alg_colors.get(route.algorithm.lower(), "#3b82f6")
                folium.PolyLine(
                    locations=coords,
                    color=color,
                    weight=5.0,
                    opacity=0.95,
                    tooltip=(
                        f"{route.algorithm.upper()}: {route.total_distance_km:.2f} km, "
                        f"{route.total_time_min:.2f} min ({route.hop_count} hops)"
                    ),
                ).add_to(fg_routes)
                if idx == 0:
                    start_n = graph.get_node(route.start_node)
                    goal_n = graph.get_node(route.goal_node)
                    folium.Marker(
                        [start_n.lat, start_n.lon],
                        tooltip=f"Origin: {start_n.node_id}",
                        icon=folium.Icon(color="blue", icon="play"),
                    ).add_to(fg_routes)
                    folium.Marker(
                        [goal_n.lat, goal_n.lon],
                        tooltip=f"Destination: {goal_n.node_id}",
                        icon=folium.Icon(color="red", icon="flag"),
                    ).add_to(fg_routes)
        fg_routes.add_to(fmap)

    folium.LayerControl(collapsed=True).add_to(fmap)
    return fmap
