"""Road network node and directed edge domain models."""

from dataclasses import dataclass

from core.models.enums import NodeType, RoadClass
from utils.exceptions import ValidationError
from utils.validators import (
    require_non_empty,
    require_positive,
    validate_coordinates,
)


@dataclass(frozen=True)
class RoadNode:
    """Represents a Dhaka intersection, station, or hospital junction."""

    node_id: str
    name: str
    zone: str
    lat: float
    lon: float
    node_type: NodeType = NodeType.INTERSECTION

    def __post_init__(self) -> None:
        object.__setattr__(self, "node_id", require_non_empty(self.node_id, "node_id"))
        object.__setattr__(self, "name", require_non_empty(self.name, "name"))
        object.__setattr__(self, "zone", require_non_empty(self.zone, "zone"))
        validate_coordinates(self.lat, self.lon)


@dataclass
class RoadEdge:
    """Represents a directed road segment between two nodes in Dhaka."""

    edge_id: str
    u: str
    v: str
    length_km: float
    road_class: RoadClass
    base_speed_kmh: float
    congestion_factor: float = 1.0
    is_blocked: bool = False
    blockage_reason: str | None = None

    def __post_init__(self) -> None:
        self.edge_id = require_non_empty(self.edge_id, "edge_id")
        self.u = require_non_empty(self.u, "u")
        self.v = require_non_empty(self.v, "v")
        if self.u == self.v:
            raise ValidationError(f"Self-loop edge not permitted: {self.u} -> {self.v}")
        require_positive(self.length_km, "length_km")
        require_positive(self.base_speed_kmh, "base_speed_kmh")
        if self.congestion_factor < 1.0:
            raise ValidationError(
                f"congestion_factor must be >= 1.0, got {self.congestion_factor}"
            )

    @property
    def effective_speed_kmh(self) -> float:
        """Return effective traversal speed factoring in congestion."""
        return self.base_speed_kmh / self.congestion_factor

    @property
    def travel_time_minutes(self) -> float:
        """Return traversal duration in minutes, or infinity if blocked."""
        if self.is_blocked:
            return float("inf")
        return (self.length_km / self.effective_speed_kmh) * 60.0
