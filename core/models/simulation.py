"""Simulation event, audit log entry, snapshot, and scenario metadata models."""

from dataclasses import dataclass, field

from core.models.enums import EventType
from utils.validators import require_non_empty, require_non_negative


@dataclass(frozen=True)
class ScenarioMetadata:
    """Tracks dataset provenance and experimental configuration for reproducibility."""

    scenario_id: str
    seed: int
    data_source: str
    request_count: int
    vehicle_counts: dict[str, int]
    deadline_minutes: float
    disclaimer: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "scenario_id", require_non_empty(self.scenario_id, "scenario_id"))
        require_non_negative(self.seed, "seed")
        object.__setattr__(self, "data_source", require_non_empty(self.data_source, "data_source"))
        require_non_negative(self.request_count, "request_count")


@dataclass(frozen=True)
class SimulationEvent:
    """Immutable scheduled discrete event in simulation time."""

    event_id: str
    time_min: float
    event_type: EventType
    description: str
    payload: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", require_non_empty(self.event_id, "event_id"))
        require_non_negative(self.time_min, "time_min")
        object.__setattr__(self, "description", require_non_empty(self.description, "description"))


@dataclass(frozen=True)
class EventLogEntry:
    """Full audit trail record for a processed simulation event."""

    event_id: str
    time_min: float
    wall_clock_sec: float
    event_type: EventType
    description: str
    previous_state: dict[str, object]
    new_state: dict[str, object]
    affected_resources: tuple[str, ...]
    allocation_changes: tuple[str, ...]
    reallocation_reason: str | None = None


@dataclass(frozen=True)
class SimulationSnapshot:
    """Point-in-time summary metrics captured during simulation playback."""

    time_min: float
    pending_count: int
    active_count: int
    completed_count: int
    cancelled_count: int
    unassignable_count: int
    available_vehicles: int
    failed_vehicles: int
    blocked_edges: int
    total_available_beds: int
