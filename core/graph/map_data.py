"""Folium-ready geographic map data preparation for Dhaka emergency visualization."""

from dataclasses import dataclass

from core.graph.dhaka_graph import DhakaRoadGraph
from core.models import EmergencyRequest, EmergencyStation, Hospital, Vehicle


@dataclass(frozen=True)
class MapDataBundle:
    """Structured map layers ready for Folium rendering and GeoJSON export."""

    center: tuple[float, float]
    bounds: tuple[tuple[float, float], tuple[float, float]]
    data_source: str
    disclaimer: str
    road_network: list[dict[str, object]]
    blocked_roads: list[dict[str, object]]
    emergency_locations: list[dict[str, object]]
    vehicle_locations: list[dict[str, object]]
    hospital_locations: list[dict[str, object]]
    station_locations: list[dict[str, object]]

    def to_geojson(self) -> dict[str, object]:
        """Export all road edges and point entities as a GeoJSON FeatureCollection."""
        features: list[dict[str, object]] = []

        for road in (*self.road_network, *self.blocked_roads):
            coords = road["coordinates"]
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[pt[1], pt[0]] for pt in coords],  # type: ignore[index]
                    },
                    "properties": {
                        "layer": "blocked_road" if road["is_blocked"] else "road_network",
                        "edge_id": road["edge_id"],
                        "road_class": road["road_class"],
                        "road_status": road["road_status"],
                        "length_km": road["length_km"],
                        "travel_time_min": road["travel_time_min"],
                        "one_way": road["one_way"],
                        "blockage_reason": road["blockage_reason"],
                    },
                }
            )

        point_layers = (
            ("emergency", self.emergency_locations),
            ("vehicle", self.vehicle_locations),
            ("hospital", self.hospital_locations),
            ("station", self.station_locations),
        )
        for layer_name, items in point_layers:
            for item in items:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [item["lon"], item["lat"]],
                        },
                        "properties": {"layer": layer_name, **item},
                    }
                )

        return {"type": "FeatureCollection", "features": features}


def prepare_folium_map_data(
    graph: DhakaRoadGraph,
    *,
    emergencies: list[EmergencyRequest] | tuple[EmergencyRequest, ...] = (),
    vehicles: list[Vehicle] | tuple[Vehicle, ...] = (),
    hospitals: list[Hospital] | tuple[Hospital, ...] = (),
    stations: list[EmergencyStation] | tuple[EmergencyStation, ...] = (),
) -> MapDataBundle:
    """Prepare structured geographic payloads for Folium map rendering."""
    nodes = graph.get_all_nodes()
    if nodes:
        lats = [n.lat for n in nodes]
        lons = [n.lon for n in nodes]
        center = (sum(lats) / len(lats), sum(lons) / len(lons))
        bounds = ((min(lats), min(lons)), (max(lats), max(lons)))
    else:
        center = (23.7561, 90.3872)
        bounds = ((23.70, 90.35), (23.87, 90.44))

    road_network: list[dict[str, object]] = []
    blocked_roads: list[dict[str, object]] = []

    for edge in graph.get_all_edges():
        u_node = graph.get_node(edge.u)
        v_node = graph.get_node(edge.v)
        record: dict[str, object] = {
            "edge_id": edge.edge_id,
            "u": edge.u,
            "v": edge.v,
            "coordinates": [[u_node.lat, u_node.lon], [v_node.lat, v_node.lon]],
            "length_km": edge.length_km,
            "travel_time_min": (
                None if edge.is_blocked or not edge.is_accessible else round(edge.travel_time_minutes, 2)
            ),
            "travel_cost": None if edge.is_blocked or not edge.is_accessible else round(edge.travel_cost, 2),
            "road_class": edge.road_class.value,
            "road_status": edge.road_status.value,
            "congestion_factor": edge.congestion_factor,
            "one_way": edge.one_way,
            "is_blocked": edge.is_blocked,
            "is_accessible": edge.is_accessible,
            "blockage_reason": edge.blockage_reason,
        }
        if edge.is_blocked or not edge.is_accessible:
            blocked_roads.append(record)
        else:
            road_network.append(record)

    emergency_locations = [
        {
            "emergency_id": e.emergency_id,
            "emergency_type": e.emergency_type.value,
            "severity": e.severity.value,
            "status": e.status.value,
            "location_node": e.location_node,
            "lat": e.lat,
            "lon": e.lon,
            "affected_people": e.affected_people,
            "deadline_min": e.deadline_min,
        }
        for e in emergencies
    ]

    vehicle_locations = [
        {
            "resource_id": v.resource_id,
            "resource_type": v.resource_type.value,
            "status": v.status.value,
            "current_node": v.current_node,
            "lat": v.lat,
            "lon": v.lon,
            "capacity": v.capacity,
            "current_assignment": v.current_assignment,
        }
        for v in vehicles
    ]

    hospital_locations = [
        {
            "hospital_id": h.hospital_id,
            "name": h.name,
            "zone": h.zone,
            "node_id": h.node_id,
            "lat": h.lat,
            "lon": h.lon,
            "available_beds": h.available_beds,
            "total_beds": h.total_beds,
            "available_icu_beds": h.available_icu_beds,
            "total_icu_beds": h.total_icu_beds,
            "supported_capabilities": sorted(c.value for c in h.supported_capabilities),
            "is_operational": h.is_operational,
        }
        for h in hospitals
    ]

    station_locations = [
        {
            "station_id": s.station_id,
            "name": s.name,
            "station_type": s.station_type.value,
            "zone": s.zone,
            "node_id": s.node_id,
            "lat": s.lat,
            "lon": s.lon,
            "capacity": s.capacity,
        }
        for s in stations
    ]

    return MapDataBundle(
        center=center,
        bounds=bounds,
        data_source=graph.data_source,
        disclaimer=graph.disclaimer,
        road_network=road_network,
        blocked_roads=blocked_roads,
        emergency_locations=emergency_locations,
        vehicle_locations=vehicle_locations,
        hospital_locations=hospital_locations,
        station_locations=station_locations,
    )


