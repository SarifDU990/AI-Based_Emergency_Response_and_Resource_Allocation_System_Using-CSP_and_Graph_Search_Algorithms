"""CSP formulation builder: variables, compatible domains, and hard constraints."""

from dataclasses import dataclass
from typing import Protocol

from config.weights import PriorityWeights
from core.csp.model import (
    BinaryConstraint,
    CSPProblem,
    CSPVariable,
    GlobalConstraint,
    InfeasibilityReport,
    UnaryConstraint,
    VariableKind,
)
from core.csp.objective import compute_emergency_priority
from core.models import (
    EmergencyRequest,
    Hospital,
    RescueTeam,
    ResourceStatus,
    Vehicle,
    VehicleType,
)


@dataclass(frozen=True)
class RouteTravelInfo:
    """Routing oracle response between two nodes for a given vehicle type."""

    reachable: bool
    distance_km: float
    travel_time_min: float
    path: tuple[str, ...] = ()


class TravelOracle(Protocol):
    """Protocol decoupling CSP formulation from concrete pathfinding implementations."""

    def query_route(
        self,
        origin_node: str,
        dest_node: str,
        vehicle_type: VehicleType | None = None,
    ) -> RouteTravelInfo:
        ...


class MatrixTravelOracle:
    """Deterministic lookup-table TravelOracle for tests and precomputed matrices."""

    def __init__(
        self,
        routes: dict[tuple[str, str, VehicleType | None], RouteTravelInfo]
        | dict[tuple[str, str], RouteTravelInfo],
    ) -> None:
        self._routes: dict[tuple[str, str, VehicleType | None], RouteTravelInfo] = {}
        for key, info in routes.items():
            if len(key) == 2:
                u, v = key
                self._routes[(u, v, None)] = info
            else:
                self._routes[key] = info  # type: ignore[index]

    def query_route(
        self,
        origin_node: str,
        dest_node: str,
        vehicle_type: VehicleType | None = None,
    ) -> RouteTravelInfo:
        if origin_node == dest_node:
            return RouteTravelInfo(
                reachable=True,
                distance_km=0.0,
                travel_time_min=0.0,
                path=(origin_node,),
            )
        if (origin_node, dest_node, vehicle_type) in self._routes:
            return self._routes[(origin_node, dest_node, vehicle_type)]
        if (origin_node, dest_node, None) in self._routes:
            return self._routes[(origin_node, dest_node, None)]
        return RouteTravelInfo(reachable=False, distance_km=float("inf"), travel_time_min=float("inf"))


def vehicle_var_id(emergency_id: str, slot_idx: int) -> str:
    return f"VEH::{emergency_id}::{slot_idx}"


def team_var_id(emergency_id: str, slot_idx: int) -> str:
    return f"TEAM::{emergency_id}::{slot_idx}"


def hospital_var_id(emergency_id: str) -> str:
    return f"HOSP::{emergency_id}"


def _vehicle_effective_time(travel_time_min: float, vehicle: Vehicle) -> float:
    return travel_time_min / max(0.1, vehicle.speed_multiplier)


def _beds_required(emergency: EmergencyRequest) -> int:
    return max(1, emergency.affected_people) if emergency.requires_hospital else 0


