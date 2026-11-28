"""Event-driven dynamic emergency simulation engine with controls and reallocation."""

from copy import deepcopy
from dataclasses import dataclass, field, replace
import heapq
import time

from core.allocation import (
    HospitalAllocationEngine,
    IntegratedAllocationConfig,
    ResourceAllocationEngine,
)
from core.csp import IndependentConstraintValidator
from core.csp.builder import _beds_required, _vehicle_effective_time
from core.data import ScenarioDataset
from core.graph import DhakaRoadGraph, GraphTravelOracle, find_route
from core.models import (
    AllocationResult,
    EmergencyRequest,
    EmergencyStatus,
    EventLogEntry,
    EventType,
    Hospital,
    RescueTeam,
    ResourceStatus,
    SimulationEvent,
    SimulationSnapshot,
    SimulationStatus,
    ValidationReport,
    Vehicle,
)
from utils.exceptions import SimulationError
from utils.logging_config import get_logger

logger = get_logger("simulation.engine")


@dataclass(frozen=True)
class SimulationConfig:
    """Configuration for simulation clock, speed, horizon, and dynamic allocator."""

    horizon_minutes: float = 120.0
    default_step_minutes: float = 5.0
    speed_multiplier: float = 1.0
    allocation_config: IntegratedAllocationConfig = field(
        default_factory=lambda: IntegratedAllocationConfig(
            allow_partial_priority_allocation=True,
            mutate_resource_state=False,
        )
    )

    def __post_init__(self) -> None:
        if self.horizon_minutes <= 0.0:
            raise SimulationError("horizon_minutes must be > 0.")
        if self.default_step_minutes <= 0.0:
            raise SimulationError("default_step_minutes must be > 0.")
        if self.speed_multiplier <= 0.0:
            raise SimulationError("speed_multiplier must be > 0.")


def _path_uses_edge(path: tuple[str, ...], u: str, v: str, both_directions: bool) -> bool:
    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        if a == u and b == v:
            return True
        if both_directions and a == v and b == u:
            return True
    return False


