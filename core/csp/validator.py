"""Independent hard-constraint validator verifying every allocation from scratch."""

from core.csp.builder import TravelOracle, _beds_required, _vehicle_effective_time
from core.models import (
    AllocationResult,
    EmergencyRequest,
    Hospital,
    RescueTeam,
    ResourceStatus,
    ValidationReport,
    Vehicle,
)


class IndependentConstraintValidator:
    """Independently audits candidate allocations against all 10 hard constraints.

    Does not trust solver flags or CSP internal state; verifies raw domain objects
    and routes directly.
    """

    def validate_plan(
        self,
        *,
        results: list[AllocationResult],
        emergencies: list[EmergencyRequest],
        vehicles: list[Vehicle],
        rescue_teams: list[RescueTeam],
        hospitals: list[Hospital],
        travel_oracle: TravelOracle,
        current_time_min: float = 0.0,
        require_complete_coverage: bool = True,
        allow_multi_trip: bool = False,
    ) -> ValidationReport:
        """Verify all hard constraints across a proposed set of AllocationResult records."""
        violations: list[str] = []

        emg_map = {e.emergency_id: e for e in emergencies}
        veh_map = {v.resource_id: v for v in vehicles}
        team_map = {t.resource_id: t for t in rescue_teams}
        hosp_map = {h.hospital_id: h for h in hospitals}

        records_by_emg: dict[str, list[AllocationResult]] = {}
        used_vehicles_simultaneous: dict[str, list[tuple[float, float, str]]] = {}
        used_teams_simultaneous: dict[str, list[tuple[float, float, str]]] = {}
        hospital_beds_used: dict[str, int] = {}
        hospital_icu_used: dict[str, int] = {}

        for idx, rec in enumerate(results):
            prefix = f"Record[{idx}] ({rec.emergency_id})"
            if rec.emergency_id not in emg_map:
                violations.append(f"{prefix}: Unknown emergency_id {rec.emergency_id!r}.")
                continue
            if rec.vehicle_id not in veh_map:
                violations.append(f"{prefix}: Unknown vehicle_id {rec.vehicle_id!r}.")
                continue
            if rec.team_id not in team_map:
                violations.append(f"{prefix}: Unknown team_id {rec.team_id!r}.")
                continue

            emg = emg_map[rec.emergency_id]
            veh = veh_map[rec.vehicle_id]
            team = team_map[rec.team_id]
            records_by_emg.setdefault(emg.emergency_id, []).append(rec)

            # 1. Resource availability
            if veh.status != ResourceStatus.AVAILABLE:
                violations.append(f"{prefix}: Vehicle {veh.resource_id} is not AVAILABLE ({veh.status.value}).")
            if team.status != ResourceStatus.AVAILABLE:
                violations.append(f"{prefix}: Team {team.resource_id} is not AVAILABLE ({team.status.value}).")

            # 2. Resource capability & emergency-specific compatibility
            if veh.resource_type not in emg.required_vehicle_types:
                violations.append(
                    f"{prefix}: Vehicle type {veh.resource_type.value} incompatible with {emg.emergency_type.value}."
                )
            if not emg.required_vehicle_capabilities.issubset(veh.capabilities):
                missing_v = sorted(emg.required_vehicle_capabilities - veh.capabilities)
                violations.append(f"{prefix}: Vehicle {veh.resource_id} missing capabilities {missing_v}.")
            if team.resource_type != emg.required_team_skill:
                violations.append(
                    f"{prefix}: Team specialization {team.resource_type.value} != {emg.required_team_skill.value}."
                )
            if not emg.required_team_capabilities.issubset(team.capabilities):
                missing_t = sorted(emg.required_team_capabilities - team.capabilities)
                violations.append(f"{prefix}: Team {team.resource_id} missing capabilities {missing_t}.")

            # 3. Vehicle personnel capacity for team
            if emg.required_team_count == 1 and veh.personnel_capacity < team.capacity:
                violations.append(
                    f"{prefix}: Vehicle personnel_capacity {veh.personnel_capacity} < team size {team.capacity}."
                )

            # 4. Road accessibility & range (vehicle -> scene)
            to_scene = travel_oracle.query_route(veh.current_node, emg.location_node, veh.resource_type)
            if not to_scene.reachable:
                violations.append(
                    f"{prefix}: No accessible road path for {veh.resource_type.value} from "
                    f"{veh.current_node} to {emg.location_node}."
                )
            total_dist = to_scene.distance_km if to_scene.reachable else float("inf")

            # 5. Deadline feasibility
            dispatch_start = max(
                current_time_min,
                veh.available_at_min,
                team.available_at_min,
                emg.created_at_min,
                rec.dispatch_time_min,
            )
            if to_scene.reachable:
                computed_arrival = dispatch_start + _vehicle_effective_time(to_scene.travel_time_min, veh)
                if computed_arrival > emg.deadline_min + 1e-6:
                    violations.append(
                        f"{prefix}: Arrival time {computed_arrival:.2f}m exceeds deadline {emg.deadline_min:.2f}m."
                    )
            if rec.arrival_time_min > emg.deadline_min + 1e-6:
                violations.append(
                    f"{prefix}: Recorded arrival_time_min {rec.arrival_time_min:.2f}m exceeds deadline {emg.deadline_min:.2f}m."
                )

            # 6. Hospital capability & accessibility
            if emg.requires_hospital:
                if rec.hospital_id is None or rec.hospital_id not in hosp_map:
                    violations.append(f"{prefix}: Hospital required but missing/unknown ({rec.hospital_id!r}).")
                else:
                    hosp = hosp_map[rec.hospital_id]
                    if not hosp.is_operational:
                        violations.append(f"{prefix}: Hospital {hosp.hospital_id} is not operational.")
                    if emg.required_hospital_capability not in hosp.supported_capabilities:
                        violations.append(
                            f"{prefix}: Hospital {hosp.hospital_id} lacks capability "
                            f"{emg.required_hospital_capability.value if emg.required_hospital_capability else 'N/A'}."
                        )
                    to_hosp = travel_oracle.query_route(emg.location_node, hosp.node_id, veh.resource_type)
                    if not to_hosp.reachable:
                        violations.append(
                            f"{prefix}: Scene {emg.location_node} cannot reach hospital {hosp.hospital_id} ({hosp.node_id})."
                        )
                    else:
                        total_dist += to_hosp.distance_km
            else:
                if rec.hospital_id is not None:
                    violations.append(
                        f"{prefix}: Emergency does not require a hospital, yet {rec.hospital_id} was assigned."
                    )

            if to_scene.reachable and total_dist > veh.max_range_km + 1e-6:
                violations.append(
                    f"{prefix}: Route distance {total_dist:.2f}km exceeds vehicle max_range {veh.max_range_km:.2f}km."
                )

            # Track exclusivity intervals
            end_time = max(rec.completion_time_min, rec.arrival_time_min + emg.service_duration_min)
            used_vehicles_simultaneous.setdefault(veh.resource_id, []).append(
                (dispatch_start, end_time, emg.emergency_id)
            )
            used_teams_simultaneous.setdefault(team.resource_id, []).append(
                (dispatch_start, end_time, emg.emergency_id)
            )

        # 7. No simultaneous use of the same vehicle or team across distinct emergencies
        for res_label, usage_map in (
            ("Vehicle", used_vehicles_simultaneous),
            ("RescueTeam", used_teams_simultaneous),
        ):
            for res_id, intervals in usage_map.items():
                # Collapse slots belonging to the same emergency (multi-resource pairing)
                by_emergency: dict[str, tuple[float, float]] = {}
                for s_t, e_t, eid in intervals:
                    if eid not in by_emergency:
                        by_emergency[eid] = (s_t, e_t)
                    else:
                        prev_s, prev_e = by_emergency[eid]
                        by_emergency[eid] = (min(prev_s, s_t), max(prev_e, e_t))

                distinct_emg_intervals = [
                    (s_t, e_t, eid) for eid, (s_t, e_t) in by_emergency.items()
                ]
                if not allow_multi_trip and len(distinct_emg_intervals) > 1:
                    eids = [x[2] for x in distinct_emg_intervals]
                    violations.append(
                        f"{res_label} {res_id} assigned multiple times in single-wave mode: {eids}."
                    )
                elif allow_multi_trip and len(distinct_emg_intervals) > 1:
                    sorted_iv = sorted(distinct_emg_intervals, key=lambda x: (x[0], x[1]))
                    for i in range(len(sorted_iv) - 1):
                        s1, e1, eid1 = sorted_iv[i]
                        s2, e2, eid2 = sorted_iv[i + 1]
                        if s2 < e1 - 1e-6:
                            violations.append(
                                f"{res_label} {res_id} has overlapping time windows "
                                f"for {eid1} [{s1:.1f},{e1:.1f}] and {eid2} [{s2:.1f},{e2:.1f}]."
                            )

        # 8. Required resource quantity & aggregate vehicle/team capacity per emergency
        for emg in emergencies:
            assigned_recs = records_by_emg.get(emg.emergency_id, [])
            if not assigned_recs:
                if require_complete_coverage:
                    violations.append(f"Emergency {emg.emergency_id} is unassigned.")
                continue

            distinct_vehs = {r.vehicle_id for r in assigned_recs}
            distinct_teams = {r.team_id for r in assigned_recs}
            if len(distinct_vehs) < emg.required_vehicle_count:
                violations.append(
                    f"Emergency {emg.emergency_id} requires {emg.required_vehicle_count} distinct vehicles, "
                    f"got {len(distinct_vehs)}."
                )
            if len(distinct_teams) < emg.required_team_count:
                violations.append(
                    f"Emergency {emg.emergency_id} requires {emg.required_team_count} distinct teams, "
                    f"got {len(distinct_teams)}."
                )

            if emg.requires_hospital:
                total_patient_cap = sum(veh_map[vid].capacity for vid in distinct_vehs)
                if total_patient_cap < emg.affected_people:
                    violations.append(
                        f"Emergency {emg.emergency_id} vehicle capacity {total_patient_cap} < "
                        f"affected_people {emg.affected_people}."
                    )

                hosp_ids = {r.hospital_id for r in assigned_recs if r.hospital_id is not None}
                if len(hosp_ids) != 1:
                    violations.append(
                        f"Emergency {emg.emergency_id} must map to exactly 1 hospital, got {hosp_ids}."
                    )
                else:
                    chosen_hid = next(iter(hosp_ids))
                    beds = _beds_required(emg)
                    hospital_beds_used[chosen_hid] = hospital_beds_used.get(chosen_hid, 0) + beds
                    if emg.requires_icu:
                        hospital_icu_used[chosen_hid] = hospital_icu_used.get(chosen_hid, 0) + beds

            total_team_cap = sum(team_map[tid].capacity for tid in distinct_teams)
            if total_team_cap < emg.min_team_size:
                violations.append(
                    f"Emergency {emg.emergency_id} team size {total_team_cap} < min_team_size {emg.min_team_size}."
                )

        # 9. Global hospital bed & ICU capacity conservation
        for hid, used in hospital_beds_used.items():
            if used > hosp_map[hid].available_beds:
                violations.append(
                    f"Hospital {hid} available_beds exceeded: {used} > {hosp_map[hid].available_beds}."
                )
        for hid, used_icu in hospital_icu_used.items():
            if used_icu > hosp_map[hid].available_icu_beds:
                violations.append(
                    f"Hospital {hid} available_icu_beds exceeded: {used_icu} > {hosp_map[hid].available_icu_beds}."
                )

        return ValidationReport(
            is_valid=len(violations) == 0,
            violations=tuple(violations),
            checked_assignments=len(results),
        )
