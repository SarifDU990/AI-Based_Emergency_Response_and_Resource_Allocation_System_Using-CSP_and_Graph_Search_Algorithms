"""Unit tests for DhakaRoadGraph, OSMnx conversion/fallback, and Folium map data."""

import math

import folium
import networkx as nx
import pytest

from core.data import ScenarioGenerator
from core.graph import (
    DhakaRoadGraph,
    OsmnxStudyAreaConfig,
    build_folium_map,
    convert_osmnx_multidigraph,
    load_dhaka_study_area_graph,
    prepare_folium_map_data,
)
from core.models import (
    NodeType,
    RoadClass,
    RoadEdge,
    RoadNode,
    RoadStatus,
    VehicleType,
)
from utils.exceptions import GraphSearchError, ValidationError
from utils.seed_manager import SeedManager


def _build_sample_nodes() -> list[RoadNode]:
    return [
        RoadNode("A", "Node A", "Dhaka", 23.750, 90.380, NodeType.AMBULANCE_DEPOT),
        RoadNode("B", "Node B", "Dhaka", 23.755, 90.390, NodeType.INTERSECTION),
        RoadNode("C", "Node C", "Dhaka", 23.760, 90.400, NodeType.HOSPITAL),
        RoadNode("D", "Node D", "Dhaka", 23.770, 90.410, NodeType.INTERSECTION),
    ]


def test_connected_and_disconnected_graphs() -> None:
    graph = DhakaRoadGraph()
    for node in _build_sample_nodes():
        graph.add_node(node)

    # Connect A <-> B <-> C, leaving D disconnected
    graph.add_undirected_edge(RoadEdge("E_AB", "A", "B", 1.5, RoadClass.ARTERIAL, 30.0))
    graph.add_undirected_edge(RoadEdge("E_BC", "B", "C", 2.0, RoadClass.ARTERIAL, 40.0))

    assert graph.node_count == 4
    assert graph.edge_count == 4
    assert set(graph.neighbors("B")) == {"A", "C"}
    assert graph.neighbors("D") == []
    assert graph.isolated_nodes() == ["D"]

    # Connect C -> D to eliminate isolated node
    graph.add_directed_edge(RoadEdge("E_CD", "C", "D", 1.2, RoadClass.LOCAL, 20.0, one_way=True))
    assert graph.isolated_nodes() == []


def test_one_way_roads_and_undirected_guard() -> None:
    graph = DhakaRoadGraph()
    for node in _build_sample_nodes()[:2]:
        graph.add_node(node)

    one_way_edge = RoadEdge("E_ONEWAY", "A", "B", 1.0, RoadClass.LOCAL, 20.0, one_way=True)
    graph.add_road_edge(one_way_edge, bidirectional=False)

    assert graph.has_edge("A", "B")
    assert not graph.has_edge("B", "A")
    assert graph.neighbors("A") == ["B"]
    assert graph.neighbors("B") == []

    with pytest.raises(ValidationError, match="one_way=True"):
        graph.add_undirected_edge(
            RoadEdge("E_BAD", "B", "A", 1.0, RoadClass.LOCAL, 20.0, one_way=True)
        )


def test_road_blockage_reopening_and_accessibility() -> None:
    graph = DhakaRoadGraph()
    for node in _build_sample_nodes()[:3]:
        graph.add_node(node)

    graph.add_undirected_edge(RoadEdge("E_AB", "A", "B", 2.0, RoadClass.ARTERIAL, 30.0))
    graph.add_directed_edge(
        RoadEdge(
            "E_BC_NARROW",
            "B",
            "C",
            1.0,
            RoadClass.LOCAL,
            20.0,
            accessible_vehicle_types=frozenset({VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE}),
        )
    )

    # Verify vehicle-specific accessibility
    assert graph.neighbors("B", vehicle_type=VehicleType.AMBULANCE) == ["A", "C"]
    assert graph.neighbors("B", vehicle_type=VehicleType.FIRE_BRIGADE) == ["A"]
    assert math.isinf(graph.get_edge_weight("B", "C", vehicle_type=VehicleType.FIRE_BRIGADE))

    # Block road both directions
    blocked_count = graph.block_road("A", "B", reason="Waterlogging", both_directions=True)
    assert blocked_count == 2
    assert graph.get_edge("A", "B").road_status == RoadStatus.BLOCKED
    assert math.isinf(graph.get_edge_weight("A", "B", metric="time"))
    assert math.isinf(graph.get_edge_weight("A", "B", metric="cost"))
    assert graph.neighbors("A") == []
    assert len(graph.blocked_edges()) == 2

    # Reopen road both directions
    reopened_count = graph.reopen_road("A", "B", both_directions=True)
    assert reopened_count == 2
    assert graph.get_edge("A", "B").road_status == RoadStatus.OPEN
    assert math.isfinite(graph.get_edge_weight("A", "B", metric="time"))
    assert graph.neighbors("A") == ["B"]
    assert graph.blocked_edges() == []