def build_folium_map(map_data: MapDataBundle):
    """Build an interactive Folium Map from a MapDataBundle."""
    import folium

    fmap = folium.Map(location=list(map_data.center), zoom_start=12, tiles="OpenStreetMap")

    road_group = folium.FeatureGroup(name="Road Network")
    for road in map_data.road_network:
        color = "#d97706" if road["road_status"] == "congested" else "#2563eb"
        folium.PolyLine(
            locations=road["coordinates"],
            color=color,
            weight=3,
            opacity=0.7,
            tooltip=f"{road['edge_id']} ({road['road_class']}, {road['travel_time_min']} min)",
        ).add_to(road_group)
    road_group.add_to(fmap)

    blocked_group = folium.FeatureGroup(name="Blocked Roads")
    for road in map_data.blocked_roads:
        folium.PolyLine(
            locations=road["coordinates"],
            color="#dc2626",
            weight=4,
            dash_array="6, 6",
            tooltip=f"BLOCKED {road['edge_id']}: {road['blockage_reason']}",
        ).add_to(blocked_group)
    blocked_group.add_to(fmap)

    station_group = folium.FeatureGroup(name="Emergency Stations")
    for stn in map_data.station_locations:
        folium.Marker(
            location=[stn["lat"], stn["lon"]],
            popup=f"{stn['name']} ({stn['station_type']})",
            icon=folium.Icon(color="cadetblue", icon="home"),
        ).add_to(station_group)
    station_group.add_to(fmap)

    hospital_group = folium.FeatureGroup(name="Hospitals")
    for hosp in map_data.hospital_locations:
        folium.Marker(
            location=[hosp["lat"], hosp["lon"]],
            popup=(
                f"{hosp['name']} | Beds: {hosp['available_beds']}/{hosp['total_beds']} "
                f"| ICU: {hosp['available_icu_beds']}/{hosp['total_icu_beds']}"
            ),
            icon=folium.Icon(color="green", icon="plus-sign"),
        ).add_to(hospital_group)
    hospital_group.add_to(fmap)

    vehicle_group = folium.FeatureGroup(name="Vehicles")
    for veh in map_data.vehicle_locations:
        folium.CircleMarker(
            location=[veh["lat"], veh["lon"]],
            radius=5,
            color="#0284c7",
            fill=True,
            popup=f"{veh['resource_id']} ({veh['resource_type']}, {veh['status']})",
        ).add_to(vehicle_group)
    vehicle_group.add_to(fmap)

    emergency_group = folium.FeatureGroup(name="Emergencies")
    sev_colors = {"critical": "red", "high": "orange", "medium": "beige", "low": "blue"}
    for emg in map_data.emergency_locations:
        folium.Marker(
            location=[emg["lat"], emg["lon"]],
            popup=f"{emg['emergency_id']} | {emg['emergency_type']} ({emg['severity']})",
            icon=folium.Icon(color=sev_colors.get(str(emg["severity"]), "red"), icon="exclamation-sign"),
        ).add_to(emergency_group)
    emergency_group.add_to(fmap)

    folium.LayerControl().add_to(fmap)
    return fmap
