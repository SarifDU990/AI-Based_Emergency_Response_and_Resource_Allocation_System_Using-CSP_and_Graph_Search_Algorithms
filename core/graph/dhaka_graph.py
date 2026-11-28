"""NetworkX-backed Dhaka City road graph representation and management.

NOTE: NetworkX is used strictly for graph storage and adjacency management.
All search, traversal, and shortest-path algorithms are implemented manually
in the dedicated Graph Search Engine module.
"""

from typing import Literal

import networkx as nx

from core.data.dataset import ScenarioDataset
from core.models import (
    EmergencyRequest,
    EmergencyStation,
    Hospital,
    RoadClass,
    RoadEdge,
    RoadNode,
    VehicleType,
)
from utils.exceptions import GraphSearchError, ValidationError
from utils.geo import haversine_km
from utils.validators import validate_coordinates

EdgeMetric = Literal["time", "distance", "cost"]


class DhakaRoadGraph:
    """Directed weighted road network graph for Dhaka City emergency routing."""

    def __init__(
        self,
        *,
        data_source: str = "SYNTHETIC_MODEL",
        disclaimer: str = "",
    ) -> None:
        self._graph: nx.DiGraph = nx.DiGraph()
        self._nodes: dict[str, RoadNode] = {}
        self._edge_index: dict[str, tuple[str, str]] = {}
        self._stations_by_node: dict[str, list[EmergencyStation]] = {}
        self._hospitals_by_node: dict[str, list[Hospital]] = {}
        self._emergencies_by_node: dict[str, list[EmergencyRequest]] = {}
        self.data_source = data_source
        self.disclaimer = disclaimer

    @property
    def nx_graph(self) -> nx.DiGraph:
        """Return underlying NetworkX DiGraph for storage inspection/visualization."""
        return self._graph

    @property
    def node_count(self) -> int:
        return len(self._nodes)

    @property
    def edge_count(self) -> int:
        return self._graph.number_of_edges()

    def has_node(self, node_id: str) -> bool:
        return node_id in self._nodes

    def has_edge(self, u: str, v: str) -> bool:
        return self._graph.has_edge(u, v)

    def get_node(self, node_id: str) -> RoadNode:
        if node_id not in self._nodes:
            raise GraphSearchError(f"Unknown road node: {node_id!r}")
        return self._nodes[node_id]

    def get_all_nodes(self) -> list[RoadNode]:
        return list(self._nodes.values())

    def get_all_edges(self) -> list[RoadEdge]:
        return [data["edge"] for _, _, data in self._graph.edges(data=True)]

    def add_node(self, node: RoadNode) -> None:
        """Register a RoadNode in the graph, rejecting duplicate node IDs."""
        if node.node_id in self._nodes:
            raise ValidationError(f"Duplicate RoadNode ID: {node.node_id!r}")
        validate_coordinates(node.lat, node.lon)
        self._nodes[node.node_id] = node
        self._graph.add_node(
            node.node_id,
            node=node,
            name=node.name,
            zone=node.zone,
            lat=node.lat,
            lon=node.lon,
            node_type=node.node_type.value,
        )

    def add_directed_edge(self, edge: RoadEdge) -> None:
        """Add a single directed road segment u -> v."""
        if edge.u not in self._nodes:
            raise ValidationError(f"Edge {edge.edge_id!r} source node {edge.u!r} does not exist.")
        if edge.v not in self._nodes:
            raise ValidationError(f"Edge {edge.edge_id!r} target node {edge.v!r} does not exist.")
        if edge.edge_id in self._edge_index:
            raise ValidationError(f"Duplicate RoadEdge ID: {edge.edge_id!r}")
        if self._graph.has_edge(edge.u, edge.v):
            raise ValidationError(f"Directed edge {edge.u!r} -> {edge.v!r} already exists.")

        self._edge_index[edge.edge_id] = (edge.u, edge.v)
        self._graph.add_edge(edge.u, edge.v, edge=edge)

    def add_undirected_edge(
        self,
        edge: RoadEdge,
        *,
        reverse_edge_id: str | None = None,
    ) -> None:
        """Add a two-way road connection represented as symmetric directed edges."""
        if edge.one_way:
            raise ValidationError(
                f"Cannot add edge {edge.edge_id!r} as undirected when one_way=True."
            )
        rev_id = reverse_edge_id or f"{edge.edge_id}_REV"
        reverse_edge = RoadEdge(
            edge_id=rev_id,
            u=edge.v,
            v=edge.u,
            length_km=edge.length_km,
            road_class=edge.road_class,
            base_speed_kmh=edge.base_speed_kmh,
            congestion_factor=edge.congestion_factor,
            is_blocked=edge.is_blocked,
            blockage_reason=edge.blockage_reason,
            one_way=False,
            is_accessible=edge.is_accessible,
            accessible_vehicle_types=edge.accessible_vehicle_types,
            base_travel_cost=edge.base_travel_cost,
        )
        self.add_directed_edge(edge)
        self.add_directed_edge(reverse_edge)

    def add_road_edge(
        self,
        edge: RoadEdge,
        *,
        bidirectional: bool = False,
        reverse_edge_id: str | None = None,
    ) -> None:
        """Add either a directed (possibly one-way) or bidirectional road edge."""
        if bidirectional:
            self.add_undirected_edge(edge, reverse_edge_id=reverse_edge_id)
        else:
            self.add_directed_edge(edge)

    def add_edge_from_attributes(self, attrs: dict[str, object], *, bidirectional: bool = False) -> None:
        """Validate raw edge attributes and add edge(s), rejecting missing required keys."""
        required = ("edge_id", "u", "v", "length_km", "road_class", "base_speed_kmh")
        missing = [k for k in required if k not in attrs or attrs[k] in (None, "")]
        if missing:
            raise ValidationError(f"Missing required edge attributes: {missing}")

        road_class_raw = attrs["road_class"]
        try:
            road_class = (
                road_class_raw
                if isinstance(road_class_raw, RoadClass)
                else RoadClass(str(road_class_raw).strip().lower())
            )
        except ValueError as exc:
            raise ValidationError(f"Invalid road_class: {road_class_raw!r}") from exc

        try:
            length_km = float(attrs["length_km"])  # type: ignore[arg-type]
            base_speed = float(attrs["base_speed_kmh"])  # type: ignore[arg-type]
            congestion = float(attrs.get("congestion_factor", 1.0))  # type: ignore[arg-type]
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"Invalid numeric edge attribute in {attrs!r}") from exc

        edge = RoadEdge(
            edge_id=str(attrs["edge_id"]),
            u=str(attrs["u"]),
            v=str(attrs["v"]),
            length_km=length_km,
            road_class=road_class,
            base_speed_kmh=base_speed,
            congestion_factor=congestion,
            is_blocked=bool(attrs.get("is_blocked", False)),
            blockage_reason=(
                str(attrs["blockage_reason"]) if attrs.get("blockage_reason") else None
            ),
            one_way=bool(attrs.get("one_way", False)),
            is_accessible=bool(attrs.get("is_accessible", True)),
        )
        self.add_road_edge(edge, bidirectional=bidirectional)

    def get_edge(self, u: str, v: str) -> RoadEdge:
        """Return the RoadEdge for (u, v) or raise GraphSearchError if absent."""
        if not self._graph.has_edge(u, v):
            raise GraphSearchError(f"No directed edge from {u!r} to {v!r}.")
        return self._graph[u][v]["edge"]

    def get_edge_by_id(self, edge_id: str) -> RoadEdge:
        """Lookup a RoadEdge by its unique edge_id."""
        if edge_id not in self._edge_index:
            raise GraphSearchError(f"Unknown edge_id: {edge_id!r}")
        u, v = self._edge_index[edge_id]
        return self.get_edge(u, v)

    def block_road(
        self,
        u: str,
        v: str,
        *,
        reason: str = "Road blocked",
        both_directions: bool = False,
    ) -> int:
        """Mark directed edge (u, v) (and optionally (v, u)) as blocked."""
        count = 0
        edge = self.get_edge(u, v)
        edge.is_blocked = True
        edge.blockage_reason = reason
        count += 1

        if both_directions and self._graph.has_edge(v, u):
            rev = self.get_edge(v, u)
            rev.is_blocked = True
            rev.blockage_reason = reason
            count += 1
        return count

    def reopen_road(
        self,
        u: str,
        v: str,
        *,
        both_directions: bool = False,
    ) -> int:
        """Reopen a blocked road edge (u, v) (and optionally (v, u))."""
        count = 0
        edge = self.get_edge(u, v)
        edge.is_blocked = False
        edge.blockage_reason = None
        count += 1

        if both_directions and self._graph.has_edge(v, u):
            rev = self.get_edge(v, u)
            rev.is_blocked = False
            rev.blockage_reason = None
            count += 1
        return count

    def block_edge_by_id(self, edge_id: str, reason: str = "Road blocked") -> RoadEdge:
        u, v = self._edge_index.get(edge_id, ("", ""))
        if not u:
            raise GraphSearchError(f"Unknown edge_id: {edge_id!r}")
        self.block_road(u, v, reason=reason)
        return self.get_edge(u, v)

    def reopen_edge_by_id(self, edge_id: str) -> RoadEdge:
        u, v = self._edge_index.get(edge_id, ("", ""))
        if not u:
            raise GraphSearchError(f"Unknown edge_id: {edge_id!r}")
        self.reopen_road(u, v)
        return self.get_edge(u, v)

    def set_congestion(
        self,
        u: str,
        v: str,
        congestion_factor: float,
        *,
        both_directions: bool = False,
    ) -> None:
        """Update congestion multiplier (>= 1.0) on an edge."""
        if congestion_factor < 1.0:
            raise ValidationError(f"congestion_factor must be >= 1.0, got {congestion_factor}")
        self.get_edge(u, v).congestion_factor = congestion_factor
        if both_directions and self._graph.has_edge(v, u):
            self.get_edge(v, u).congestion_factor = congestion_factor

    def blocked_edges(self) -> list[RoadEdge]:
        return [e for e in self.get_all_edges() if e.is_blocked or not e.is_accessible]

    def open_edges(self) -> list[RoadEdge]:
        return [e for e in self.get_all_edges() if not e.is_blocked and e.is_accessible]

    def neighbors(
        self,
        node_id: str,
        *,
        accessible_only: bool = True,
        vehicle_type: VehicleType | None = None,
    ) -> list[str]:
        """Return outgoing neighbor node IDs respecting accessibility and blockages."""
        if node_id not in self._nodes:
            raise GraphSearchError(f"Unknown road node: {node_id!r}")
        result: list[str] = []
        for neighbor_id in self._graph.successors(node_id):
            edge = self._graph[node_id][neighbor_id]["edge"]
            if accessible_only and not edge.can_traverse(vehicle_type):
                continue
            result.append(neighbor_id)
        return result

    def outgoing_edges(
        self,
        node_id: str,
        *,
        accessible_only: bool = True,
        vehicle_type: VehicleType | None = None,
    ) -> list[RoadEdge]:
        """Return outgoing RoadEdge objects from node_id."""
        if node_id not in self._nodes:
            raise GraphSearchError(f"Unknown road node: {node_id!r}")
        edges: list[RoadEdge] = []
        for neighbor_id in self._graph.successors(node_id):
            edge = self._graph[node_id][neighbor_id]["edge"]
            if accessible_only and not edge.can_traverse(vehicle_type):
                continue
            edges.append(edge)
        return edges

    def get_edge_weight(
        self,
        u: str,
        v: str,
        *,
        metric: EdgeMetric = "time",
        vehicle_type: VehicleType | None = None,
    ) -> float:
        """Return non-negative edge cost for the selected metric, or inf if blocked."""
        edge = self.get_edge(u, v)
        if not edge.can_traverse(vehicle_type):
            return float("inf")
        if metric == "distance":
            return edge.length_km
        if metric == "cost":
            return edge.travel_cost
        return edge.travel_time_minutes

    def max_effective_speed_kmh(self) -> float:
        """Return maximum base speed across open edges (used by admissible A* heuristic)."""
        speeds = [e.base_speed_kmh for e in self.get_all_edges() if not e.is_blocked]
        return max(speeds) if speeds else 50.0

    def isolated_nodes(self) -> list[str]:
        """Return nodes that have neither incoming nor outgoing accessible edges."""
        isolated: list[str] = []
        for node_id in self._nodes:
            has_out = any(
                self._graph[node_id][nbr]["edge"].can_traverse()
                for nbr in self._graph.successors(node_id)
            )
            has_in = any(
                self._graph[pred][node_id]["edge"].can_traverse()
                for pred in self._graph.predecessors(node_id)
            )
            if not has_out and not has_in:
                isolated.append(node_id)
        return isolated

    def register_station(self, station: EmergencyStation) -> None:
        if station.node_id not in self._nodes:
            raise ValidationError(f"Station {station.station_id!r} references missing node {station.node_id!r}.")
        self._stations_by_node.setdefault(station.node_id, []).append(station)

    def register_hospital(self, hospital: Hospital) -> None:
        if hospital.node_id not in self._nodes:
            raise ValidationError(f"Hospital {hospital.hospital_id!r} references missing node {hospital.node_id!r}.")
        self._hospitals_by_node.setdefault(hospital.node_id, []).append(hospital)

    def register_emergency(self, emergency: EmergencyRequest) -> None:
        if emergency.location_node not in self._nodes:
            raise ValidationError(
                f"Emergency {emergency.emergency_id!r} references missing node {emergency.location_node!r}."
            )
        self._emergencies_by_node.setdefault(emergency.location_node, []).append(emergency)

    def get_stations_at_node(self, node_id: str) -> list[EmergencyStation]:
        return list(self._stations_by_node.get(node_id, []))

    def get_hospitals_at_node(self, node_id: str) -> list[Hospital]:
        return list(self._hospitals_by_node.get(node_id, []))

    def get_emergencies_at_node(self, node_id: str) -> list[EmergencyRequest]:
        return list(self._emergencies_by_node.get(node_id, []))

    def find_nearest_node(self, lat: float, lon: float) -> RoadNode:
        """Return the closest RoadNode by Haversine distance."""
        validate_coordinates(lat, lon)
        if not self._nodes:
            raise GraphSearchError("Cannot find nearest node in an empty graph.")
        return min(
            self._nodes.values(),
            key=lambda n: haversine_km(lat, lon, n.lat, n.lon),
        )

    @classmethod
    def from_dataset(cls, dataset: ScenarioDataset) -> "DhakaRoadGraph":
        """Construct a DhakaRoadGraph from a validated ScenarioDataset."""
        graph = cls(
            data_source=dataset.metadata.data_source,
            disclaimer=dataset.metadata.disclaimer,
        )
        for node in dataset.nodes:
            graph.add_node(node)

        # Detect one-way vs two-way edges cleanly by reverse edge presence
        edge_pairs = {(e.u, e.v) for e in dataset.edges}
        for edge in dataset.edges:
            if (edge.v, edge.u) not in edge_pairs:
                edge.one_way = True
            graph.add_directed_edge(edge)

        for station in dataset.stations:
            graph.register_station(station)
        for hospital in dataset.hospitals:
            graph.register_hospital(hospital)
        for emergency in dataset.emergencies:
            graph.register_emergency(emergency)

        return graph
