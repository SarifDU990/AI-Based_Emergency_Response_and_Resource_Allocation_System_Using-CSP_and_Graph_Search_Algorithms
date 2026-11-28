"""Unit tests for manual BFS, UCS, Dijkstra, A*, edge conditions, and overlays."""

import math

import pytest

from core.data import ScenarioGenerator
from core.graph import (
    DhakaRoadGraph,
    FoliumRouteOverlay,
    GraphTravelOracle,
    astar,
    bfs,
    compare_graph_search_algorithms,
    dijkstra,
    dijkstra_all_targets,
    route_to_folium_overlay,
    ucs,
    zero_heuristic,
)
from core.models import RoadClass, RoadEdge, RoadNode
from utils.exceptions import GraphSearchError
from utils.seed_manager import SeedManager


def _build_verified_comparison_graph() -> DhakaRoadGraph:
    """Construct a small manually verified graph separating hop-count, distance, and time.

    Topology (approximate coordinates in central Dhaka):
      S -> G direct (1 hop): 3.0 km, local speed 15 km/h, congestion 1.5 (eff=10 km/h) -> 18.0 min
      S -> A -> G (2 hops): S->A (1.2 km) + A->G (1.2 km) = 2.4 km total, speed 24 km/h -> 6.0 min
      S -> H1 -> H2 -> G (3 hops): total 4.5 km, highway 90 km/h -> 3.0 min (FASTEST, NOT SHORTEST!)

    Verified optima from S to G:
      - BFS (min hops):        (S, G)             -> 1 hop, 3.0 km, 18.0 min
      - Distance optimal:      (S, A, G)          -> 2 hops, 2.4 km, 6.0 min
      - Time optimal:          (S, H1, H2, G)     -> 3 hops, 4.5 km, 3.0 min
    """
    g = DhakaRoadGraph()
    nodes = [
        RoadNode("S", "Start", "Dhaka", 23.740, 90.380),
        RoadNode("A", "MidShort", "Dhaka", 23.750, 90.390),
        RoadNode("H1", "Hwy1", "Dhaka", 23.735, 90.395),
        RoadNode("H2", "Hwy2", "Dhaka", 23.745, 90.410),
        RoadNode("G", "Goal", "Dhaka", 23.760, 90.405),
        RoadNode("ISO", "Disconnected", "Dhaka", 23.780, 90.420),
    ]
    for n in nodes:
        g.add_node(n)

    # Direct slow congested road (1 hop)
    g.add_directed_edge(
        RoadEdge("E_SG", "S", "G", length_km=3.0, road_class=RoadClass.LOCAL, base_speed_kmh=15.0, congestion_factor=1.5, one_way=True)
    )
    # 2-hop shortest-distance path
    g.add_directed_edge(RoadEdge("E_SA", "S", "A", length_km=1.2, road_class=RoadClass.ARTERIAL, base_speed_kmh=24.0))
    g.add_directed_edge(RoadEdge("E_AG", "A", "G", length_km=1.2, road_class=RoadClass.ARTERIAL, base_speed_kmh=24.0))
    # 3-hop fastest highway path
    g.add_directed_edge(RoadEdge("E_SH1", "S", "H1", length_km=1.5, road_class=RoadClass.HIGHWAY, base_speed_kmh=90.0))
    g.add_directed_edge(RoadEdge("E_H1H2", "H1", "H2", length_km=1.5, road_class=RoadClass.HIGHWAY, base_speed_kmh=90.0))
    g.add_directed_edge(RoadEdge("E_H2G", "H2", "G", length_km=1.5, road_class=RoadClass.HIGHWAY, base_speed_kmh=90.0))
    return g


