"""Hospital selection, recommendation ranking, and bed/ICU capacity management."""

from dataclasses import dataclass

from core.graph import DhakaRoadGraph, EdgeMetric, SearchAlgorithmName, find_route
from core.models import EmergencyRequest, Hospital, VehicleType
from utils.exceptions import AllocationError
from utils.geo import haversine_km


@dataclass(frozen=True)
class HospitalRecommendation:
    """Ranked evaluation of a hospital for a specific emergency request."""

    hospital_id: str
    hospital_name: str
    zone: str
    node_id: str
    is_eligible: bool
    rejection_reason: str | None
    geographic_distance_km: float
    route_distance_km: float
    travel_time_min: float
    route_path: tuple[str, ...]
    available_beds: int
    available_icu_beds: int
    occupancy_ratio_after: float
    recommendation_score: float


class HospitalAllocationEngine:
    """Selects and manages hospital bed/ICU reservations using manual Graph Search."""

    def evaluate_hospital(
        self,
        emergency: EmergencyRequest,
        hospital: Hospital,
        graph: DhakaRoadGraph,
        *,
        search_algorithm: SearchAlgorithmName = "astar",
        metric: EdgeMetric = "time",
        vehicle_type: VehicleType | None = None,
    ) -> HospitalRecommendation:
        """Evaluate eligibility and suitability score of one hospital for an emergency."""
        beds_needed = max(1, emergency.affected_people) if emergency.requires_hospital else 0
        geo_dist = round(
            haversine_km(emergency.lat, emergency.lon, hospital.lat, hospital.lon), 4
        )

        rejection: str | None = None
        if not hospital.is_operational:
            rejection = "Hospital is not operational."
        elif (
            emergency.required_hospital_capability is not None
            and emergency.required_hospital_capability not in hospital.supported_capabilities
        ):
            rejection = (
                f"Lacks required capability {emergency.required_hospital_capability.value}."
            )
        elif hospital.available_beds < beds_needed:
            rejection = f"Insufficient regular beds ({hospital.available_beds} < {beds_needed})."
        elif emergency.requires_icu and hospital.available_icu_beds < beds_needed:
            rejection = (
                f"Insufficient ICU beds ({hospital.available_icu_beds} < {beds_needed})."
            )

        route = find_route(
            graph,
            emergency.location_node,
            hospital.node_id,
            algorithm=search_algorithm,
            metric=metric,
            vehicle_type=vehicle_type,
        )
        if not route.found and rejection is None:
            rejection = f"No accessible road path from {emergency.location_node} to {hospital.node_id}."

        occ_after = min(
            1.0,
            (hospital.total_beds - max(0, hospital.available_beds - beds_needed))
            / hospital.total_beds,
        )

        if rejection is not None or not route.found:
            return HospitalRecommendation(
                hospital_id=hospital.hospital_id,
                hospital_name=hospital.name,
                zone=hospital.zone,
                node_id=hospital.node_id,
                is_eligible=False,
                rejection_reason=rejection,
                geographic_distance_km=geo_dist,
                route_distance_km=route.total_distance_km,
                travel_time_min=route.total_time_min,
                route_path=route.path,
                available_beds=hospital.available_beds,
                available_icu_beds=hospital.available_icu_beds,
                occupancy_ratio_after=round(occ_after, 4),
                recommendation_score=float("inf"),
            )

        # Lower score is better: weighted combination of travel time, route distance, and post-load
        time_norm = min(1.0, route.total_time_min / 60.0)
        dist_norm = min(1.0, route.total_distance_km / 30.0)
        score = round(0.55 * time_norm + 0.25 * dist_norm + 0.20 * occ_after, 6)

        return HospitalRecommendation(
            hospital_id=hospital.hospital_id,
            hospital_name=hospital.name,
            zone=hospital.zone,
            node_id=hospital.node_id,
            is_eligible=True,
            rejection_reason=None,
            geographic_distance_km=geo_dist,
            route_distance_km=route.total_distance_km,
            travel_time_min=route.total_time_min,
            route_path=route.path,
            available_beds=hospital.available_beds,
            available_icu_beds=hospital.available_icu_beds,
            occupancy_ratio_after=round(occ_after, 4),
            recommendation_score=score,
        )

    def recommend_hospitals(
        self,
        emergency: EmergencyRequest,
        hospitals: list[Hospital],
        graph: DhakaRoadGraph,
        *,
        search_algorithm: SearchAlgorithmName = "astar",
        metric: EdgeMetric = "time",
        vehicle_type: VehicleType | None = None,
    ) -> list[HospitalRecommendation]:
        """Return all hospitals ranked with eligible candidates first by suitability score."""
        recs = [
            self.evaluate_hospital(
                emergency,
                hosp,
                graph,
                search_algorithm=search_algorithm,
                metric=metric,
                vehicle_type=vehicle_type,
            )
            for hosp in hospitals
        ]
        recs.sort(key=lambda r: (not r.is_eligible, r.recommendation_score, r.travel_time_min, r.hospital_id))
        return recs

    @staticmethod
    def reserve_capacity(hospital: Hospital, emergency: EmergencyRequest) -> None:
        """Atomically reserve regular and ICU beds required by an emergency."""
        if not emergency.requires_hospital:
            return
        beds_needed = max(1, emergency.affected_people)
        if not hospital.is_operational:
            raise AllocationError(f"Hospital {hospital.hospital_id} is not operational.")
        if hospital.available_beds < beds_needed:
            raise AllocationError(
                f"Hospital {hospital.hospital_id} lacks regular beds ({hospital.available_beds} < {beds_needed})."
            )
        if emergency.requires_icu and hospital.available_icu_beds < beds_needed:
            raise AllocationError(
                f"Hospital {hospital.hospital_id} lacks ICU beds ({hospital.available_icu_beds} < {beds_needed})."
            )

        hospital.available_beds -= beds_needed
        if emergency.requires_icu:
            hospital.available_icu_beds -= beds_needed

    @staticmethod
    def release_capacity(hospital: Hospital, emergency: EmergencyRequest) -> None:
        """Release previously reserved beds (e.g., upon completion or reallocation)."""
        if not emergency.requires_hospital:
            return
        beds = max(1, emergency.affected_people)
        hospital.available_beds = min(hospital.total_beds, hospital.available_beds + beds)
        if emergency.requires_icu:
            hospital.available_icu_beds = min(
                hospital.total_icu_beds, hospital.available_icu_beds + beds
            )
