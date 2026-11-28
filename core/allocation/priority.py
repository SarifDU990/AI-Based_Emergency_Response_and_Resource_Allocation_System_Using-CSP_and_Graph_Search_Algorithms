"""Configurable Emergency Priority Engine with documented normalization."""

from dataclasses import dataclass

from config.weights import PriorityWeights
from core.csp.objective import INCIDENT_TYPE_URGENCY, compute_emergency_priority
from core.models import EmergencyRequest


@dataclass(frozen=True)
class PriorityBreakdown:
    """Normalized priority components and final weighted score for an emergency."""

    emergency_id: str
    severity_norm: float
    casualty_norm: float
    deadline_urgency_norm: float
    incident_type_norm: float
    final_score: float
    weights_used: PriorityWeights


class EmergencyPriorityEngine:
    """Computes normalized priority scores and orders emergency requests."""

    def __init__(
        self,
        weights: PriorityWeights | None = None,
        *,
        max_affected_ref: int = 10,
        horizon_ref_min: float = 120.0,
    ) -> None:
        self._weights = weights or PriorityWeights()
        self._max_affected_ref = max(1, max_affected_ref)
        self._horizon_ref_min = max(1.0, horizon_ref_min)

    @property
    def weights(self) -> PriorityWeights:
        return self._weights

    def evaluate(
        self,
        emergency: EmergencyRequest,
        *,
        current_time_min: float = 0.0,
    ) -> PriorityBreakdown:
        """Calculate normalized component scores and final priority in [0, 1]."""
        sev_norm = emergency.severity.numeric_rank / 4.0
        cas_norm = min(1.0, emergency.affected_people / self._max_affected_ref)
        slack_min = max(0.0, emergency.deadline_min - current_time_min)
        urg_norm = 1.0 - min(1.0, slack_min / self._horizon_ref_min)
        type_norm = INCIDENT_TYPE_URGENCY.get(emergency.emergency_type, 0.8)

        score = compute_emergency_priority(
            emergency,
            current_time_min=current_time_min,
            weights=self._weights,
            max_affected_ref=self._max_affected_ref,
            horizon_ref_min=self._horizon_ref_min,
        )
        return PriorityBreakdown(
            emergency_id=emergency.emergency_id,
            severity_norm=round(sev_norm, 6),
            casualty_norm=round(cas_norm, 6),
            deadline_urgency_norm=round(urg_norm, 6),
            incident_type_norm=round(type_norm, 6),
            final_score=score,
            weights_used=self._weights,
        )

    def prioritize(
        self,
        emergencies: list[EmergencyRequest],
        *,
        current_time_min: float = 0.0,
        mutate_scores: bool = True,
    ) -> tuple[list[EmergencyRequest], list[PriorityBreakdown]]:
        """Score and sort emergencies from highest urgency to lowest."""
        breakdowns: list[PriorityBreakdown] = []
        score_map: dict[str, float] = {}

        for emg in emergencies:
            bd = self.evaluate(emg, current_time_min=current_time_min)
            breakdowns.append(bd)
            score_map[emg.emergency_id] = bd.final_score
            if mutate_scores:
                emg.priority_score = bd.final_score

        ordered_emgs = sorted(
            emergencies,
            key=lambda e: (-score_map[e.emergency_id], e.deadline_min, e.emergency_id),
        )
        ordered_bds = sorted(
            breakdowns,
            key=lambda b: (
                -b.final_score,
                next(e.deadline_min for e in emergencies if e.emergency_id == b.emergency_id),
                b.emergency_id,
            ),
        )
        return ordered_emgs, ordered_bds