def test_bfs_vs_weighted_optimality_and_distance_vs_time_divergence() -> None:
    g = _build_verified_comparison_graph()

    # 1. BFS optimizes hop count (1 hop direct S -> G), NOT time or distance!
    bfs_res = bfs(g, "S", "G", metric="time")
    assert bfs_res.found
    assert bfs_res.path == ("S", "G")
    assert bfs_res.hop_count == 1
    assert math.isclose(bfs_res.total_time_min, 18.0)

    # 2. Time objective: UCS, Dijkstra, and A* all find fastest 3.0 min highway route
    time_results = [
        ucs(g, "S", "G", metric="time"),
        dijkstra(g, "S", "G", metric="time"),
        astar(g, "S", "G", metric="time"),
    ]
    for r in time_results:
        assert r.found
        assert r.path == ("S", "H1", "H2", "G")
        assert math.isclose(r.total_time_min, 3.0, rel_tol=1e-5)
        assert math.isclose(r.total_cost, 3.0, rel_tol=1e-5)

    # 3. Distance objective: UCS, Dijkstra, and A* all find shortest 2.4 km arterial route
    dist_results = [
        ucs(g, "S", "G", metric="distance"),
        dijkstra(g, "S", "G", metric="distance"),
        astar(g, "S", "G", metric="distance"),
    ]
    for r in dist_results:
        assert r.found
        assert r.path == ("S", "A", "G")
        assert math.isclose(r.total_distance_km, 2.4, rel_tol=1e-5)
        assert math.isclose(r.total_cost, 2.4, rel_tol=1e-5)


def test_blocked_roads_reopening_one_way_and_disconnected_destinations() -> None:
    g = _build_verified_comparison_graph()

    # One-way check: S -> G works, G -> S is unreachable
    rev = astar(g, "G", "S", metric="time")
    assert not rev.found
    assert rev.path == ()
    assert math.isinf(rev.total_cost)

    # Disconnected node check
    iso_res = dijkstra(g, "S", "ISO", metric="time")
    assert not iso_res.found
    assert iso_res.path == ()

    # Block fastest highway edge H1 -> H2: algorithms must reroute via S -> A -> G (6.0 min)
    g.block_road("H1", "H2", reason="Accident")
    for alg_fn in (ucs, dijkstra, astar):
        rerouted = alg_fn(g, "S", "G", metric="time")
        assert rerouted.found
        assert rerouted.path == ("S", "A", "G")
        assert math.isclose(rerouted.total_time_min, 6.0, rel_tol=1e-5)

    # Reopen highway edge -> fastest path returns to 3.0 min
    g.reopen_road("H1", "H2")
    reopened = astar(g, "S", "G", metric="time")
    assert reopened.path == ("S", "H1", "H2", "G")
    assert math.isclose(reopened.total_time_min, 3.0, rel_tol=1e-5)

    # Unknown endpoint raises GraphSearchError
    with pytest.raises(GraphSearchError):
        bfs(g, "S", "UNKNOWN")


def test_equal_cost_and_zero_cost_edges() -> None:
    g = DhakaRoadGraph()
    for nid, lat, lon in (
        ("N0", 23.74, 90.38),
        ("N1", 23.75, 90.39),
        ("N2", 23.74, 90.40),
        ("N3", 23.76, 90.40),
    ):
        g.add_node(RoadNode(nid, nid, "Dhaka", lat, lon))

    # Two equal-cost routes N0->N1->N3 and N0->N2->N3, plus a zero-cost shortcut edge N0->N3
    g.add_directed_edge(RoadEdge("E01", "N0", "N1", 1.5, RoadClass.ARTERIAL, 30.0, base_travel_cost=10.0))
    g.add_directed_edge(RoadEdge("E13", "N1", "N3", 1.5, RoadClass.ARTERIAL, 30.0, base_travel_cost=10.0))
    g.add_directed_edge(RoadEdge("E02", "N0", "N2", 1.5, RoadClass.ARTERIAL, 30.0, base_travel_cost=10.0))
    g.add_directed_edge(RoadEdge("E23", "N2", "N3", 1.5, RoadClass.ARTERIAL, 30.0, base_travel_cost=10.0))

    for alg_fn in (ucs, dijkstra, astar):
        eq_res = alg_fn(g, "N0", "N3", metric="cost")
        assert eq_res.found
        assert math.isclose(eq_res.total_cost, 20.0)

    # Add zero-cost edge N1 -> N2 (total cost N0->N1->N2->N3 = 10 + 0 + 10 = 20, or zero direct N0->N3)
    g.add_directed_edge(RoadEdge("E03_FREE", "N0", "N3", 3.5, RoadClass.LOCAL, 20.0, base_travel_cost=0.0))
    for alg_fn in (ucs, dijkstra, astar):
        zero_res = alg_fn(g, "N0", "N3", metric="cost")
        assert zero_res.found
        assert zero_res.path == ("N0", "N3")
        assert math.isclose(zero_res.total_cost, 0.0)


