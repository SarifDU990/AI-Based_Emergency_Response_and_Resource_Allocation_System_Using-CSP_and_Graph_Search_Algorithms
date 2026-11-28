"""Allocation result, plan, and independent validation report models."""

from dataclasses import dataclass, field

from core.models.enums import SolverStatus
from utils.exceptions import ValidationError
from utils.validators import require_non_empty, require_non_negative


@dataclass(frozen=True)
class AllocationResult:
    """Validated assignment of vehicle, team, and optional hospital to an emergency."""

    emergency_id: str
    vehicle_id: str
    team_id: str
    hospital_id: str | None
    to_scene_path: tuple[str, ...]
    to_hospital_path: tuple[str, ...] = ()
    dispatch_time_min: float = 0.0
    arrival_time_min: float = 0.0
    completion_time_min: float = 0.0
    total_distance_km: float = 0.0
    operating_cost: float = 0.0
    soft_penalty: float = 0.0
    hard_constraints_valid: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "emergency_id", require_non_empty(self.emergency_id, "emergency_id"))
        object.__setattr__(self, "vehicle_id", require_non_empty(self.vehicle_id, "vehicle_id"))
        object.__setattr__(self, "team_id", require_non_empty(self.team_id, "team_id"))
        if self.hospital_id is not None:
            object.__setattr__(
                self, "hospital_id", require_non_empty(self.hospital_id, "hospital_id")
            )
        require_non_negative(self.dispatch_time_min, "dispatch_time_min")
        require_non_negative(self.arrival_time_min, "arrival_time_min")
        require_non_negative(self.completion_time_min, "completion_time_min")
        if self.arrival_time_min < self.dispatch_time_min:
            raise ValidationError("arrival_time_min cannot precede dispatch_time_min.")
        if self.completion_time_min < self.arrival_time_min:
            raise ValidationError("completion_time_min cannot precede arrival_time_min.")
        require_non_negative(self.total_distance_km, "total_distance_km")
        require_non_negative(self.operating_cost, "operating_cost")
        require_non_negative(self.soft_penalty, "soft_penalty")


@dataclass(frozen=True)
class ValidationReport:
    """Output of independent hard-constraint verification."""

    is_valid: bool
    violations: tuple[str, ...] = ()
    checked_assignments: int = 0


@dataclass
class AllocationPlan:
    """Complete solver output including assignments, unassigned IDs, and diagnostics."""

    status: SolverStatus
    results: list[AllocationResult] = field(default_factory=list)
    unassigned_emergency_ids: list[str] = field(default_factory=list)
    validation: ValidationReport = field(
        default_factory=lambda: ValidationReport(is_valid=False, violations=(), checked_assignments=0)
    )
    total_objective_cost: float = 0.0
    diagnostics: dict[str, object] = field(default_factory=dict)
