"""Road network node and directed edge domain models."""

from dataclasses import dataclass, field

from core.models.enums import NodeType, RoadClass, RoadStatus, VehicleType
from utils.exceptions import ValidationError
from utils.validators import (
    require_non_empty,
    require_non_negative,
    require_positive,
    validate_coordinates,
)

ALL_VEHICLE_TYPES: frozenset[VehicleType] = frozenset(
    {VehicleType.AMBULANCE, VehicleType.FIRE_BRIGADE, VehicleType.RESCUE_VEHICLE}
)


@dataclass(frozen=True)
class RoadNode:
    """Represents a Dhaka intersection, station, hospital, or incident location."""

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
    one_way: bool = False
    is_accessible: bool = True
    accessible_vehicle_types: frozenset[VehicleType] = field(default=ALL_VEHICLE_TYPES)
    base_travel_cost: float | None = None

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
        if not self.accessible_vehicle_types:
            self.is_accessible = False
        if self.base_travel_cost is not None:
            require_non_negative(self.base_travel_cost, "base_travel_cost")

    @property
    def effective_speed_kmh(self) -> float:
        """Return effective traversal speed factoring in congestion."""
        return self.base_speed_kmh / self.congestion_factor

    @property
    def travel_time_minutes(self) -> float:
        """Return traversal duration in minutes, or infinity if blocked/inaccessible."""
        if self.is_blocked or not self.is_accessible:
            return float("inf")
        return (self.length_km / self.effective_speed_kmh) * 60.0

    @property
    def road_status(self) -> RoadStatus:
        """Return current operational status of the road segment."""
        if self.is_blocked or not self.is_accessible:
            return RoadStatus.BLOCKED
        if self.congestion_factor >= 1.75:
            return RoadStatus.CONGESTED
        return RoadStatus.OPEN

    @property
    def travel_cost(self) -> float:
        """Return operational traversal cost, or infinity if blocked/inaccessible."""
        if self.is_blocked or not self.is_accessible:
            return float("inf")
        if self.base_travel_cost is not None:
            return self.base_travel_cost
        # Composite default: distance fuel factor + time-delay factor
        return round(self.length_km * 25.0 + self.travel_time_minutes * 2.0, 4)

    def can_traverse(self, vehicle_type: VehicleType | None = None) -> bool:
        """Check whether the road segment is open and accessible for a vehicle type."""
        if self.is_blocked or not self.is_accessible:
            return False
        if vehicle_type is not None and vehicle_type not in self.accessible_vehicle_types:
            return False
        return True
