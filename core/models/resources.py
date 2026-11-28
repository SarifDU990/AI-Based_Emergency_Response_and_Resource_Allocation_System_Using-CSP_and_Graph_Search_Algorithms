"""Vehicle, RescueTeam, Hospital, and EmergencyStation domain models."""

from dataclasses import dataclass, field

from core.models.enums import (
    HospitalCapability,
    ResourceStatus,
    StationType,
    TeamSpecialization,
    VehicleType,
)
from utils.exceptions import ValidationError
from utils.validators import (
    require_non_empty,
    require_non_negative,
    require_positive,
    validate_coordinates,
)


@dataclass
class EmergencyStation:
    """Base station / depot hosting vehicles and rescue teams."""

    station_id: str
    name: str
    station_type: StationType
    node_id: str
    zone: str
    lat: float
    lon: float
    capacity: int = 10

    def __post_init__(self) -> None:
        self.station_id = require_non_empty(self.station_id, "station_id")
        self.name = require_non_empty(self.name, "name")
        self.node_id = require_non_empty(self.node_id, "node_id")
        self.zone = require_non_empty(self.zone, "zone")
        validate_coordinates(self.lat, self.lon)
        require_positive(self.capacity, "capacity")


@dataclass
class Vehicle:
    """Emergency response vehicle with capabilities, capacity, cost, and assignment."""

    resource_id: str
    resource_type: VehicleType
    current_node: str
    lat: float
    lon: float
    capacity: int
    capabilities: frozenset[str]
    status: ResourceStatus = ResourceStatus.AVAILABLE
    operating_cost: float = 25.0
    current_assignment: str | None = None

    # Extended operational attributes
    base_node: str = ""
    station_id: str | None = None
    personnel_capacity: int = 4
    speed_multiplier: float = 1.0
    fixed_dispatch_cost: float = 100.0
    max_range_km: float = 150.0
    available_at_min: float = 0.0

    def __post_init__(self) -> None:
        self.resource_id = require_non_empty(self.resource_id, "resource_id")
        self.current_node = require_non_empty(self.current_node, "current_node")
        if not self.base_node.strip():
            self.base_node = self.current_node
        validate_coordinates(self.lat, self.lon)
        require_non_negative(self.capacity, "capacity")
        require_positive(self.personnel_capacity, "personnel_capacity")
        if not self.capabilities:
            raise ValidationError("Vehicle capabilities cannot be empty.")
        require_non_negative(self.operating_cost, "operating_cost")
        require_positive(self.speed_multiplier, "speed_multiplier")
        require_non_negative(self.fixed_dispatch_cost, "fixed_dispatch_cost")
        require_positive(self.max_range_km, "max_range_km")
        require_non_negative(self.available_at_min, "available_at_min")
        if self.current_assignment is not None:
            self.current_assignment = require_non_empty(
                self.current_assignment, "current_assignment"
            )

    @property
    def vehicle_id(self) -> str:
        return self.resource_id

    @property
    def vehicle_type(self) -> VehicleType:
        return self.resource_type


@dataclass
class RescueTeam:
    """Specialized emergency rescue team with capabilities, capacity, and assignment."""

    resource_id: str
    resource_type: TeamSpecialization
    current_node: str
    lat: float
    lon: float
    capacity: int
    capabilities: frozenset[str]
    status: ResourceStatus = ResourceStatus.AVAILABLE
    operating_cost: float = 500.0
    current_assignment: str | None = None

    # Extended operational attributes
    base_node: str = ""
    station_id: str | None = None
    available_at_min: float = 0.0

    def __post_init__(self) -> None:
        self.resource_id = require_non_empty(self.resource_id, "resource_id")
        self.current_node = require_non_empty(self.current_node, "current_node")
        if not self.base_node.strip():
            self.base_node = self.current_node
        validate_coordinates(self.lat, self.lon)
        require_positive(self.capacity, "capacity")
        if not self.capabilities:
            raise ValidationError("RescueTeam capabilities cannot be empty.")
        require_non_negative(self.operating_cost, "operating_cost")
        require_non_negative(self.available_at_min, "available_at_min")
        if self.current_assignment is not None:
            self.current_assignment = require_non_empty(
                self.current_assignment, "current_assignment"
            )

    @property
    def team_id(self) -> str:
        return self.resource_id

    @property
    def specialization(self) -> TeamSpecialization:
        return self.resource_type


@dataclass
class Hospital:
    """Destination hospital with bed capacity, ICU availability, and capabilities."""

    hospital_id: str
    name: str
    node_id: str
    zone: str
    lat: float
    lon: float
    total_beds: int
    available_beds: int
    total_icu_beds: int = 10
    available_icu_beds: int = 5
    supported_capabilities: frozenset[HospitalCapability] = field(
        default_factory=lambda: frozenset({HospitalCapability.GENERAL_EMERGENCY})
    )
    trauma_level: int = 2
    is_operational: bool = True

    def __post_init__(self) -> None:
        self.hospital_id = require_non_empty(self.hospital_id, "hospital_id")
        self.name = require_non_empty(self.name, "name")
        self.node_id = require_non_empty(self.node_id, "node_id")
        self.zone = require_non_empty(self.zone, "zone")
        validate_coordinates(self.lat, self.lon)
        require_positive(self.total_beds, "total_beds")
        require_non_negative(self.available_beds, "available_beds")
        require_non_negative(self.total_icu_beds, "total_icu_beds")
        require_non_negative(self.available_icu_beds, "available_icu_beds")

        if self.available_beds > self.total_beds:
            raise ValidationError(
                f"available_beds ({self.available_beds}) cannot exceed total_beds ({self.total_beds})."
            )
        if self.available_icu_beds > self.total_icu_beds:
            raise ValidationError(
                f"available_icu_beds ({self.available_icu_beds}) cannot exceed "
                f"total_icu_beds ({self.total_icu_beds})."
            )
        if not self.supported_capabilities:
            raise ValidationError("Hospital must support at least one capability.")
        if self.trauma_level not in (1, 2, 3):
            raise ValidationError(f"trauma_level must be 1, 2, or 3, got {self.trauma_level}.")

    @property
    def occupancy_ratio(self) -> float:
        """Return bed utilization in [0.0, 1.0]."""
        return (self.total_beds - self.available_beds) / self.total_beds