class SimulationEngine:
    """Chronological discrete-event simulation engine for Dhaka emergency response.

    Maintains separate simulation time (`sim_time_min`) and real wall-clock execution
    time (`wall_clock_elapsed_sec`), preserves valid ongoing assignments, recalculates
    affected routes using manual graph search, and performs hard-constraint-validated
    dynamic resource reallocation.
    """

    def __init__(
        self,
        dataset: ScenarioDataset,
        *,
        initial_events: list[SimulationEvent] | tuple[SimulationEvent, ...] = (),
        config: SimulationConfig | None = None,
    ) -> None:
        self._base_dataset = deepcopy(dataset)
        self._base_events = tuple(initial_events)
        self._config = config or SimulationConfig()
        self._speed_multiplier = self._config.speed_multiplier
        self._hospital_engine = HospitalAllocationEngine()

        # Working simulation state initialized via reset()
        self._status: SimulationStatus = SimulationStatus.IDLE
        self._sim_time_min: float = 0.0
        self._wall_clock_elapsed_sec: float = 0.0
        self._seq_counter: int = 0
        self._event_heap: list[tuple[float, int, SimulationEvent]] = []
        self._graph: DhakaRoadGraph = DhakaRoadGraph()
        self._emergencies: dict[str, EmergencyRequest] = {}
        self._vehicles: dict[str, Vehicle] = {}
        self._rescue_teams: dict[str, RescueTeam] = {}
        self._hospitals: dict[str, Hospital] = {}
        self._active_allocations: dict[str, list[AllocationResult]] = {}
        self._completed_allocations: list[AllocationResult] = []
        self._event_log: list[EventLogEntry] = []
        self._snapshots: list[SimulationSnapshot] = []
        self._auto_event_counter: int = 1

        self.reset()

    # --- Properties ---

    @property
    def status(self) -> SimulationStatus:
        return self._status

    @property
    def sim_time_min(self) -> float:
        return self._sim_time_min

    @property
    def wall_clock_elapsed_sec(self) -> float:
        return self._wall_clock_elapsed_sec

    @property
    def speed_multiplier(self) -> float:
        return self._speed_multiplier

    @property
    def graph(self) -> DhakaRoadGraph:
        return self._graph

    @property
    def emergencies(self) -> dict[str, EmergencyRequest]:
        return self._emergencies

    @property
    def vehicles(self) -> dict[str, Vehicle]:
        return self._vehicles

    @property
    def rescue_teams(self) -> dict[str, RescueTeam]:
        return self._rescue_teams

    @property
    def hospitals(self) -> dict[str, Hospital]:
        return self._hospitals

    @property
    def active_allocations(self) -> dict[str, list[AllocationResult]]:
        return {k: list(v) for k, v in self._active_allocations.items()}

    @property
    def completed_allocations(self) -> list[AllocationResult]:
        return list(self._completed_allocations)

    @property
    def event_log(self) -> list[EventLogEntry]:
        return list(self._event_log)

    @property
    def snapshots(self) -> list[SimulationSnapshot]:
        return list(self._snapshots)

    # --- Simulation Controls ---

    def set_speed(self, speed_multiplier: float) -> None:
        if speed_multiplier <= 0.0:
            raise SimulationError(f"speed_multiplier must be > 0, got {speed_multiplier}.")
        self._speed_multiplier = speed_multiplier

    def reset(self) -> None:
        """Reset simulation clock, graph, entities, queues, and logs to initial state."""
        ds = deepcopy(self._base_dataset)
        self._graph = DhakaRoadGraph.from_dataset(ds)
        self._emergencies = {e.emergency_id: e for e in ds.emergencies}
        self._vehicles = {v.resource_id: v for v in ds.vehicles}
        self._rescue_teams = {t.resource_id: t for t in ds.rescue_teams}
        self._hospitals = {h.hospital_id: h for h in ds.hospitals}
        self._active_allocations = {}
        self._completed_allocations = []
        self._event_log = []
        self._snapshots = []
        self._event_heap = []
        self._seq_counter = 0
        self._auto_event_counter = 1
        self._sim_time_min = 0.0
        self._wall_clock_elapsed_sec = 0.0
        self._status = SimulationStatus.IDLE
        self._oracle = GraphTravelOracle(
            self._graph,
            algorithm=self._config.allocation_config.route_algorithm,
            metric=self._config.allocation_config.route_metric,
            enable_cache=True,
        )

        for ev in self._base_events:
            self.schedule_event(ev)

        self._record_snapshot()

    def start(self) -> None:
        """Start simulation execution and perform initial t=0 allocation wave."""
        if self._status == SimulationStatus.COMPLETED:
            raise SimulationError("Simulation already completed; call reset() before restarting.")
        t0 = time.perf_counter()
        self._status = SimulationStatus.RUNNING
        self._process_due_events(up_to_time=self._sim_time_min)
        self._reallocate_pending(reason="Initial simulation start allocation")
        self._record_snapshot()
        self._wall_clock_elapsed_sec += time.perf_counter() - t0

    def pause(self) -> None:
        if self._status == SimulationStatus.RUNNING:
            self._status = SimulationStatus.PAUSED

    def resume(self) -> None:
        if self._status == SimulationStatus.PAUSED:
            self._status = SimulationStatus.RUNNING

    def schedule_event(self, event: SimulationEvent) -> None:
        """Enqueue an event into the chronological min-heap."""
        if event.time_min < self._sim_time_min - 1e-9:
            raise SimulationError(
                f"Cannot schedule event {event.event_id} in the past "
                f"({event.time_min} < current {self._sim_time_min})."
            )
        self._seq_counter += 1
        heapq.heappush(self._event_heap, (event.time_min, self._seq_counter, event))

    def schedule_events(self, events: list[SimulationEvent] | tuple[SimulationEvent, ...]) -> None:
        for ev in events:
            self.schedule_event(ev)

    def step(self, dt_min: float | None = None, *, apply_speed: bool = False) -> SimulationSnapshot:
        """Advance simulation time by one discrete step and process due events."""
        if self._status == SimulationStatus.IDLE:
            self.start()
            return self._snapshots[-1]
        if self._status == SimulationStatus.PAUSED:
            raise SimulationError("Cannot step while simulation is PAUSED; call resume() first.")
        if self._status == SimulationStatus.COMPLETED:
            return self._snapshots[-1]

        t0 = time.perf_counter()
        base_dt = dt_min if dt_min is not None else self._config.default_step_minutes
        if base_dt <= 0.0:
            raise SimulationError("Step duration dt_min must be > 0.")

        effective_dt = base_dt * (self._speed_multiplier if apply_speed else 1.0)
        target_time = min(self._config.horizon_minutes, self._sim_time_min + effective_dt)
        self._advance_to_time(target_time)

        if self._sim_time_min >= self._config.horizon_minutes - 1e-9:
            self._status = SimulationStatus.COMPLETED

        self._record_snapshot()
        self._wall_clock_elapsed_sec += time.perf_counter() - t0
        return self._snapshots[-1]

    def step_next_event(self) -> SimulationSnapshot:
        """Advance simulation clock directly to the next scheduled event timestamp."""
        if self._status == SimulationStatus.IDLE:
            self.start()
        if self._status == SimulationStatus.PAUSED:
            raise SimulationError("Cannot step while simulation is PAUSED; call resume() first.")
        if self._status == SimulationStatus.COMPLETED:
            return self._snapshots[-1]

        t0 = time.perf_counter()
        if not self._event_heap:
            self._advance_to_time(self._config.horizon_minutes)
            self._status = SimulationStatus.COMPLETED
        else:
            next_t = min(self._config.horizon_minutes, self._event_heap[0][0])
            self._advance_to_time(next_t)
            if self._sim_time_min >= self._config.horizon_minutes - 1e-9 and not self._event_heap:
                self._status = SimulationStatus.COMPLETED

        self._record_snapshot()
        self._wall_clock_elapsed_sec += time.perf_counter() - t0
        return self._snapshots[-1]

    def run_to_end(self) -> list[SimulationSnapshot]:
        """Execute simulation steps until horizon_minutes or paused."""
        if self._status == SimulationStatus.IDLE:
            self.start()
        while self._status == SimulationStatus.RUNNING:
            self.step()
        return self.snapshots

    # --- Internal Chronological Processing & Reallocation ---

    def _advance_to_time(self, target_time: float) -> None:
        while True:
            # Find earliest due event, assignment completion, or scheduled emergency arrival <= target_time
            next_completion = self._earliest_completion_time()
            next_event_t = self._event_heap[0][0] if self._event_heap else float("inf")
            has_free_fleet = any(
                v.status == ResourceStatus.AVAILABLE for v in self._vehicles.values()
            ) and any(
                t.status == ResourceStatus.AVAILABLE for t in self._rescue_teams.values()
            )
            next_arrival = (
                min(
                    (
                        e.created_at_min
                        for e in self._emergencies.values()
                        if e.status == EmergencyStatus.PENDING
                        and e.created_at_min > self._sim_time_min + 1e-9
                    ),
                    default=float("inf"),
                )
                if has_free_fleet
                else float("inf")
            )
            earliest = min(next_completion, next_event_t, next_arrival)

            if earliest > target_time + 1e-9:
                break

            self._sim_time_min = max(self._sim_time_min, earliest)
            if next_completion <= min(next_event_t, next_arrival) + 1e-9:
                self._complete_due_assignments(self._sim_time_min)
            elif next_event_t <= next_arrival + 1e-9:
                self._process_due_events(up_to_time=self._sim_time_min)
            else:
                self._reallocate_pending(
                    reason=f"Scheduled emergency arrival(s) at t={self._sim_time_min:.1f}m"
                )

        self._sim_time_min = max(self._sim_time_min, target_time)
        if self._has_waiting_emergencies():
            self._reallocate_pending(reason=f"Step check at t={self._sim_time_min:.1f}m")

    def _earliest_completion_time(self) -> float:
        if not self._active_allocations:
            return float("inf")
        return min(
            max(rec.completion_time_min for rec in recs)
            for recs in self._active_allocations.values()
        )

    def _process_due_events(self, up_to_time: float) -> None:
        while self._event_heap and self._event_heap[0][0] <= up_to_time + 1e-9:
            ev_time, _, event = heapq.heappop(self._event_heap)
            self._sim_time_min = max(self._sim_time_min, ev_time)
            self._handle_event(event)

    def _capture_state_summary(self) -> dict[str, object]:
        return {
            "sim_time_min": round(self._sim_time_min, 3),
            "pending": sum(1 for e in self._emergencies.values() if e.status == EmergencyStatus.PENDING),
            "assigned": len(self._active_allocations),
            "completed": sum(1 for e in self._emergencies.values() if e.status == EmergencyStatus.COMPLETED),
            "cancelled": sum(1 for e in self._emergencies.values() if e.status == EmergencyStatus.CANCELLED),
            "available_vehicles": sum(
                1 for v in self._vehicles.values() if v.status == ResourceStatus.AVAILABLE
            ),
            "available_teams": sum(
                1 for t in self._rescue_teams.values() if t.status == ResourceStatus.AVAILABLE
            ),
            "blocked_edges": len(self._graph.blocked_edges()),
            "total_available_beds": sum(h.available_beds for h in self._hospitals.values()),
        }

    def _handle_event(self, event: SimulationEvent) -> None:
        prev_state = self._capture_state_summary()
        affected_resources: list[str] = []
        allocation_changes: list[str] = []
        reallocation_reason: str | None = None
        should_reallocate = False
        etype = event.event_type
        payload = event.payload

        if etype == EventType.NEW_EMERGENCY:
            emg = payload.get("emergency")
            if not isinstance(emg, EmergencyRequest):
                raise SimulationError("NEW_EMERGENCY payload must contain an EmergencyRequest under 'emergency'.")
            if emg.emergency_id in self._emergencies:
                raise SimulationError(f"Duplicate emergency_id in simulation: {emg.emergency_id!r}")
            self._emergencies[emg.emergency_id] = deepcopy(emg)
            self._graph.register_emergency(self._emergencies[emg.emergency_id])
            affected_resources.append(emg.emergency_id)
            reallocation_reason = f"New emergency {emg.emergency_id} arrived"
            should_reallocate = True

        elif etype == EventType.ROAD_BLOCKED:
            u = str(payload["u"])
            v = str(payload["v"])
            both = bool(payload.get("both_directions", True))
            reason = str(payload.get("reason", event.description))
            self._graph.block_road(u, v, reason=reason, both_directions=both)
            self._oracle.clear_cache()
            affected_resources.append(f"{u}->{v}")

            impacted_eids = [
                eid
                for eid, recs in self._active_allocations.items()
                if any(
                    _path_uses_edge(r.to_scene_path, u, v, both)
                    or _path_uses_edge(r.to_hospital_path, u, v, both)
                    for r in recs
                )
            ]
            for eid in impacted_eids:
                recalculated, msg = self._recalculate_or_release_assignment(eid)
                allocation_changes.append(msg)
                if not recalculated:
                    should_reallocate = True
            if impacted_eids:
                reallocation_reason = f"Road {u}->{v} blocked ({reason}); affected={impacted_eids}"

        elif etype == EventType.ROAD_REOPENED:
            u = str(payload["u"])
            v = str(payload["v"])
            both = bool(payload.get("both_directions", True))
            self._graph.reopen_road(u, v, both_directions=both)
            self._oracle.clear_cache()
            affected_resources.append(f"{u}->{v}")
            if self._has_waiting_emergencies():
                reallocation_reason = f"Road {u}->{v} reopened; retrying waiting emergencies"
                should_reallocate = True

        elif etype in (EventType.VEHICLE_BREAKDOWN, EventType.VEHICLE_FAILED):
            vid = str(payload["vehicle_id"])
            if vid not in self._vehicles:
                raise SimulationError(f"Unknown vehicle_id in breakdown event: {vid!r}")
            veh = self._vehicles[vid]
            affected_resources.append(vid)
            assigned_eid = veh.current_assignment
            veh.status = ResourceStatus.FAILED
            veh.current_assignment = None

            if assigned_eid and assigned_eid in self._active_allocations:
                released_msg = self._release_active_emergency(
                    assigned_eid, exclude_failed_vehicle=vid
                )
                allocation_changes.append(released_msg)
                reallocation_reason = f"Vehicle {vid} broke down while serving {assigned_eid}"
                should_reallocate = True

        elif etype in (EventType.VEHICLE_AVAILABLE, EventType.VEHICLE_RECOVERED):
            vid = str(payload["vehicle_id"])
            if vid not in self._vehicles:
                raise SimulationError(f"Unknown vehicle_id in available event: {vid!r}")
            veh = self._vehicles[vid]
            veh.status = ResourceStatus.AVAILABLE
            veh.current_assignment = None
            veh.available_at_min = self._sim_time_min
            if "node_id" in payload and payload["node_id"]:
                node = self._graph.get_node(str(payload["node_id"]))
                veh.current_node = node.node_id
                veh.lat = node.lat
                veh.lon = node.lon
            affected_resources.append(vid)
            if self._has_waiting_emergencies():
                reallocation_reason = f"Vehicle {vid} became available"
                should_reallocate = True

        elif etype == EventType.TEAM_UNAVAILABLE:
            tid = str(payload["team_id"])
            if tid not in self._rescue_teams:
                raise SimulationError(f"Unknown team_id in TEAM_UNAVAILABLE event: {tid!r}")
            team = self._rescue_teams[tid]
            affected_resources.append(tid)
            assigned_eid = team.current_assignment
            team.status = ResourceStatus.FAILED
            team.current_assignment = None

            if assigned_eid and assigned_eid in self._active_allocations:
                released_msg = self._release_active_emergency(
                    assigned_eid, exclude_failed_team=tid
                )
                allocation_changes.append(released_msg)
                reallocation_reason = f"RescueTeam {tid} became unavailable during {assigned_eid}"
                should_reallocate = True

        elif etype == EventType.HOSPITAL_CAPACITY_CHANGED:
            hid = str(payload["hospital_id"])
            if hid not in self._hospitals:
                raise SimulationError(f"Unknown hospital_id in capacity change: {hid!r}")
            hosp = self._hospitals[hid]
            affected_resources.append(hid)

            if "is_operational" in payload:
                hosp.is_operational = bool(payload["is_operational"])
            if "available_beds" in payload:
                hosp.available_beds = max(0, min(hosp.total_beds, int(payload["available_beds"])))
            elif "bed_delta" in payload:
                hosp.available_beds = max(
                    0, min(hosp.total_beds, hosp.available_beds + int(payload["bed_delta"]))
                )
            if "available_icu_beds" in payload:
                hosp.available_icu_beds = max(
                    0, min(hosp.total_icu_beds, int(payload["available_icu_beds"]))
                )
            elif "icu_delta" in payload:
                hosp.available_icu_beds = max(
                    0, min(hosp.total_icu_beds, hosp.available_icu_beds + int(payload["icu_delta"]))
                )

            # If hospital became non-operational, evict active incoming emergencies cleanly
            if not hosp.is_operational:
                impacted = [
                    eid
                    for eid, recs in self._active_allocations.items()
                    if any(r.hospital_id == hid for r in recs)
                ]
                for eid in impacted:
                    allocation_changes.append(self._release_active_emergency(eid))
                    should_reallocate = True
                if impacted:
                    reallocation_reason = f"Hospital {hid} closed; reallocated {impacted}"
            elif self._has_waiting_emergencies():
                reallocation_reason = f"Hospital {hid} capacity updated"
                should_reallocate = True

        elif etype == EventType.EMERGENCY_CANCELLED:
            eid = str(payload["emergency_id"])
            if eid not in self._emergencies:
                raise SimulationError(f"Unknown emergency_id in cancellation: {eid!r}")
            emg = self._emergencies[eid]
            affected_resources.append(eid)
            if emg.status == EmergencyStatus.COMPLETED:
                allocation_changes.append(f"Ignored cancellation for already-completed {eid}")
            else:
                if eid in self._active_allocations:
                    allocation_changes.append(self._release_active_emergency(eid, mark_pending=False))
                    should_reallocate = True
                    reallocation_reason = f"Emergency {eid} cancelled; freed resources"
                emg.status = EmergencyStatus.CANCELLED

        elif etype in (EventType.ASSIGNMENT_COMPLETED, EventType.EMERGENCY_COMPLETED):
            eid = str(payload["emergency_id"])
            if eid in self._active_allocations:
                msg = self._finalize_completed_emergency(eid)
                allocation_changes.append(msg)
                affected_resources.append(eid)
                reallocation_reason = f"Emergency {eid} completed; freed fleet"
                should_reallocate = self._has_waiting_emergencies()

        if should_reallocate:
            new_changes = self._reallocate_pending(
                reason=reallocation_reason or event.description
            )
            allocation_changes.extend(new_changes)

        new_state = self._capture_state_summary()
        self._event_log.append(
            EventLogEntry(
                event_id=event.event_id,
                time_min=round(self._sim_time_min, 4),
                wall_clock_sec=round(self._wall_clock_elapsed_sec, 6),
                event_type=etype,
                description=event.description,
                previous_state=prev_state,
                new_state=new_state,
                affected_resources=tuple(affected_resources),
                allocation_changes=tuple(allocation_changes),
                reallocation_reason=reallocation_reason,
            )
        )

    def _complete_due_assignments(self, up_to_time: float) -> None:
        due_eids = [
            eid
            for eid, recs in self._active_allocations.items()
            if max(r.completion_time_min for r in recs) <= up_to_time + 1e-9
        ]
        due_eids.sort()
        for eid in due_eids:
            prev_state = self._capture_state_summary()
            msg = self._finalize_completed_emergency(eid)
            alloc_changes = [msg]
            reallocated = False
            if self._has_waiting_emergencies():
                new_changes = self._reallocate_pending(
                    reason=f"Resources freed by completion of {eid}"
                )
                alloc_changes.extend(new_changes)
                reallocated = True
            new_state = self._capture_state_summary()
            self._event_log.append(
                EventLogEntry(
                    event_id=f"AUTO_DONE_{self._auto_event_counter:04d}",
                    time_min=round(self._sim_time_min, 4),
                    wall_clock_sec=round(self._wall_clock_elapsed_sec, 6),
                    event_type=EventType.ASSIGNMENT_COMPLETED,
                    description=f"Completed emergency {eid}",
                    previous_state=prev_state,
                    new_state=new_state,
                    affected_resources=(eid,),
                    allocation_changes=tuple(alloc_changes),
                    reallocation_reason=f"Completed {eid}" if reallocated else None,
                )
            )
            self._auto_event_counter += 1

    def _recalculate_or_release_assignment(self, eid: str) -> tuple[bool, str]:
        """Recalculate affected routes on blockage; preserve if still hard-valid else release."""
        recs = self._active_allocations[eid]
        emg = self._emergencies[eid]
        cfg = self._config.allocation_config

        updated_recs: list[AllocationResult] = []
        for rec in recs:
            veh = self._vehicles[rec.vehicle_id]
            team = self._rescue_teams[rec.team_id]
            to_scene = find_route(
                self._graph,
                veh.current_node,
                emg.location_node,
                algorithm=cfg.route_algorithm,
                metric=cfg.route_metric,
                vehicle_type=veh.resource_type,
            )
            if not to_scene.found:
                msg = self._release_active_emergency(eid)
                return False, f"{msg} (reroute unreachable)"

            new_arrival = rec.dispatch_time_min + _vehicle_effective_time(
                to_scene.total_time_min, veh
            )
            if new_arrival > emg.deadline_min + 1e-6:
                msg = self._release_active_emergency(eid)
                return False, f"{msg} (reroute misses deadline {emg.deadline_min:.1f}m)"

            to_hosp_path: tuple[str, ...] = ()
            hosp_dist = 0.0
            hosp_time = 0.0
            if rec.hospital_id is not None:
                hosp = self._hospitals[rec.hospital_id]
                to_hosp = find_route(
                    self._graph,
                    emg.location_node,
                    hosp.node_id,
                    algorithm=cfg.route_algorithm,
                    metric=cfg.route_metric,
                    vehicle_type=veh.resource_type,
                )
                if not to_hosp.found:
                    msg = self._release_active_emergency(eid)
                    return False, f"{msg} (hospital route unreachable)"
                to_hosp_path = to_hosp.path
                hosp_dist = to_hosp.total_distance_km
                hosp_time = _vehicle_effective_time(to_hosp.total_time_min, veh)

            total_dist = to_scene.total_distance_km + hosp_dist
            if total_dist > veh.max_range_km + 1e-6:
                msg = self._release_active_emergency(eid)
                return False, f"{msg} (reroute exceeds range)"

            new_completion = new_arrival + emg.service_duration_min + hosp_time
            new_cost = veh.fixed_dispatch_cost + total_dist * veh.operating_cost + (
                ((new_completion - rec.dispatch_time_min) / 60.0) * team.operating_cost
            )
            updated_recs.append(
                replace(
                    rec,
                    to_scene_path=to_scene.path,
                    to_hospital_path=to_hosp_path,
                    arrival_time_min=round(new_arrival, 4),
                    completion_time_min=round(new_completion, 4),
                    total_distance_km=round(total_dist, 4),
                    operating_cost=round(new_cost, 4),
                )
            )

        self._active_allocations[eid] = updated_recs
        return True, f"Rerouted active emergency {eid} cleanly without violating constraints"

    def _release_active_emergency(
        self,
        eid: str,
        *,
        exclude_failed_vehicle: str | None = None,
        exclude_failed_team: str | None = None,
        mark_pending: bool = True,
    ) -> str:
        recs = self._active_allocations.pop(eid, [])
        emg = self._emergencies[eid]

        released_hosp = False
        for rec in recs:
            if rec.vehicle_id != exclude_failed_vehicle:
                veh = self._vehicles[rec.vehicle_id]
                if veh.status != ResourceStatus.FAILED:
                    veh.status = ResourceStatus.AVAILABLE
                    veh.current_assignment = None
            if rec.team_id != exclude_failed_team:
                team = self._rescue_teams[rec.team_id]
                if team.status != ResourceStatus.FAILED:
                    team.status = ResourceStatus.AVAILABLE
                    team.current_assignment = None
            if rec.hospital_id and not released_hosp:
                self._hospital_engine.release_capacity(self._hospitals[rec.hospital_id], emg)
                released_hosp = True

        if mark_pending:
            emg.status = (
                EmergencyStatus.FAILED
                if self._sim_time_min > emg.deadline_min
                else EmergencyStatus.PENDING
            )
        return f"Released active assignment for {eid} (status={emg.status.value})"

    def _finalize_completed_emergency(self, eid: str) -> str:
        recs = self._active_allocations.pop(eid, [])
        emg = self._emergencies[eid]
        emg.status = EmergencyStatus.COMPLETED

        for rec in recs:
            self._completed_allocations.append(rec)
            end_node_id = (
                self._hospitals[rec.hospital_id].node_id
                if rec.hospital_id
                else emg.location_node
            )
            end_node = self._graph.get_node(end_node_id)

            veh = self._vehicles[rec.vehicle_id]
            if veh.status != ResourceStatus.FAILED:
                veh.status = ResourceStatus.AVAILABLE
                veh.current_assignment = None
                veh.available_at_min = self._sim_time_min
                veh.current_node = end_node.node_id
                veh.lat = end_node.lat
                veh.lon = end_node.lon

            team = self._rescue_teams[rec.team_id]
            if team.status != ResourceStatus.FAILED:
                team.status = ResourceStatus.AVAILABLE
                team.current_assignment = None
                team.available_at_min = self._sim_time_min
                team.current_node = end_node.node_id
                team.lat = end_node.lat
                team.lon = end_node.lon

        return f"Finalized {eid} completion; freed {len(recs)} dispatch slot(s)"

    def _has_waiting_emergencies(self) -> bool:
        return any(
            e.status in (EmergencyStatus.PENDING, EmergencyStatus.UNASSIGNABLE)
            and e.created_at_min <= self._sim_time_min + 1e-9
            for e in self._emergencies.values()
        )

    def _reallocate_pending(self, *, reason: str) -> list[str]:
        """Allocate waiting emergencies using ONLY currently AVAILABLE resources."""
        waiting = [
            e
            for e in self._emergencies.values()
            if e.status in (EmergencyStatus.PENDING, EmergencyStatus.UNASSIGNABLE)
            and e.created_at_min <= self._sim_time_min + 1e-9
        ]
        if not waiting:
            return []

        # Mark expired waiting emergencies as FAILED honestly
        still_eligible: list[EmergencyRequest] = []
        changes: list[str] = []
        for emg in waiting:
            if self._sim_time_min > emg.deadline_min:
                emg.status = EmergencyStatus.FAILED
                changes.append(f"Emergency {emg.emergency_id} missed deadline ({emg.deadline_min:.1f}m)")
            else:
                still_eligible.append(emg)

        if not still_eligible:
            return changes

        avail_vehicles = [
            v for v in self._vehicles.values() if v.status == ResourceStatus.AVAILABLE
        ]
        avail_teams = [
            t for t in self._rescue_teams.values() if t.status == ResourceStatus.AVAILABLE
        ]
        if not avail_vehicles or not avail_teams:
            return changes

        # Snapshot pre-allocation available resources for independent validation
        pre_vehs_snapshot = [replace(v) for v in avail_vehicles]
        pre_teams_snapshot = [replace(t) for t in avail_teams]
        pre_hosps_snapshot = [replace(h) for h in self._hospitals.values()]

        alloc_cfg = replace(
            self._config.allocation_config,
            allow_partial_priority_allocation=True,
            mutate_resource_state=False,
        )
        outcome = ResourceAllocationEngine(alloc_cfg).allocate(
            emergencies=still_eligible,
            vehicles=avail_vehicles,
            rescue_teams=avail_teams,
            hospitals=list(self._hospitals.values()),
            graph=self._graph,
            current_time_min=self._sim_time_min,
            travel_oracle=self._oracle,
            include_hospital_recommendations=False,
        )

        if not outcome.plan.results:
            return changes

        # Independently validate new allocations against pre-allocation snapshots
        check = IndependentConstraintValidator().validate_plan(
            results=outcome.plan.results,
            emergencies=still_eligible,
            vehicles=pre_vehs_snapshot,
            rescue_teams=pre_teams_snapshot,
            hospitals=pre_hosps_snapshot,
            travel_oracle=self._oracle,
            current_time_min=self._sim_time_min,
            require_complete_coverage=False,
            allow_multi_trip=False,
        )
        if not check.is_valid:
            logger.error("Rejected unsafe reallocation plan: %s", check.violations)
            return changes

        # Commit validated new allocations to live simulation state
        committed_hosps: set[str] = set()
        for rec in outcome.plan.results:
            eid = rec.emergency_id
            emg = self._emergencies[eid]
            veh = self._vehicles[rec.vehicle_id]
            team = self._rescue_teams[rec.team_id]

            # Double guard against busy resource re-assignment
            if veh.status != ResourceStatus.AVAILABLE or team.status != ResourceStatus.AVAILABLE:
                raise SimulationError(
                    f"Busy resource guard triggered during commit: {veh.resource_id}, {team.resource_id}"
                )

            veh.status = ResourceStatus.DISPATCHED
            veh.current_assignment = eid
            team.status = ResourceStatus.DISPATCHED
            team.current_assignment = eid
            emg.status = EmergencyStatus.ASSIGNED
            self._active_allocations.setdefault(eid, []).append(rec)

            if rec.hospital_id and eid not in committed_hosps:
                self._hospital_engine.reserve_capacity(self._hospitals[rec.hospital_id], emg)
                committed_hosps.add(eid)

        changes.append(
            f"Allocated {len(outcome.assigned_emergencies)} emergency(ies) ({reason}); "
            f"{len(outcome.pending_emergencies)} still pending"
        )
        return changes

    def _record_snapshot(self) -> None:
        self._snapshots.append(
            SimulationSnapshot(
                time_min=round(self._sim_time_min, 4),
                pending_count=sum(
                    1 for e in self._emergencies.values() if e.status == EmergencyStatus.PENDING
                ),
                active_count=len(self._active_allocations),
                completed_count=sum(
                    1 for e in self._emergencies.values() if e.status == EmergencyStatus.COMPLETED
                ),
                cancelled_count=sum(
                    1 for e in self._emergencies.values() if e.status == EmergencyStatus.CANCELLED
                ),
                unassignable_count=sum(
                    1
                    for e in self._emergencies.values()
                    if e.status in (EmergencyStatus.FAILED, EmergencyStatus.UNASSIGNABLE)
                ),
                available_vehicles=sum(
                    1 for v in self._vehicles.values() if v.status == ResourceStatus.AVAILABLE
                ),
                failed_vehicles=sum(
                    1 for v in self._vehicles.values() if v.status == ResourceStatus.FAILED
                ),
                blocked_edges=len(self._graph.blocked_edges()),
                total_available_beds=sum(h.available_beds for h in self._hospitals.values()),
            )
        )

    def validate_simulation_history(self) -> ValidationReport:
        """Audit all completed + active allocations for non-overlapping multi-trip integrity."""
        all_records = list(self._completed_allocations)
        for recs in self._active_allocations.values():
            all_records.extend(recs)

        # Ensure no vehicle/team has overlapping [dispatch_time_min, completion_time_min] intervals
        violations: list[str] = []
        for label, attr in (("Vehicle", "vehicle_id"), ("RescueTeam", "team_id")):
            by_res: dict[str, dict[str, tuple[float, float]]] = {}
            for rec in all_records:
                rid = getattr(rec, attr)
                eid = rec.emergency_id
                cur = by_res.setdefault(rid, {})
                if eid not in cur:
                    cur[eid] = (rec.dispatch_time_min, rec.completion_time_min)
                else:
                    s0, e0 = cur[eid]
                    cur[eid] = (min(s0, rec.dispatch_time_min), max(e0, rec.completion_time_min))
            for rid, emg_ivs in by_res.items():
                sorted_ivs = sorted(
                    ((s, e, eid) for eid, (s, e) in emg_ivs.items()),
                    key=lambda x: (x[0], x[1]),
                )
                for i in range(len(sorted_ivs) - 1):
                    s1, e1, eid1 = sorted_ivs[i]
                    s2, e2, eid2 = sorted_ivs[i + 1]
                    if s2 < e1 - 1e-6:
                        violations.append(
                            f"{label} {rid} overlapped across {eid1} [{s1:.2f},{e1:.2f}] "
                            f"and {eid2} [{s2:.2f},{e2:.2f}]."
                        )

        return ValidationReport(
            is_valid=len(violations) == 0,
            violations=tuple(violations),
            checked_assignments=len(all_records),
        )
