"""Metrics calculator, statistical aggregators, and environment metadata capture."""

from dataclasses import dataclass
import importlib.metadata
import math
import os
import platform
import sys

from core.models import AllocationResult, EmergencyRequest, EmergencyStatus, ResourceStatus, Vehicle


@dataclass(frozen=True)
class EnvironmentMetadata:
    """Hardware and software environment snapshot for reproducible comparisons."""

    python_version: str
    platform_system: str
    platform_release: str
    machine: str
    processor: str
    cpu_count: int
    library_versions: dict[str, str]


def capture_environment_metadata() -> EnvironmentMetadata:
    """Capture exact Python, OS, CPU, and library versions."""
    libs = (
        "numpy",
        "pandas",
        "networkx",
        "streamlit",
        "plotly",
        "folium",
        "streamlit-folium",
        "osmnx",
        "pytest",
    )
    versions: dict[str, str] = {}
    for lib in libs:
        try:
            versions[lib] = importlib.metadata.version(lib)
        except importlib.metadata.PackageNotFoundError:
            versions[lib] = "not-installed"

    return EnvironmentMetadata(
        python_version=sys.version.split()[0],
        platform_system=platform.system(),
        platform_release=platform.release(),
        machine=platform.machine(),
        processor=platform.processor() or "unknown",
        cpu_count=os.cpu_count() or 1,
        library_versions=versions,
    )


@dataclass(frozen=True)
class AggregatedStats:
    """Summary statistics (mean, std, min, max, count) over numeric trials."""

    count: int
    mean: float
    std: float
    min_val: float
    max_val: float


def compute_stats(values: list[float]) -> AggregatedStats:
    """Compute mean, sample std (0.0 if n < 2), min, and max."""
    if not values:
        return AggregatedStats(count=0, mean=0.0, std=0.0, min_val=0.0, max_val=0.0)
    n = len(values)
    mean_v = sum(values) / n
    if n >= 2:
        var = sum((x - mean_v) ** 2 for x in values) / (n - 1)
        std_v = math.sqrt(var)
    else:
        std_v = 0.0
    return AggregatedStats(
        count=n,
        mean=round(mean_v, 4),
        std=round(std_v, 4),
        min_val=round(min(values), 4),
        max_val=round(max(values), 4),
    )


@dataclass(frozen=True)
class CSPRawRecord:
    """Single-trial raw record for a CSP algorithm run."""

    scenario_id: str
    dataset_id: str
    trial_number: int
    seed: int
    request_count: int
    vehicle_quantities: dict[str, int]
    road_blockage_pct: float
    resource_availability_pct: float
    severity_preset: str
    algorithm_name: str
    algorithm_config: dict[str, object]
    heuristic_config: dict[str, object]
    status: str
    timed_out: bool
    failed: bool
    algorithm_runtime_ms: float
    system_runtime_ms: float
    explored_nodes: int
    backtracks: int
    backjumps: int
    constraint_checks: int
    peak_memory_kb: float
    hard_constraints_valid: bool
    objective_score: float | None
    assigned_emergencies: int
    total_emergencies: int


@dataclass(frozen=True)
class GraphRawRecord:
    """Single-query raw record for BFS, UCS, Dijkstra, or A*."""

    scenario_id: str
    dataset_id: str
    query_index: int
    seed: int
    request_count: int
    road_blockage_pct: float
    algorithm_name: str
    metric: str
    start_node: str
    goal_node: str
    path_available: bool
    execution_time_ms: float
    explored_nodes: int
    path_cost: float | None
    path_distance_km: float | None
    path_time_min: float | None
    hop_count: int