def test_invalid_coordinates_and_missing_edge_attributes() -> None:
    with pytest.raises(ValidationError):
        RoadNode("BAD_LAT", "Bad", "Dhaka", -91.0, 90.4)

    with pytest.raises(ValidationError):
        RoadNode("BAD_LON", "Bad", "Dhaka", 23.75, 181.0)

    graph = DhakaRoadGraph()
    for node in _build_sample_nodes()[:2]:
        graph.add_node(node)

    with pytest.raises(ValidationError, match="Missing required edge attributes"):
        graph.add_edge_from_attributes({"edge_id": "E1", "u": "A", "v": "B"})

    with pytest.raises(ValidationError, match="Invalid road_class"):
        graph.add_edge_from_attributes(
            {
                "edge_id": "E1",
                "u": "A",
                "v": "B",
                "length_km": 1.0,
                "road_class": "expressway_invalid",
                "base_speed_kmh": 30.0,
            }
        )

    with pytest.raises(GraphSearchError):
        graph.get_edge("A", "Z")


def test_osmnx_multidigraph_conversion_and_validation() -> None:
    osm = nx.MultiDiGraph()
    osm.add_node(101, x=90.3872, y=23.7561, name="Farmgate")
    osm.add_node(102, x=90.3958, y=23.7389, name="Shahbagh")
    osm.add_edge(101, 102, length=2100.0, highway="primary", maxspeed="40", oneway=True)

    converted = convert_osmnx_multidigraph(osm)
    assert converted.node_count == 2
    assert converted.edge_count == 1
    assert converted.has_edge("OSM_101", "OSM_102")
    assert not converted.has_edge("OSM_102", "OSM_101")
    edge = converted.get_edge("OSM_101", "OSM_102")
    assert edge.one_way is True
    assert math.isclose(edge.length_km, 2.1, rel_tol=1e-3)

    # Missing edge length attribute
    bad_osm_edge = nx.MultiDiGraph()
    bad_osm_edge.add_node(1, x=90.38, y=23.75)
    bad_osm_edge.add_node(2, x=90.39, y=23.76)
    bad_osm_edge.add_edge(1, 2, highway="residential")
    with pytest.raises(ValidationError, match="missing required 'length'"):
        convert_osmnx_multidigraph(bad_osm_edge)

    # Missing node coordinates
    bad_osm_node = nx.MultiDiGraph()
    bad_osm_node.add_node(1, name="NoCoords")
    with pytest.raises(ValidationError, match="missing required 'x'/'y'"):
        convert_osmnx_multidigraph(bad_osm_node)


def test_offline_synthetic_fallback_and_dataset_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    # Force OSMnx failure to verify clean offline fallback
    import osmnx as ox

    def _fail_osmnx(*args, **kwargs):
        raise RuntimeError("Simulated offline environment")

    monkeypatch.setattr(ox, "graph_from_point", _fail_osmnx)

    graph, source = load_dhaka_study_area_graph(
        OsmnxStudyAreaConfig(cache_path=None),
        prefer_osmnx=True,
        fallback_seed=42,
    )
    assert source == "SYNTHETIC_FALLBACK"
    assert graph.node_count == 28
    assert graph.edge_count == 83

    nearest = graph.find_nearest_node(23.7560, 90.3870)
    assert nearest.node_id == "N_FARMGATE"


def test_folium_map_data_and_map_construction() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=20)
    graph = DhakaRoadGraph.from_dataset(dataset)

    # Block one road edge and verify separation in MapDataBundle
    first_edge = dataset.edges[0]
    graph.block_road(first_edge.u, first_edge.v, reason="Metro construction")

    map_data = prepare_folium_map_data(
        graph,
        emergencies=dataset.emergencies,
        vehicles=dataset.vehicles,
        hospitals=dataset.hospitals,
        stations=dataset.stations,
    )
    assert len(map_data.blocked_roads) == 1
    assert len(map_data.road_network) == graph.edge_count - 1
    assert len(map_data.emergency_locations) == 20
    assert len(map_data.vehicle_locations) == 30
    assert len(map_data.hospital_locations) == 8
    assert len(map_data.station_locations) == 6

    geojson = map_data.to_geojson()
    assert geojson["type"] == "FeatureCollection"
    expected_features = graph.edge_count + 20 + 30 + 8 + 6
    assert len(geojson["features"]) == expected_features  # type: ignore[arg-type]

    fmap = build_folium_map(map_data)
    assert isinstance(fmap, folium.Map)
