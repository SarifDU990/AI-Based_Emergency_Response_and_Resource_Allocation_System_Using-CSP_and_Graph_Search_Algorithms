"""Domain enumerations for emergencies, resources, graph, solver, and simulation."""

from enum import Enum


class EmergencyType(str, Enum):
    MEDICAL = "medical"
    FIRE = "fire"
    ROAD_ACCIDENT = "road_accident"
    FLOOD = "flood"

    @classmethod
    def from_str(cls, raw: str) -> "EmergencyType":
        normalized = raw.strip().lower().replace(" ", "_")
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"Unsupported EmergencyType: {raw!r}")


class SeverityLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def numeric_rank(self) -> int:
        ranks = {
            SeverityLevel.CRITICAL: 4,
            SeverityLevel.HIGH: 3,
            SeverityLevel.MEDIUM: 2,
            SeverityLevel.LOW: 1,
        }
        return ranks[self]


class EmergencyStatus(str, Enum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    EN_ROUTE = "en_route"
    ON_SCENE = "on_scene"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"
    UNASSIGNABLE = "unassignable"


class VehicleType(str, Enum):
    AMBULANCE = "ambulance"
    FIRE_BRIGADE = "fire_brigade"
    RESCUE_VEHICLE = "rescue_vehicle"

    @classmethod
    def from_str(cls, raw: str) -> "VehicleType":
        normalized = raw.strip().lower().replace(" ", "_")
        aliases = {
            "fire_truck": cls.FIRE_BRIGADE,
            "rescue_van": cls.RESCUE_VEHICLE,
        }
        if normalized in aliases:
            return aliases[normalized]
        for member in cls:
            if member.value == normalized:
                return member
        raise ValueError(f"Unsupported VehicleType: {raw!r}")


class TeamSpecialization(str, Enum):
    PARAMEDIC = "paramedic"
    FIREFIGHTER = "firefighter"
    RESCUE_SPECIALIST = "rescue_specialist"
    FLOOD_RESPONSE = "flood_response"


class ResourceStatus(str, Enum):
    AVAILABLE = "available"
    DISPATCHED = "dispatched"
    ON_SCENE = "on_scene"
    RETURNING = "returning"
    FAILED = "failed"


class HospitalCapability(str, Enum):
    TRAUMA = "trauma"
    ICU = "icu"
    CARDIAC = "cardiac"
    BURN = "burn"
    GENERAL_EMERGENCY = "general_emergency"
    PEDIATRIC = "pediatric"


class StationType(str, Enum):
    AMBULANCE_DEPOT = "ambulance_depot"
    FIRE_STATION = "fire_station"
    RESCUE_HUB = "rescue_hub"
    JOINT_CENTER = "joint_center"


class NodeType(str, Enum):
    INTERSECTION = "intersection"
    HOSPITAL = "hospital"
    FIRE_STATION = "fire_station"
    AMBULANCE_DEPOT = "ambulance_depot"
    RESCUE_HUB = "rescue_hub"


class RoadClass(str, Enum):
    HIGHWAY = "highway"
    ARTERIAL = "arterial"
    COLLECTOR = "collector"
    LOCAL = "local"


class RoadStatus(str, Enum):
    OPEN = "open"
    CONGESTED = "congested"
    BLOCKED = "blocked"


class SolverStatus(str, Enum):
    OPTIMAL = "optimal"
    FEASIBLE = "feasible"
    PARTIAL_FALLBACK = "partial_fallback"
    INFEASIBLE = "infeasible"
    TIMEOUT = "timeout"


class EventType(str, Enum):
    NEW_EMERGENCY = "new_emergency"
    ROAD_BLOCKED = "road_blocked"
    ROAD_REOPENED = "road_reopened"
    VEHICLE_FAILED = "vehicle_failed"
    VEHICLE_BREAKDOWN = "vehicle_breakdown"
    VEHICLE_RECOVERED = "vehicle_recovered"
    VEHICLE_AVAILABLE = "vehicle_available"
    TEAM_UNAVAILABLE = "team_unavailable"
    HOSPITAL_CAPACITY_CHANGED = "hospital_capacity_changed"
    EMERGENCY_CANCELLED = "emergency_cancelled"
    ASSIGNMENT_COMPLETED = "assignment_completed"
    EMERGENCY_COMPLETED = "emergency_completed"
    REALLOCATION_TRIGGERED = "reallocation_triggered"


class SimulationStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    STOPPED = "stopped"