def test_astar_admissible_vs_inadmissible_and_dhaka_optimality_equivalence() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=10)
    graph = DhakaRoadGraph.from_dataset(dataset)

    # Compare all 4 algorithms across multiple node pairs & all 3 weighted objectives
    pairs = [("N_UTTARA", "N_MOTIJHEEL"), ("N_MIRPUR12", "N_JATRABARI"), ("N_DHANMONDI", "N_GULSHAN2")]
    for start, goal in pairs:
        for metric in ("time", "distance", "cost"):
            results = compare_graph_search_algorithms(graph, start, goal, metric=metric)  # type: ignore[arg-type]
            _bfs_r, ucs_r, dijk_r, astar_r = results
            assert ucs_r.found and dijk_r.found and astar_r.found
            assert math.isclose(ucs_r.total_cost, dijk_r.total_cost, rel_tol=1e-6)
            assert math.isclose(astar_r.total_cost, dijk_r.total_cost, rel_tol=1e-6)
            # Admissible informed A* should expand <= uninformed zero-heuristic A*
            astar_zero = astar(graph, start, goal, metric=metric, heuristic_fn=zero_heuristic)  # type: ignore[arg-type]
            assert astar_r.nodes_expanded <= astar_zero.nodes_expanded

    # Single-source all-targets Dijkstra check
    dist_map, _parents, expanded = dijkstra_all_targets(graph, "N_FARMGATE", metric="time")
    assert expanded == graph.node_count
    assert math.isclose(dist_map["N_FARMGATE"], 0.0)
    direct = dijkstra(graph, "N_FARMGATE", "N_JATRABARI", metric="time")
    assert math.isclose(dist_map["N_JATRABARI"], direct.total_time_min, rel_tol=1e-6)

    # Intentionally inadmissible heuristic can inflate wrong branch and miss true optimum
    g = _build_verified_comparison_graph()
    inadmissible_h = lambda _g, nid, _goal: 100.0 if nid == "H1" else 0.0
    suboptimal = astar(g, "S", "G", metric="time", heuristic_fn=inadmissible_h)
    optimal = astar(g, "S", "G", metric="time")
    assert suboptimal.total_time_min > optimal.total_time_min


def test_folium_overlay_and_graph_travel_oracle_cache_invalidation() -> None:
    dataset = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=5)
    graph = DhakaRoadGraph.from_dataset(dataset)

    route = astar(graph, "N_MOHAKHALI", "N_SHAHBAGH", metric="time")
    overlay = route_to_folium_overlay(graph, route, metric="time")
    assert isinstance(overlay, FoliumRouteOverlay)
    assert overlay.found
    assert len(overlay.coordinates) == len(route.path)

    oracle = GraphTravelOracle(graph, algorithm="astar", metric="time", enable_cache=True)
    info1 = oracle.query_route("N_FARMGATE", "N_SHAHBAGH")
    assert info1.reachable

    # Block direct Farmgate -> Shahbagh edge and clear cache -> reroutes via alternate path
    graph.block_road("N_FARMGATE", "N_SHAHBAGH", reason="Protest")
    oracle.clear_cache()
    info2 = oracle.query_route("N_FARMGATE", "N_SHAHBAGH")
    assert info2.reachable
    assert info2.path != info1.path
    assert info2.travel_time_min > info1.travel_time_min