@dataclass(frozen=True)
class SystemRawRecord:
    """End-to-end system performance record for a scenario configuration."""

    scenario_id: str
    dataset_id: str
    trial_number: int
    seed: int
    request_count: int
    vehicle_quantities: dict[str, int]
    road_blockage_pct: float
    resource_availability_pct: float
    severity_preset: str
    avg_response_time_min: float
    max_response_time_min: float
    emergency_coverage_rate_pct: float
    deadline_violation_rate_pct: float
    resource_utilization_pct: float
    total_operational_cost: float
    pending_requests: int
    completed_requests: int
    failed_requests: int
    system_execution_time_ms: float
    hard_constraints_valid: bool


def compute_system_metrics(
    *,
    scenario_id: str,
    dataset_id: str,
    trial_number: int,
    seed: int,
    vehicle_quantities: dict[str, int],
    road_blockage_pct: float,
    resource_availability_pct: float,
    severity_preset: str,
    emergencies: list[EmergencyRequest],
    initial_vehicles: list[Vehicle],
    completed_allocations: list[AllocationResult],
    active_allocations: list[AllocationResult],
    system_execution_time_ms: float,
    hard_constraints_valid: bool,
) -> SystemRawRecord:
    """Calculate exact system-level KPIs from simulation results."""
    all_records = [*completed_allocations, *active_allocations]
    emg_map = {e.emergency_id: e for e in emergencies}
    total_reqs = len(emergencies)

    resp_times: list[float] = []
    total_cost = 0.0
    for rec in all_records:
        total_cost += rec.operating_cost
        emg = emg_map.get(rec.emergency_id)
        if emg is not None:
            resp_times.append(max(0.0, rec.arrival_time_min - emg.created_at_min))

    avg_resp = round(sum(resp_times) / len(resp_times), 4) if resp_times else 0.0
    max_resp = round(max(resp_times), 4) if resp_times else 0.0

    completed_cnt = sum(1 for e in emergencies if e.status == EmergencyStatus.COMPLETED)
    pending_cnt = sum(1 for e in emergencies if e.status == EmergencyStatus.PENDING)
    failed_cnt = sum(
        1
        for e in emergencies
        if e.status in (EmergencyStatus.FAILED, EmergencyStatus.UNASSIGNABLE)
    )
    assigned_cnt = len({r.emergency_id for r in active_allocations})
    covered_cnt = completed_cnt + assigned_cnt

    # Deadline violation: failed/unassignable or assigned record exceeding deadline
    violated_ids: set[str] = {
        e.emergency_id
        for e in emergencies
        if e.status in (EmergencyStatus.FAILED, EmergencyStatus.UNASSIGNABLE)
    }
    for rec in all_records:
        emg = emg_map.get(rec.emergency_id)
        if emg is not None and rec.arrival_time_min > emg.deadline_min + 1e-6:
            violated_ids.add(emg.emergency_id)

    coverage_pct = round((covered_cnt / max(1, total_reqs)) * 100.0, 2)
    violation_pct = round((len(violated_ids) / max(1, total_reqs)) * 100.0, 2)

    avail_pool = max(
        1, sum(1 for v in initial_vehicles if v.status == ResourceStatus.AVAILABLE)
    )
    used_unique_vehs = len({r.vehicle_id for r in all_records})
    util_pct = round((used_unique_vehs / avail_pool) * 100.0, 2)

    return SystemRawRecord(
        scenario_id=scenario_id,
        dataset_id=dataset_id,
        trial_number=trial_number,
        seed=seed,
        request_count=total_reqs,
        vehicle_quantities=dict(vehicle_quantities),
        road_blockage_pct=road_blockage_pct,
        resource_availability_pct=resource_availability_pct,
        severity_preset=severity_preset,
        avg_response_time_min=avg_resp,
        max_response_time_min=max_resp,
        emergency_coverage_rate_pct=coverage_pct,
        deadline_violation_rate_pct=violation_pct,
        resource_utilization_pct=util_pct,
        total_operational_cost=round(total_cost, 2),
        pending_requests=pending_cnt,
        completed_requests=completed_cnt,
        failed_requests=failed_cnt,
        system_execution_time_ms=round(system_execution_time_ms, 3),
        hard_constraints_valid=hard_constraints_valid,
    )
