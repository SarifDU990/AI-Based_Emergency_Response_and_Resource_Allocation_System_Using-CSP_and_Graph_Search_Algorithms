"""Emergency incident domain model."""

from dataclasses import dataclass, field

from core.models.enums import (
    EmergencyStatus,
    EmergencyType,
    HospitalCapability,
    SeverityLevel,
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
class EmergencyRequest:
    """Represents an emergency incident requiring vehicle, team, and optional hospital."""

    emergency_id: str
    emergency_type: EmergencyType
    location_node: str
    lat: float
    lon: float
    severity: SeverityLevel
    affected_people: int = 1
    deadline_min: float = 120.0
    required_vehicle_capabilities: frozenset[str] = field(
        default_factory=lambda: frozenset({"basic_life_support"})
    )
    required_team_capabilities: frozenset[str] = field(
        default_factory=lambda: frozenset({"first_aid"})
    )
    status: EmergencyStatus = EmergencyStatus.PENDING
    created_at_min: float = 0.0

    # Operational and CSP compatibility metadata
    required_vehicle_types: tuple[VehicleType, ...] = (VehicleType.AMBULANCE,)
    required_team_skill: TeamSpecialization = TeamSpecialization.PARAMEDIC
    required_vehicle_count: int = 1
    required_team_count: int = 1
    min_team_size: int = 2
    requires_hospital: bool = True
    requires_icu: bool = False
    required_hospital_capability: HospitalCapability | None = (
        HospitalCapability.GENERAL_EMERGENCY
    )
    service_duration_min: float = 10.0
    priority_score: float = 0.0

    def __post_init__(self) -> None:
        self.emergency_id = require_non_empty(self.emergency_id, "emergency_id")
        self.location_node = require_non_empty(self.location_node, "location_node")
        validate_coordinates(self.lat, self.lon)
        require_non_negative(self.affected_people, "affected_people")
        require_positive(self.deadline_min, "deadline_min")
        require_non_negative(self.created_at_min, "created_at_min")
        require_positive(self.required_vehicle_count, "required_vehicle_count")
        require_positive(self.required_team_count, "required_team_count")
        require_positive(self.min_team_size, "min_team_size")
        require_non_negative(self.service_duration_min, "service_duration_min")

        if not self.required_vehicle_capabilities:
            raise ValidationError("required_vehicle_capabilities cannot be empty.")
        if not self.required_team_capabilities:
            raise ValidationError("required_team_capabilities cannot be empty.")
        if not self.required_vehicle_types:
            raise ValidationError("required_vehicle_types must contain at least one type.")
        if self.requires_hospital and self.required_hospital_capability is None:
            raise ValidationError(
                "required_hospital_capability must be set when requires_hospital is True."
            )
        if not self.requires_hospital:
            self.required_hospital_capability = None
            self.requires_icu = False
