"""From-scratch Graph Search Engine: BFS, UCS, Dijkstra, and A* Search.

IMPLEMENTATION INTEGRITY:
All traversal, priority-queue expansion, relaxation, and path reconstruction
algorithms are written manually in Python. NetworkX built-in search/shortest-path
functions are NEVER called.
"""

from collections import deque
from dataclasses import dataclass
import heapq
import time
from typing import Callable, Literal

from core.csp.builder import RouteTravelInfo
from core.graph.dhaka_graph import DhakaRoadGraph, EdgeMetric
from core.models import RouteResult, VehicleType
from utils.exceptions import GraphSearchError
from utils.geo import haversine_km

HeuristicFn = Callable[[DhakaRoadGraph, str, str], float]
SearchAlgorithmName = Literal["bfs", "ucs", "dijkstra", "astar"]


@dataclass(frozen=True)
class FoliumRouteOverlay:
    """Visualization-ready path payload for Folium PolyLine rendering."""

    algorithm: str
    metric: str
    found: bool
    node_path: tuple[str, ...]
    coordinates: tuple[tuple[float, float], ...]
    total_cost: float
    total_distance_km: float
    total_time_min: float
    hop_count: int
    nodes_expanded: int
    runtime_ms: float


def _validate_endpoints(graph: DhakaRoadGraph, start_node: str, goal_node: str) -> None:
    if not graph.has_node(start_node):
        raise GraphSearchError(f"Start node {start_node!r} does not exist in graph.")
    if not graph.has_node(goal_node):
        raise GraphSearchError(f"Goal node {goal_node!r} does not exist in graph.")


def _reconstruct_path(parent: dict[str, str | None], start: str, goal: str) -> tuple[str, ...]:
    path: list[str] = []
    curr: str | None = goal
    while curr is not None:
        path.append(curr)
        if curr == start:
            break
        curr = parent.get(curr)
    path.reverse()
    return tuple(path)


def _compute_path_metrics(
    graph: DhakaRoadGraph,
    path: tuple[str, ...],
    *,
    metric: EdgeMetric,
    vehicle_type: VehicleType | None,
) -> tuple[float, float, float]:
    """Compute exact (selected_cost, total_distance_km, total_time_min) along a path."""
    if len(path) <= 1:
        return 0.0, 0.0, 0.0
    total_cost = 0.0
    total_dist = 0.0
    total_time = 0.0
    for i in range(len(path) - 1):
        u, v = path[i], path[i + 1]
        edge = graph.get_edge(u, v)
        total_dist += edge.length_km
        total_time += edge.travel_time_minutes
        total_cost += graph.get_edge_weight(u, v, metric=metric, vehicle_type=vehicle_type)
    return round(total_cost, 6), round(total_dist, 6), round(total_time, 6)


def _unfound_result(
    algorithm: str,
    start_node: str,
    goal_node: str,
    nodes_expanded: int,
    start_perf: float,
) -> RouteResult:
    return RouteResult(
        algorithm=algorithm,
        start_node=start_node,
        goal_node=goal_node,
        found=False,
        path=(),
        total_cost=float("inf"),
        total_distance_km=float("inf"),
        total_time_min=float("inf"),
        hop_count=0,
        nodes_expanded=nodes_expanded,
        runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
    )


def _validate_non_negative_weight(weight: float, u: str, v: str) -> None:
    if weight < 0.0:
        raise GraphSearchError(
            f"Negative edge weight ({weight}) on ({u} -> {v}) is unsupported by UCS/Dijkstra/A*."
        )


# ==============================================================================
# 1. BREADTH-FIRST SEARCH (BFS) - Optimizes unweighted hop count
# ==============================================================================

