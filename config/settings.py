"""Application configuration management separated cleanly from business logic."""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

from config.weights import PriorityWeights, SoftObjectiveWeights
from utils.exceptions import ConfigurationError

GraphSourceType = Literal["synthetic", "osmnx_cached"]
AllocationModeType = Literal["single_wave", "multi_trip"]


@dataclass(frozen=True)
class PathSettings:
    """Filesystem layout relative to the project root."""

    project_root: Path
    data_dir: Path
    raw_data_dir: Path
    processed_data_dir: Path
    scenarios_dir: Path
    logs_dir: Path

    @classmethod
    def from_root(cls, root: Path | None = None) -> "PathSettings":
        resolved_root = (root or Path(__file__).resolve().parent.parent).resolve()
        data_dir = resolved_root / "data"
        return cls(
            project_root=resolved_root,
            data_dir=data_dir,
            raw_data_dir=data_dir / "raw",
            processed_data_dir=data_dir / "processed",
            scenarios_dir=data_dir / "scenarios",
            logs_dir=resolved_root / "logs",
        )


@dataclass(frozen=True)
class ExperimentalAssumptions:
    """Configurable parameters derived from project notes (explicitly non-hardcoded)."""

    request_count_presets: tuple[int, ...] = (100, 150, 250)
    default_request_count: int = 100
    ambulance_count: int = 10
    fire_brigade_count: int = 5
    rescue_vehicle_count: int = 15
    default_deadline_minutes: float = 120.0
    simulation_horizon_minutes: float = 120.0
    allocation_mode: AllocationModeType = "multi_trip"
    graph_source: GraphSourceType = "synthetic"
    dhaka_place_name: str = "Dhaka, Bangladesh"
    dhaka_lat_bounds: tuple[float, float] = (23.65, 23.95)
    dhaka_lon_bounds: tuple[float, float] = (90.30, 90.55)
    synthetic_data_disclaimer: str = (
        "Experimental synthetic dataset: counts (100/150/250 requests, 10/5/15 vehicles, "
        "120-min deadline), road capacities, and hospital bed figures are configurable "
        "simulation assumptions, NOT real Dhaka emergency statistics."
    )

    def __post_init__(self) -> None:
        if self.default_request_count <= 0:
            raise ConfigurationError("default_request_count must be positive.")
        if min(self.ambulance_count, self.fire_brigade_count, self.rescue_vehicle_count) < 0:
            raise ConfigurationError("Vehicle counts cannot be negative.")
        if self.total_vehicles <= 0:
            raise ConfigurationError("Total vehicle count must be positive.")
        if self.default_deadline_minutes <= 0.0:
            raise ConfigurationError("default_deadline_minutes must be positive.")
        if self.simulation_horizon_minutes <= 0.0:
            raise ConfigurationError("simulation_horizon_minutes must be positive.")

    @property
    def total_vehicles(self) -> int:
        return self.ambulance_count + self.fire_brigade_count + self.rescue_vehicle_count


@dataclass(frozen=True)
class SolverSettings:
    """Default solver and search termination configuration."""

    use_node_consistency: bool = True
    use_arc_consistency: bool = True
    use_mrv: bool = True
    use_degree_heuristic: bool = True
    use_lcv: bool = True
    max_search_steps: int = 50_000
    timeout_seconds: float = 10.0
    local_search_max_iterations: int = 2_000
    local_search_restart_prob: float = 0.05
    allow_priority_subset_fallback: bool = False

    def __post_init__(self) -> None:
        if self.max_search_steps <= 0:
            raise ConfigurationError("max_search_steps must be positive.")
        if self.timeout_seconds <= 0.0:
            raise ConfigurationError("timeout_seconds must be positive.")
        if self.local_search_max_iterations <= 0:
            raise ConfigurationError("local_search_max_iterations must be positive.")
        if not 0.0 <= self.local_search_restart_prob <= 1.0:
            raise ConfigurationError("local_search_restart_prob must be in [0.0, 1.0].")


@dataclass(frozen=True)
class AppSettings:
    """Top-level immutable settings container injected across application layers."""

    app_name: str = "Dhaka Emergency Response & Resource Allocation AI"
    app_env: str = "development"
    log_level: str = "INFO"
    default_random_seed: int = 42
    paths: PathSettings = field(default_factory=PathSettings.from_root)
    assumptions: ExperimentalAssumptions = field(default_factory=ExperimentalAssumptions)
    solver: SolverSettings = field(default_factory=SolverSettings)
    priority_weights: PriorityWeights = field(default_factory=PriorityWeights)
    soft_weights: SoftObjectiveWeights = field(default_factory=SoftObjectiveWeights)

    def __post_init__(self) -> None:
        if self.default_random_seed < 0:
            raise ConfigurationError("default_random_seed must be non-negative.")


def _parse_int(env_key: str, default: int) -> int:
    raw = os.getenv(env_key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"Invalid integer for {env_key}: {raw!r}") from exc


def _parse_float(env_key: str, default: float) -> float:
    raw = os.getenv(env_key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigurationError(f"Invalid float for {env_key}: {raw!r}") from exc


def load_settings(
    project_root: Path | None = None,
    env_file: Path | None = None,
) -> AppSettings:
    """Load validated settings from defaults and optional .env file."""
    paths = PathSettings.from_root(project_root)
    target_env = env_file if env_file is not None else (paths.project_root / ".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env, override=False)

    graph_source_raw = os.getenv("GRAPH_SOURCE", "synthetic").strip().lower()
    if graph_source_raw not in ("synthetic", "osmnx_cached"):
        raise ConfigurationError(
            f"Unsupported GRAPH_SOURCE={graph_source_raw!r}. Use 'synthetic' or 'osmnx_cached'."
        )

    assumptions = ExperimentalAssumptions(
        default_request_count=_parse_int("DEFAULT_REQUEST_TIER", 100),
        ambulance_count=_parse_int("DEFAULT_AMBULANCE_COUNT", 10),
        fire_brigade_count=_parse_int("DEFAULT_FIRE_BRIGADE_COUNT", _parse_int("DEFAULT_FIRE_TRUCK_COUNT", 5)),
        rescue_vehicle_count=_parse_int("DEFAULT_RESCUE_VEHICLE_COUNT", _parse_int("DEFAULT_RESCUE_VAN_COUNT", 15)),
        default_deadline_minutes=_parse_float("DEFAULT_DEADLINE_MINUTES", 120.0),
        simulation_horizon_minutes=_parse_float("DEFAULT_SIMULATION_HORIZON_MINUTES", 120.0),
        graph_source=graph_source_raw,  # type: ignore[arg-type]
        dhaka_place_name=os.getenv("DHAKA_PLACE_NAME", "Dhaka, Bangladesh"),
    )

    return AppSettings(
        app_env=os.getenv("APP_ENV", "development").strip(),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        default_random_seed=_parse_int("DEFAULT_RANDOM_SEED", 42),
        paths=paths,
        assumptions=assumptions,
    )
