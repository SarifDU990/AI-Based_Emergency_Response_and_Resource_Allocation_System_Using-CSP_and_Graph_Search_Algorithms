"""Configurable weight matrices for priority scoring, soft CSP objectives, and road defaults."""

from dataclasses import dataclass

from utils.exceptions import ConfigurationError


@dataclass(frozen=True)
class PriorityWeights:
    """Weights used by the Emergency Priority Engine to score urgency."""

    severity_weight: float = 0.45
    casualty_weight: float = 0.25
    deadline_slack_weight: float = 0.20
    incident_type_weight: float = 0.10

    def __post_init__(self) -> None:
        weights = (
            self.severity_weight,
            self.casualty_weight,
            self.deadline_slack_weight,
            self.incident_type_weight,
        )
        if any(w < 0.0 for w in weights):
            raise ConfigurationError("Priority weights must be non-negative.")
        if sum(weights) <= 0.0:
            raise ConfigurationError("At least one priority weight must be positive.")


@dataclass(frozen=True)
class SoftObjectiveWeights:
    """Weights for the normalized multi-objective soft-constraint cost function J(A)."""

    response_time_weight: float = 0.30
    operational_cost_weight: float = 0.20
    travel_distance_weight: float = 0.15
    critical_priority_weight: float = 0.20
    hospital_load_balance_weight: float = 0.15
    deadline_slack_penalty_weight: float = 0.0

    def __post_init__(self) -> None:
        weights = (
            self.response_time_weight,
            self.operational_cost_weight,
            self.travel_distance_weight,
            self.critical_priority_weight,
            self.hospital_load_balance_weight,
            self.deadline_slack_penalty_weight,
        )
        if any(w < 0.0 for w in weights):
            raise ConfigurationError("Soft objective weights must be non-negative.")

    @property
    def total_weight(self) -> float:
        return (
            self.response_time_weight
            + self.operational_cost_weight
            + self.travel_distance_weight
            + self.critical_priority_weight
            + self.hospital_load_balance_weight
            + self.deadline_slack_penalty_weight
        )


@dataclass(frozen=True)
class RoadClassConfig:
    """Default synthetic speed and congestion baseline per road hierarchy class."""

    road_class: str
    base_speed_kmh: float
    default_congestion_factor: float

    def __post_init__(self) -> None:
        if self.base_speed_kmh <= 0.0:
            raise ConfigurationError(f"Road speed for '{self.road_class}' must be > 0.")
        if self.default_congestion_factor < 1.0:
            raise ConfigurationError(
                f"Congestion factor for '{self.road_class}' must be >= 1.0."
            )


def default_road_classes() -> dict[str, RoadClassConfig]:
    """Return configurable synthetic road class baselines for Dhaka road modeling."""
    return {
        "highway": RoadClassConfig("highway", base_speed_kmh=50.0, default_congestion_factor=1.35),
        "arterial": RoadClassConfig("arterial", base_speed_kmh=35.0, default_congestion_factor=1.60),
        "collector": RoadClassConfig("collector", base_speed_kmh=25.0, default_congestion_factor=1.75),
        "local": RoadClassConfig("local", base_speed_kmh=18.0, default_congestion_factor=1.50),
    }