def bfs(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> RouteResult:
    """Find shortest unweighted path (minimum edge hops) using a manual FIFO queue."""
    _validate_endpoints(graph, start_node, goal_node)
    start_perf = time.perf_counter()

    if start_node == goal_node:
        return RouteResult(
            algorithm="bfs",
            start_node=start_node,
            goal_node=goal_node,
            found=True,
            path=(start_node,),
            total_cost=0.0,
            total_distance_km=0.0,
            total_time_min=0.0,
            hop_count=0,
            nodes_expanded=1,
            runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
        )

    queue: deque[str] = deque([start_node])
    visited: set[str] = {start_node}
    parent: dict[str, str | None] = {start_node: None}
    nodes_expanded = 0

    while queue:
        current = queue.popleft()
        nodes_expanded += 1

        if current == goal_node:
            path = _reconstruct_path(parent, start_node, goal_node)
            sel_cost, dist_km, time_min = _compute_path_metrics(
                graph, path, metric=metric, vehicle_type=vehicle_type
            )
            return RouteResult(
                algorithm="bfs",
                start_node=start_node,
                goal_node=goal_node,
                found=True,
                path=path,
                total_cost=sel_cost,
                total_distance_km=dist_km,
                total_time_min=time_min,
                hop_count=len(path) - 1,
                nodes_expanded=nodes_expanded,
                runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
            )

        for neighbor in graph.neighbors(current, accessible_only=True, vehicle_type=vehicle_type):
            if neighbor not in visited:
                visited.add(neighbor)
                parent[neighbor] = current
                queue.append(neighbor)

    return _unfound_result("bfs", start_node, goal_node, nodes_expanded, start_perf)


# ==============================================================================
# 2. UNIFORM COST SEARCH (UCS) - Lowest-cost path via best-first expansion
# ==============================================================================

def ucs(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> RouteResult:
    """Find minimum-cost path using manual Uniform Cost Search priority queue."""
    _validate_endpoints(graph, start_node, goal_node)
    start_perf = time.perf_counter()

    tie_counter = 0
    # Heap items: (accumulated_cost, tie_counter, node_id)
    frontier: list[tuple[float, int, str]] = [(0.0, tie_counter, start_node)]
    best_cost: dict[str, float] = {start_node: 0.0}
    parent: dict[str, str | None] = {start_node: None}
    explored: set[str] = set()
    nodes_expanded = 0

    while frontier:
        current_cost, _, current = heapq.heappop(frontier)
        if current in explored or current_cost > best_cost.get(current, float("inf")):
            continue

        explored.add(current)
        nodes_expanded += 1

        if current == goal_node:
            path = _reconstruct_path(parent, start_node, goal_node)
            sel_cost, dist_km, time_min = _compute_path_metrics(
                graph, path, metric=metric, vehicle_type=vehicle_type
            )
            return RouteResult(
                algorithm="ucs",
                start_node=start_node,
                goal_node=goal_node,
                found=True,
                path=path,
                total_cost=sel_cost,
                total_distance_km=dist_km,
                total_time_min=time_min,
                hop_count=len(path) - 1,
                nodes_expanded=nodes_expanded,
                runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
            )

        for edge in graph.outgoing_edges(current, accessible_only=True, vehicle_type=vehicle_type):
            weight = graph.get_edge_weight(
                edge.u, edge.v, metric=metric, vehicle_type=vehicle_type
            )
            _validate_non_negative_weight(weight, edge.u, edge.v)
            new_cost = current_cost + weight
            if new_cost < best_cost.get(edge.v, float("inf")):
                best_cost[edge.v] = new_cost
                parent[edge.v] = current
                tie_counter += 1
                heapq.heappush(frontier, (new_cost, tie_counter, edge.v))

    return _unfound_result("ucs", start_node, goal_node, nodes_expanded, start_perf)


# ==============================================================================
# 3. DIJKSTRA'S ALGORITHM - Independent SSSP & single-pair shortest paths
# ==============================================================================

def dijkstra_all_targets(
    graph: DhakaRoadGraph,
    start_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> tuple[dict[str, float], dict[str, str | None], int]:
    """Compute shortest-path distances and predecessor tree from start_node manually."""
    if not graph.has_node(start_node):
        raise GraphSearchError(f"Start node {start_node!r} does not exist in graph.")

    dist: dict[str, float] = {n.node_id: float("inf") for n in graph.get_all_nodes()}
    parent: dict[str, str | None] = {n.node_id: None for n in graph.get_all_nodes()}
    dist[start_node] = 0.0

    tie_counter = 0
    pq: list[tuple[float, int, str]] = [(0.0, tie_counter, start_node)]
    nodes_expanded = 0

    while pq:
        d_u, _, u = heapq.heappop(pq)
        # Skip stale priority queue entry when a shorter path to u was already settled
        if d_u > dist[u]:
            continue

        nodes_expanded += 1
        for edge in graph.outgoing_edges(u, accessible_only=True, vehicle_type=vehicle_type):
            weight = graph.get_edge_weight(
                edge.u, edge.v, metric=metric, vehicle_type=vehicle_type
            )
            _validate_non_negative_weight(weight, edge.u, edge.v)
            alt = d_u + weight
            if alt < dist[edge.v]:
                dist[edge.v] = alt
                parent[edge.v] = u
                tie_counter += 1
                heapq.heappush(pq, (alt, tie_counter, edge.v))

    return dist, parent, nodes_expanded


def dijkstra(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> RouteResult:
    """Find optimal non-negative weighted path using manual Dijkstra's Algorithm."""
    _validate_endpoints(graph, start_node, goal_node)
    start_perf = time.perf_counter()

    dist: dict[str, float] = {n.node_id: float("inf") for n in graph.get_all_nodes()}
    parent: dict[str, str | None] = {n.node_id: None for n in graph.get_all_nodes()}
    dist[start_node] = 0.0

    tie_counter = 0
    pq: list[tuple[float, int, str]] = [(0.0, tie_counter, start_node)]
    nodes_expanded = 0

    while pq:
        d_u, _, u = heapq.heappop(pq)
        if d_u > dist[u]:
            continue

        nodes_expanded += 1
        if u == goal_node:
            path = _reconstruct_path(parent, start_node, goal_node)
            sel_cost, dist_km, time_min = _compute_path_metrics(
                graph, path, metric=metric, vehicle_type=vehicle_type
            )
            return RouteResult(
                algorithm="dijkstra",
                start_node=start_node,
                goal_node=goal_node,
                found=True,
                path=path,
                total_cost=sel_cost,
                total_distance_km=dist_km,
                total_time_min=time_min,
                hop_count=len(path) - 1,
                nodes_expanded=nodes_expanded,
                runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
            )

        for edge in graph.outgoing_edges(u, accessible_only=True, vehicle_type=vehicle_type):
            weight = graph.get_edge_weight(
                edge.u, edge.v, metric=metric, vehicle_type=vehicle_type
            )
            _validate_non_negative_weight(weight, edge.u, edge.v)
            alt = d_u + weight
            if alt < dist[edge.v]:
                dist[edge.v] = alt
                parent[edge.v] = u
                tie_counter += 1
                heapq.heappush(pq, (alt, tie_counter, edge.v))

    return _unfound_result("dijkstra", start_node, goal_node, nodes_expanded, start_perf)


# ==============================================================================
# 4. A* SEARCH - Admissible & consistent geographic lower-bound heuristics
# ==============================================================================

def _min_cost_per_haversine_ratio(
    graph: DhakaRoadGraph,
    metric: EdgeMetric,
    vehicle_type: VehicleType | None,
) -> float:
    """Compute guaranteed lower bound r_min such that w(u,v) >= r_min * haversine(u,v).

    Because great-circle distance satisfies the triangle inequality, h(n) = r_min *
    haversine(n, goal) is mathematically admissible and consistent for any graph
    with non-negative weights (automatically yielding r_min = 0 if zero-cost edges exist).
    """
    ratios: list[float] = []
    for edge in graph.open_edges():
        if not edge.can_traverse(vehicle_type):
            continue
        w = graph.get_edge_weight(edge.u, edge.v, metric=metric, vehicle_type=vehicle_type)
        if w <= 0.0:
            return 0.0
        u_node = graph.get_node(edge.u)
        v_node = graph.get_node(edge.v)
        hav = haversine_km(u_node.lat, u_node.lon, v_node.lat, v_node.lon)
        if hav > 1e-9:
            ratios.append(w / hav)
    return min(ratios) if ratios else 0.0


def build_admissible_heuristic(
    graph: DhakaRoadGraph,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> HeuristicFn:
    """Construct a provably admissible and consistent Haversine-based heuristic."""
    lower_bound_ratio = _min_cost_per_haversine_ratio(graph, metric, vehicle_type)

    def _heuristic(g: DhakaRoadGraph, node_id: str, goal_id: str) -> float:
        if node_id == goal_id or lower_bound_ratio == 0.0:
            return 0.0
        n1 = g.get_node(node_id)
        n2 = g.get_node(goal_id)
        return lower_bound_ratio * haversine_km(n1.lat, n1.lon, n2.lat, n2.lon)

    return _heuristic


def zero_heuristic(_graph: DhakaRoadGraph, _node_id: str, _goal_id: str) -> float:
    """Trivial admissible heuristic h(n) = 0 (reduces A* to UCS)."""
    return 0.0


def astar(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
    heuristic_fn: HeuristicFn | None = None,
) -> RouteResult:
    """Find optimal path using manual A* Search f(n) = g(n) + h(n)."""
    _validate_endpoints(graph, start_node, goal_node)
    start_perf = time.perf_counter()

    h_fn = heuristic_fn or build_admissible_heuristic(
        graph, metric=metric, vehicle_type=vehicle_type
    )
    h_start = h_fn(graph, start_node, goal_node)

    tie_counter = 0
    # Heap items: (f_score, g_score, tie_counter, node_id)
    open_heap: list[tuple[float, float, int, str]] = [(h_start, 0.0, tie_counter, start_node)]
    g_score: dict[str, float] = {start_node: 0.0}
    parent: dict[str, str | None] = {start_node: None}
    closed: set[str] = set()
    nodes_expanded = 0

    while open_heap:
        _f_curr, g_curr, _, current = heapq.heappop(open_heap)
        if current in closed or g_curr > g_score.get(current, float("inf")):
            continue

        closed.add(current)
        nodes_expanded += 1

        if current == goal_node:
            path = _reconstruct_path(parent, start_node, goal_node)
            sel_cost, dist_km, time_min = _compute_path_metrics(
                graph, path, metric=metric, vehicle_type=vehicle_type
            )
            return RouteResult(
                algorithm="astar",
                start_node=start_node,
                goal_node=goal_node,
                found=True,
                path=path,
                total_cost=sel_cost,
                total_distance_km=dist_km,
                total_time_min=time_min,
                hop_count=len(path) - 1,
                nodes_expanded=nodes_expanded,
                runtime_ms=round((time.perf_counter() - start_perf) * 1000.0, 4),
            )

        for edge in graph.outgoing_edges(current, accessible_only=True, vehicle_type=vehicle_type):
            weight = graph.get_edge_weight(
                edge.u, edge.v, metric=metric, vehicle_type=vehicle_type
            )
            _validate_non_negative_weight(weight, edge.u, edge.v)
            tentative_g = g_curr + weight
            if tentative_g < g_score.get(edge.v, float("inf")):
                g_score[edge.v] = tentative_g
                parent[edge.v] = current
                f_val = tentative_g + h_fn(graph, edge.v, goal_node)
                tie_counter += 1
                heapq.heappush(open_heap, (f_val, tentative_g, tie_counter, edge.v))

    return _unfound_result("astar", start_node, goal_node, nodes_expanded, start_perf)


# ==============================================================================
# UNIFIED INTERFACE, COMPARISON, FOLIUM OVERLAY & CSP TRAVEL ORACLE ADAPTER
# ==============================================================================

def find_route(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    algorithm: SearchAlgorithmName = "astar",
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
    heuristic_fn: HeuristicFn | None = None,
) -> RouteResult:
    """Dispatch to one of the 4 from-scratch graph search algorithms."""
    if algorithm == "bfs":
        return bfs(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type)
    if algorithm == "ucs":
        return ucs(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type)
    if algorithm == "dijkstra":
        return dijkstra(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type)
    if algorithm == "astar":
        return astar(
            graph,
            start_node,
            goal_node,
            metric=metric,
            vehicle_type=vehicle_type,
            heuristic_fn=heuristic_fn,
        )
    raise GraphSearchError(f"Unsupported graph search algorithm: {algorithm!r}")


def compare_graph_search_algorithms(
    graph: DhakaRoadGraph,
    start_node: str,
    goal_node: str,
    *,
    metric: EdgeMetric = "time",
    vehicle_type: VehicleType | None = None,
) -> list[RouteResult]:
    """Run BFS, UCS, Dijkstra, and A* on the exact same query for fair comparison."""
    return [
        bfs(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type),
        ucs(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type),
        dijkstra(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type),
        astar(graph, start_node, goal_node, metric=metric, vehicle_type=vehicle_type),
    ]


def route_to_folium_overlay(
    graph: DhakaRoadGraph,
    route: RouteResult,
    *,
    metric: EdgeMetric = "time",
) -> FoliumRouteOverlay:
    """Convert a RouteResult into visualization-ready Folium polyline coordinates."""
    coords = tuple(
        (graph.get_node(nid).lat, graph.get_node(nid).lon)
        for nid in route.path
        if graph.has_node(nid)
    )
    return FoliumRouteOverlay(
        algorithm=route.algorithm,
        metric=metric,
        found=route.found,
        node_path=route.path,
        coordinates=coords,
        total_cost=route.total_cost,
        total_distance_km=route.total_distance_km,
        total_time_min=route.total_time_min,
        hop_count=route.hop_count,
        nodes_expanded=route.nodes_expanded,
        runtime_ms=route.runtime_ms,
    )


class GraphTravelOracle:
    """TravelOracle adapter connecting CSP engines to our manual Graph Search Engine."""

    def __init__(
        self,
        graph: DhakaRoadGraph,
        *,
        algorithm: SearchAlgorithmName = "astar",
        metric: EdgeMetric = "time",
        enable_cache: bool = True,
    ) -> None:
        self._graph = graph
        self._algorithm = algorithm
        self._metric = metric
        self._enable_cache = enable_cache
        self._cache: dict[tuple[str, str, VehicleType | None], RouteTravelInfo] = {}

    def clear_cache(self) -> None:
        """Invalidate cached routes (must be called after road blockage/reopening)."""
        self._cache.clear()

    def query_route(
        self,
        origin_node: str,
        dest_node: str,
        vehicle_type: VehicleType | None = None,
    ) -> RouteTravelInfo:
        key = (origin_node, dest_node, vehicle_type)
        if self._enable_cache and key in self._cache:
            return self._cache[key]

        res = find_route(
            self._graph,
            origin_node,
            dest_node,
            algorithm=self._algorithm,
            metric=self._metric,
            vehicle_type=vehicle_type,
        )
        info = RouteTravelInfo(
            reachable=res.found,
            distance_km=res.total_distance_km,
            travel_time_min=res.total_time_min,
            path=res.path,
        )
        if self._enable_cache:
            self._cache[key] = info
        return info
