"""Route search result and algorithm experiment result models."""

from dataclasses import dataclass

from utils.validators import require_non_empty, require_non_negative


@dataclass(frozen=True)
class RouteResult:
    """Standardized pathfinding output returned by BFS, UCS, Dijkstra, and A*."""

    algorithm: str
    start_node: str
    goal_node: str
    found: bool
    path: tuple[str, ...]
    total_cost: float
    total_distance_km: float
    total_time_min: float
    hop_count: int
    nodes_expanded: int
    runtime_ms: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "algorithm", require_non_empty(self.algorithm, "algorithm"))
        object.__setattr__(self, "start_node", require_non_empty(self.start_node, "start_node"))
        object.__setattr__(self, "goal_node", require_non_empty(self.goal_node, "goal_node"))
        require_non_negative(self.hop_count, "hop_count")
        require_non_negative(self.nodes_expanded, "nodes_expanded")
        require_non_negative(self.runtime_ms, "runtime_ms")


@dataclass(frozen=True)
class ExperimentResult:
    """Single reproducible benchmark observation for solver or heuristic comparison."""

    run_id: str
    algorithm_name: str
    heuristic_config: str
    dataset_id: str
    seed: int
    runtime_ms: float
    nodes_expanded: int
    backtracks: int
    domain_prunings: int
    feasible: bool
    assigned_count: int
    total_requests: int
    avg_response_time_min: float
    total_cost: float
    hard_constraints_valid: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "run_id", require_non_empty(self.run_id, "run_id"))
        object.__setattr__(
            self, "algorithm_name", require_non_empty(self.algorithm_name, "algorithm_name")
        )
        object.__setattr__(self, "dataset_id", require_non_empty(self.dataset_id, "dataset_id"))
        require_non_negative(self.seed, "seed")
        require_non_negative(self.runtime_ms, "runtime_ms")
        require_non_negative(self.nodes_expanded, "nodes_expanded")
        require_non_negative(self.backtracks, "backtracks")
        require_non_negative(self.domain_prunings, "domain_prunings")
        require_non_negative(self.assigned_count, "assigned_count")
        require_non_negative(self.total_requests, "total_requests")
        require_non_negative(self.avg_response_time_min, "avg_response_time_min")
        require_non_negative(self.total_cost, "total_cost")
