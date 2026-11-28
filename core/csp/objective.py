"""Configurable priority calculation and normalized multi-objective soft cost."""

from dataclasses import dataclass

from config.weights import PriorityWeights, SoftObjectiveWeights
from core.models import AllocationResult, EmergencyRequest, EmergencyType, Hospital


INCIDENT_TYPE_URGENCY: dict[EmergencyType, float] = {
    EmergencyType.FIRE: 1.0,
    EmergencyType.MEDICAL: 0.90,
    EmergencyType.ROAD_ACCIDENT: 0.85,
    EmergencyType.FLOOD: 0.75,
}


def compute_emergency_priority(
    emergency: EmergencyRequest,
    *,
    current_time_min: float = 0.0,
    weights: PriorityWeights | None = None,
    max_affected_ref: int = 10,
    horizon_ref_min: float = 120.0,
) -> float:
    """Compute normalized priority score in [0.0, 1.0] from severity, casualties, and urgency."""
    w = weights or PriorityWeights()
    total_w = (
        w.severity_weight
        + w.casualty_weight
        + w.deadline_slack_weight
        + w.incident_type_weight
    )

    severity_norm = emergency.severity.numeric_rank / 4.0
    casualty_norm = min(1.0, emergency.affected_people / max(1, max_affected_ref))
    slack_min = max(0.0, emergency.deadline_min - current_time_min)
    urgency_norm = 1.0 - min(1.0, slack_min / max(1.0, horizon_ref_min))
    type_norm = INCIDENT_TYPE_URGENCY.get(emergency.emergency_type, 0.8)

    score = (
        w.severity_weight * severity_norm
        + w.casualty_weight * casualty_norm
        + w.deadline_slack_weight * urgency_norm
        + w.incident_type_weight * type_norm
    ) / total_w
    return round(score, 6)


@dataclass(frozen=True)
class ObjectiveBreakdown:
    """Normalized [0, 1] soft objective terms and final weighted score."""

    normalized_response_time: float
    normalized_operational_cost: float
    normalized_travel_distance: float
    normalized_critical_penalty: float
    normalized_utilization_imbalance: float
    normalized_slack_penalty: float
    weighted_total_score: float


class ObjectiveEvaluator:
    """Evaluates normalized multi-objective soft cost J(A) over feasible plans."""

    def __init__(self, weights: SoftObjectiveWeights | None = None) -> None:
        self._weights = weights or SoftObjectiveWeights()

    def evaluate(
        self,
        results: list[AllocationResult],
        emergencies: dict[str, EmergencyRequest],
        hospitals: dict[str, Hospital],
        *,
        reference_cost_per_assignment: float = 5000.0,
        reference_distance_km: float = 40.0,
        current_time_min: float = 0.0,
    ) -> ObjectiveBreakdown:
        """Compute unit-normalized soft penalty terms and weighted scalar objective."""
        if not results:
            return ObjectiveBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

        resp_ratios: list[float] = []
        cost_ratios: list[float] = []
        dist_ratios: list[float] = []
        crit_penalties: list[float] = []
        slack_penalties: list[float] = []

        hospital_added_beds: dict[str, int] = {hid: 0 for hid in hospitals}
        counted_bed_emergencies: set[str] = set()

        for rec in results:
            emg = emergencies[rec.emergency_id]
            deadline_span = max(1.0, emg.deadline_min - current_time_min)
            response_dur = max(0.0, rec.arrival_time_min - emg.created_at_min)
            resp_ratio = min(1.0, response_dur / deadline_span)
            resp_ratios.append(resp_ratio)

            cost_ratios.append(
                min(1.0, rec.operating_cost / max(1.0, reference_cost_per_assignment))
            )
            dist_ratios.append(
                min(1.0, rec.total_distance_km / max(1.0, reference_distance_km))
            )

            priority = emg.priority_score if emg.priority_score > 0.0 else (emg.severity.numeric_rank / 4.0)
            crit_penalties.append(priority * resp_ratio)

            # Higher penalty as arrival consumes > 75% of deadline
            slack_used_ratio = min(1.0, rec.arrival_time_min / max(1.0, emg.deadline_min))
            slack_penalties.append(max(0.0, (slack_used_ratio - 0.5) * 2.0))

            if (
                rec.hospital_id
                and rec.hospital_id in hospital_added_beds
                and rec.emergency_id not in counted_bed_emergencies
            ):
                hospital_added_beds[rec.hospital_id] += max(1, emg.affected_people)
                counted_bed_emergencies.add(rec.emergency_id)

        # Utilization imbalance across operational hospitals (standard deviation of occupancy)
        op_hospitals = [h for h in hospitals.values() if h.is_operational]
        if len(op_hospitals) >= 2:
            occ_ratios = [
                min(
                    1.0,
                    (h.total_beds - max(0, h.available_beds - hospital_added_beds[h.hospital_id]))
                    / h.total_beds,
                )
                for h in op_hospitals
            ]
            mean_occ = sum(occ_ratios) / len(occ_ratios)
            variance = sum((o - mean_occ) ** 2 for o in occ_ratios) / len(occ_ratios)
            # Maximum std dev on [0, 1] is 0.5 -> scale by 2.0 to normalize into [0, 1]
            imbalance_norm = min(1.0, (variance ** 0.5) * 2.0)
        else:
            imbalance_norm = 0.0

        avg_resp = sum(resp_ratios) / len(resp_ratios)
        avg_cost = sum(cost_ratios) / len(cost_ratios)
        avg_dist = sum(dist_ratios) / len(dist_ratios)
        avg_crit = sum(crit_penalties) / len(crit_penalties)
        avg_slack = sum(slack_penalties) / len(slack_penalties)

        w = self._weights
        total_w = w.total_weight
        if total_w <= 0.0:
            weighted_total = 0.0
        else:
            weighted_total = (
                w.response_time_weight * avg_resp
                + w.operational_cost_weight * avg_cost
                + w.travel_distance_weight * avg_dist
                + w.critical_priority_weight * avg_crit
                + w.hospital_load_balance_weight * imbalance_norm
                + w.deadline_slack_penalty_weight * avg_slack
            ) / total_w

        return ObjectiveBreakdown(
            normalized_response_time=round(avg_resp, 6),
            normalized_operational_cost=round(avg_cost, 6),
            normalized_travel_distance=round(avg_dist, 6),
            normalized_critical_penalty=round(avg_crit, 6),
            normalized_utilization_imbalance=round(imbalance_norm, 6),
            normalized_slack_penalty=round(avg_slack, 6),
            weighted_total_score=round(weighted_total, 6),
        )