class CSPFormulationBuilder:
    """Translates domain entities and road routing into a formal CSPProblem."""

    def __init__(self, priority_weights: PriorityWeights | None = None) -> None:
        self._priority_weights = priority_weights or PriorityWeights()

    def build(
        self,
        *,
        emergencies: list[EmergencyRequest],
        vehicles: list[Vehicle],
        rescue_teams: list[RescueTeam],
        hospitals: list[Hospital],
        travel_oracle: TravelOracle,
        current_time_min: float = 0.0,
        populate_filtered_domains: bool = True,
    ) -> CSPProblem:
        """Build CSP variables, domains, unary/binary/global constraints, and diagnostics."""
        emg_map = {e.emergency_id: e for e in emergencies}
        veh_map = {v.resource_id: v for v in vehicles}
        team_map = {t.resource_id: t for t in rescue_teams}
        hosp_map = {h.hospital_id: h for h in hospitals}

        for emg in emergencies:
            emg.priority_score = compute_emergency_priority(
                emg, current_time_min=current_time_min, weights=self._priority_weights
            )

        ordered_emergencies = sorted(
            emergencies,
            key=lambda e: (-e.priority_score, e.deadline_min, e.emergency_id),
        )

        variables: dict[str, CSPVariable] = {}
        unary_constraints: list[UnaryConstraint] = []
        binary_constraints: list[BinaryConstraint] = []
        global_constraints: list[GlobalConstraint] = []
        reasons_by_var: dict[str, tuple[str, ...]] = {}

        all_veh_ids = [v.resource_id for v in vehicles]
        all_team_ids = [t.resource_id for t in rescue_teams]
        all_hosp_ids = [h.hospital_id for h in hospitals]

        # 1. Variables, Domains & Unary Constraints
        for emg in ordered_emergencies:
            # --- Vehicle slot variables ---
            for slot in range(emg.required_vehicle_count):
                vid = vehicle_var_id(emg.emergency_id, slot)

                def _veh_unary(
                    resource_id: str,
                    _emg: EmergencyRequest = emg,
                ) -> bool:
                    v = veh_map[resource_id]
                    if v.status != ResourceStatus.AVAILABLE:
                        return False
                    if v.resource_type not in _emg.required_vehicle_types:
                        return False
                    if not _emg.required_vehicle_capabilities.issubset(v.capabilities):
                        return False
                    if _emg.required_vehicle_count == 1 and _emg.requires_hospital:
                        if v.capacity < _emg.affected_people:
                            return False
                    if _emg.required_team_count == 1 and v.personnel_capacity < _emg.min_team_size:
                        return False
                    route = travel_oracle.query_route(
                        v.current_node, _emg.location_node, v.resource_type
                    )
                    if not route.reachable:
                        return False
                    if route.distance_km > v.max_range_km:
                        return False
                    dispatch_start = max(current_time_min, v.available_at_min, _emg.created_at_min)
                    arrival = dispatch_start + _vehicle_effective_time(route.travel_time_min, v)
                    return arrival <= _emg.deadline_min

                unary_constraints.append(
                    UnaryConstraint(
                        constraint_id=f"UC_{vid}",
                        var_id=vid,
                        description="Vehicle type, capability, availability, capacity, reachability, deadline",
                        predicate=_veh_unary,
                    )
                )

                domain_vals = (
                    [x for x in all_veh_ids if _veh_unary(x)]
                    if populate_filtered_domains
                    else list(all_veh_ids)
                )
                variables[vid] = CSPVariable(
                    var_id=vid,
                    emergency_id=emg.emergency_id,
                    kind=VariableKind.VEHICLE,
                    slot_index=slot,
                    domain=domain_vals,
                    initial_domain=tuple(all_veh_ids),
                )
                if not domain_vals:
                    reasons_by_var[vid] = (
                        f"No AVAILABLE compatible vehicle within deadline {emg.deadline_min}m "
                        f"for {emg.emergency_id} ({emg.emergency_type.value}).",
                    )

            # --- Team slot variables ---
            for slot in range(emg.required_team_count):
                tid = team_var_id(emg.emergency_id, slot)

                def _team_unary(
                    resource_id: str,
                    _emg: EmergencyRequest = emg,
                ) -> bool:
                    t = team_map[resource_id]
                    if t.status != ResourceStatus.AVAILABLE:
                        return False
                    if t.resource_type != _emg.required_team_skill:
                        return False
                    if not _emg.required_team_capabilities.issubset(t.capabilities):
                        return False
                    if _emg.required_team_count == 1 and t.capacity < _emg.min_team_size:
                        return False
                    route = travel_oracle.query_route(t.current_node, _emg.location_node, None)
                    return route.reachable

                unary_constraints.append(
                    UnaryConstraint(
                        constraint_id=f"UC_{tid}",
                        var_id=tid,
                        description="Team skill, capability, availability, size, reachability",
                        predicate=_team_unary,
                    )
                )

                domain_vals = (
                    [x for x in all_team_ids if _team_unary(x)]
                    if populate_filtered_domains
                    else list(all_team_ids)
                )
                variables[tid] = CSPVariable(
                    var_id=tid,
                    emergency_id=emg.emergency_id,
                    kind=VariableKind.TEAM,
                    slot_index=slot,
                    domain=domain_vals,
                    initial_domain=tuple(all_team_ids),
                )
                if not domain_vals:
                    reasons_by_var[tid] = (
                        f"No AVAILABLE compatible {emg.required_team_skill.value} team "
                        f"for {emg.emergency_id}.",
                    )

            # --- Hospital variable (if hospital required) ---
            if emg.requires_hospital:
                hid_var = hospital_var_id(emg.emergency_id)
                beds_needed = _beds_required(emg)

                def _hosp_unary(
                    hosp_id: str,
                    _emg: EmergencyRequest = emg,
                    _beds: int = beds_needed,
                ) -> bool:
                    h = hosp_map[hosp_id]
                    if not h.is_operational:
                        return False
                    if h.available_beds < _beds:
                        return False
                    if _emg.required_hospital_capability not in h.supported_capabilities:
                        return False
                    if _emg.requires_icu and h.available_icu_beds < _beds:
                        return False
                    route = travel_oracle.query_route(_emg.location_node, h.node_id, None)
                    return route.reachable

                unary_constraints.append(
                    UnaryConstraint(
                        constraint_id=f"UC_{hid_var}",
                        var_id=hid_var,
                        description="Hospital operational, capability, ICU/bed sufficiency, reachability",
                        predicate=_hosp_unary,
                    )
                )

                domain_vals = (
                    [x for x in all_hosp_ids if _hosp_unary(x)]
                    if populate_filtered_domains
                    else list(all_hosp_ids)
                )
                variables[hid_var] = CSPVariable(
                    var_id=hid_var,
                    emergency_id=emg.emergency_id,
                    kind=VariableKind.HOSPITAL,
                    slot_index=0,
                    domain=domain_vals,
                    initial_domain=tuple(all_hosp_ids),
                )
                if not domain_vals:
                    reasons_by_var[hid_var] = (
                        f"No operational hospital with capability "
                        f"{emg.required_hospital_capability.value if emg.required_hospital_capability else 'N/A'} "
                        f"and {beds_needed} beds (ICU={emg.requires_icu}) reachable from {emg.location_node}.",
                    )

        # 2. Binary Constraints (within-emergency & cross-emergency exclusivity)
        for emg in ordered_emergencies:
            veh_vars = [vehicle_var_id(emg.emergency_id, s) for s in range(emg.required_vehicle_count)]
            team_vars = [team_var_id(emg.emergency_id, s) for s in range(emg.required_team_count)]

            # Distinct slots within multi-vehicle / multi-team emergency
            for i in range(len(veh_vars)):
                for j in range(i + 1, len(veh_vars)):
                    binary_constraints.append(
                        BinaryConstraint(
                            constraint_id=f"BC_DISTINCT_{veh_vars[i]}_{veh_vars[j]}",
                            var_a=veh_vars[i],
                            var_b=veh_vars[j],
                            description="Distinct vehicles for multi-vehicle emergency",
                            predicate=lambda va, vb: va != vb,
                        )
                    )
            for i in range(len(team_vars)):
                for j in range(i + 1, len(team_vars)):
                    binary_constraints.append(
                        BinaryConstraint(
                            constraint_id=f"BC_DISTINCT_{team_vars[i]}_{team_vars[j]}",
                            var_a=team_vars[i],
                            var_b=team_vars[j],
                            description="Distinct teams for multi-team emergency",
                            predicate=lambda ta, tb: ta != tb,
                        )
                    )

            # Vehicle-Team boarding compatibility (when counts align 1-to-1 or primary slot)
            for v_id in veh_vars:
                for t_id in team_vars:
                    if len(veh_vars) == 1 and len(team_vars) == 1:
                        binary_constraints.append(
                            BinaryConstraint(
                                constraint_id=f"BC_BOARD_{v_id}_{t_id}",
                                var_a=v_id,
                                var_b=t_id,
                                description="Vehicle personnel capacity >= assigned team size",
                                predicate=lambda vid, tid: veh_map[vid].personnel_capacity >= team_map[tid].capacity,
                            )
                        )

            # Vehicle-Hospital route & range compatibility
            if emg.requires_hospital:
                h_var = hospital_var_id(emg.emergency_id)
                for v_id in veh_vars:
                    def _veh_hosp_ok(
                        vid: str,
                        hid: str,
                        _emg: EmergencyRequest = emg,
                    ) -> bool:
                        v = veh_map[vid]
                        h = hosp_map[hid]
                        r1 = travel_oracle.query_route(v.current_node, _emg.location_node, v.resource_type)
                        r2 = travel_oracle.query_route(_emg.location_node, h.node_id, v.resource_type)
                        if not (r1.reachable and r2.reachable):
                            return False
                        return (r1.distance_km + r2.distance_km) <= v.max_range_km

                    binary_constraints.append(
                        BinaryConstraint(
                            constraint_id=f"BC_RANGE_{v_id}_{h_var}",
                            var_a=v_id,
                            var_b=h_var,
                            description="Vehicle-to-scene-to-hospital accessible & within vehicle max range",
                            predicate=_veh_hosp_ok,
                        )
                    )

        # Mutual exclusivity across all different emergencies: no simultaneous resource reuse
        all_veh_vars = [v.var_id for v in variables.values() if v.kind == VariableKind.VEHICLE]
        all_team_vars = [v.var_id for v in variables.values() if v.kind == VariableKind.TEAM]

        for i in range(len(all_veh_vars)):
            for j in range(i + 1, len(all_veh_vars)):
                va, vb = all_veh_vars[i], all_veh_vars[j]
                if variables[va].emergency_id != variables[vb].emergency_id:
                    binary_constraints.append(
                        BinaryConstraint(
                            constraint_id=f"BC_MUTEX_{va}_{vb}",
                            var_a=va,
                            var_b=vb,
                            description="No simultaneous reuse of the same vehicle across emergencies",
                            predicate=lambda a, b: a != b,
                        )
                    )

        for i in range(len(all_team_vars)):
            for j in range(i + 1, len(all_team_vars)):
                ta, tb = all_team_vars[i], all_team_vars[j]
                if variables[ta].emergency_id != variables[tb].emergency_id:
                    binary_constraints.append(
                        BinaryConstraint(
                            constraint_id=f"BC_MUTEX_{ta}_{tb}",
                            var_a=ta,
                            var_b=tb,
                            description="No simultaneous reuse of the same rescue team across emergencies",
                            predicate=lambda a, b: a != b,
                        )
                    )

        # 3. Global Constraints
        # 3a. Multi-vehicle / multi-team aggregate capacities
        for emg in ordered_emergencies:
            if emg.required_vehicle_count > 1 and emg.requires_hospital:
                scope = tuple(vehicle_var_id(emg.emergency_id, s) for s in range(emg.required_vehicle_count))

                def _agg_veh_cap(
                    assignment: dict[str, str],
                    _scope: tuple[str, ...] = scope,
                    _needed: int = emg.affected_people,
                    _eid: str = emg.emergency_id,
                ) -> tuple[bool, str | None]:
                    if not all(v in assignment for v in _scope):
                        return True, None
                    total_cap = sum(veh_map[assignment[v]].capacity for v in _scope)
                    if total_cap < _needed:
                        return False, (
                            f"Aggregate vehicle capacity {total_cap} < {_needed} affected people for {_eid}."
                        )
                    return True, None

                global_constraints.append(
                    GlobalConstraint(
                        constraint_id=f"GC_AGG_VEH_CAP_{emg.emergency_id}",
                        scope=scope,
                        kind="aggregate_vehicle_capacity",
                        description="Combined patient capacity across assigned vehicles meets affected_people",
                        evaluator=_agg_veh_cap,
                    )
                )

            if emg.required_team_count > 1:
                t_scope = tuple(team_var_id(emg.emergency_id, s) for s in range(emg.required_team_count))

                def _agg_team_cap(
                    assignment: dict[str, str],
                    _scope: tuple[str, ...] = t_scope,
                    _needed: int = emg.min_team_size,
                    _eid: str = emg.emergency_id,
                ) -> tuple[bool, str | None]:
                    if not all(t in assignment for t in _scope):
                        return True, None
                    total_sz = sum(team_map[assignment[t]].capacity for t in _scope)
                    if total_sz < _needed:
                        return False, f"Aggregate team size {total_sz} < {_needed} for {_eid}."
                    return True, None

                global_constraints.append(
                    GlobalConstraint(
                        constraint_id=f"GC_AGG_TEAM_CAP_{emg.emergency_id}",
                        scope=t_scope,
                        kind="aggregate_team_capacity",
                        description="Combined personnel across assigned rescue teams meets min_team_size",
                        evaluator=_agg_team_cap,
                    )
                )

        # 3b. Global Hospital Bed & ICU Capacity Conservation
        hosp_vars = tuple(v.var_id for v in variables.values() if v.kind == VariableKind.HOSPITAL)
        if hosp_vars:
            def _hospital_capacity_global(assignment: dict[str, str]) -> tuple[bool, str | None]:
                bed_usage: dict[str, int] = {}
                icu_usage: dict[str, int] = {}
                for h_var in hosp_vars:
                    if h_var not in assignment:
                        continue
                    hid = assignment[h_var]
                    eid = variables[h_var].emergency_id
                    emg = emg_map[eid]
                    needed = _beds_required(emg)
                    bed_usage[hid] = bed_usage.get(hid, 0) + needed
                    if emg.requires_icu:
                        icu_usage[hid] = icu_usage.get(hid, 0) + needed

                for hid, used in bed_usage.items():
                    if used > hosp_map[hid].available_beds:
                        return False, (
                            f"Hospital {hid} regular bed capacity exceeded: "
                            f"{used} > {hosp_map[hid].available_beds}."
                        )
                for hid, used_icu in icu_usage.items():
                    if used_icu > hosp_map[hid].available_icu_beds:
                        return False, (
                            f"Hospital {hid} ICU bed capacity exceeded: "
                            f"{used_icu} > {hosp_map[hid].available_icu_beds}."
                        )
                return True, None

            global_constraints.append(
                GlobalConstraint(
                    constraint_id="GC_HOSPITAL_BED_AND_ICU_CAPACITY",
                    scope=hosp_vars,
                    kind="hospital_capacity",
                    description="Total regular and ICU bed allocations per hospital <= available capacity",
                    evaluator=_hospital_capacity_global,
                )
            )

        # 4. Preliminary Infeasibility Diagnostics (never hides hard bottlenecks)
        resource_shortages: dict[str, int] = {}
        total_veh_demand = sum(e.required_vehicle_count for e in ordered_emergencies)
        avail_veh = sum(1 for v in vehicles if v.status == ResourceStatus.AVAILABLE)
        if total_veh_demand > avail_veh:
            resource_shortages["vehicle_slot_deficit"] = total_veh_demand - avail_veh

        total_team_demand = sum(e.required_team_count for e in ordered_emergencies)
        avail_teams = sum(1 for t in rescue_teams if t.status == ResourceStatus.AVAILABLE)
        if total_team_demand > avail_teams:
            resource_shortages["team_slot_deficit"] = total_team_demand - avail_teams

        hospital_shortages: dict[str, int] = {}
        total_bed_demand = sum(_beds_required(e) for e in ordered_emergencies)
        total_avail_beds = sum(h.available_beds for h in hospitals if h.is_operational)
        if total_bed_demand > total_avail_beds:
            hospital_shortages["total_bed_deficit"] = total_bed_demand - total_avail_beds

        total_icu_demand = sum(_beds_required(e) for e in ordered_emergencies if e.requires_icu)
        total_avail_icu = sum(h.available_icu_beds for h in hospitals if h.is_operational)
        if total_icu_demand > total_avail_icu:
            hospital_shortages["total_icu_deficit"] = total_icu_demand - total_avail_icu

        empty_vars = tuple(vid for vid, var in variables.items() if not var.domain)
        prelim_feasible = (
            len(empty_vars) == 0
            and len(resource_shortages) == 0
            and len(hospital_shortages) == 0
        )

        infeasibility_report = InfeasibilityReport(
            is_preliminary_feasible=prelim_feasible,
            empty_domain_vars=empty_vars,
            reasons_by_var=reasons_by_var,
            resource_shortages=resource_shortages,
            hospital_shortages=hospital_shortages,
        )

        return CSPProblem(
            emergencies=emg_map,
            vehicles=veh_map,
            rescue_teams=team_map,
            hospitals=hosp_map,
            variables=variables,
            unary_constraints=unary_constraints,
            binary_constraints=binary_constraints,
            global_constraints=global_constraints,
            infeasibility_report=infeasibility_report,
        )
