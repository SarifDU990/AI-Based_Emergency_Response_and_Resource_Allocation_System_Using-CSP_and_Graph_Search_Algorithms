"""Reproducible dynamic event stream generator for Dhaka simulation experiments."""

from core.data import ScenarioDataset
from core.models import (
    EmergencyRequest,
    EmergencyType,
    EventType,
    HospitalCapability,
    SeverityLevel,
    SimulationEvent,
    TeamSpecialization,
    VehicleType,
)
from utils.seed_manager import SeedManager


class DynamicScenarioBuilder:
    """Builds deterministic chronological disruption & arrival events for a ScenarioDataset."""

    def __init__(self, seed_manager: SeedManager | None = None) -> None:
        self._seed_manager = seed_manager or SeedManager(42)

    def build_standard_disruption_events(
        self,
        dataset: ScenarioDataset,
        *,
        horizon_minutes: float = 120.0,
    ) -> list[SimulationEvent]:
        """Generate a reproducible sequence covering all dynamic event categories."""
        rng = self._seed_manager.get_python_rng("dynamic_events")
        events: list[SimulationEvent] = []

        # Pick deterministic target road edge, vehicle, team, hospital, and emergency
        edge = dataset.edges[0]
        vehicle = dataset.vehicles[0]
        team = dataset.rescue_teams[min(1, len(dataset.rescue_teams) - 1)]
        hospital = dataset.hospitals[0]
        cancel_emg = dataset.emergencies[-1]

        # 1. Dynamic new emergency arrival
        node = rng.choice(dataset.nodes)
        new_emg = EmergencyRequest(
            emergency_id="EMG_DYN_001",
            emergency_type=EmergencyType.MEDICAL,
            location_node=node.node_id,
            lat=node.lat,
            lon=node.lon,
            severity=SeverityLevel.CRITICAL,
            affected_people=1,
            deadline_min=min(horizon_minutes, 45.0),
            required_vehicle_capabilities=frozenset({"basic_life_support"}),
            required_team_capabilities=frozenset({"first_aid"}),
            required_vehicle_types=(VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE),
            required_team_skill=TeamSpecialization.PARAMEDIC,
            min_team_size=2,
            requires_hospital=True,
            required_hospital_capability=HospitalCapability.GENERAL_EMERGENCY,
            created_at_min=10.0,
        )
        events.append(
            SimulationEvent(
                event_id="EVT_001_NEW_EMG",
                time_min=10.0,
                event_type=EventType.NEW_EMERGENCY,
                description=f"Dynamic critical emergency at {node.name}",
                payload={"emergency": new_emg},
            )
        )

        # 2. Road blockage and later reopening
        events.append(
            SimulationEvent(
                event_id="EVT_002_BLOCK",
                time_min=15.0,
                event_type=EventType.ROAD_BLOCKED,
                description=f"Road segment {edge.u}->{edge.v} blocked by severe congestion/waterlogging",
                payload={"u": edge.u, "v": edge.v, "both_directions": True, "reason": "Waterlogging"},
            )
        )
        events.append(
            SimulationEvent(
                event_id="EVT_003_REOPEN",
                time_min=45.0,
                event_type=EventType.ROAD_REOPENED,
                description=f"Road segment {edge.u}->{edge.v} cleared and reopened",
                payload={"u": edge.u, "v": edge.v, "both_directions": True},
            )
        )

        # 3. Vehicle breakdown and recovery
        events.append(
            SimulationEvent(
                event_id="EVT_004_VEH_BREAK",
                time_min=20.0,
                event_type=EventType.VEHICLE_BREAKDOWN,
                description=f"Vehicle {vehicle.resource_id} mechanical failure",
                payload={"vehicle_id": vehicle.resource_id},
            )
        )
        events.append(
            SimulationEvent(
                event_id="EVT_005_VEH_AVAIL",
                time_min=55.0,
                event_type=EventType.VEHICLE_AVAILABLE,
                description=f"Vehicle {vehicle.resource_id} repaired and available",
                payload={"vehicle_id": vehicle.resource_id},
            )
        )

        # 4. Rescue team unavailability
        events.append(
            SimulationEvent(
                event_id="EVT_006_TEAM_UNAVAIL",
                time_min=25.0,
                event_type=EventType.TEAM_UNAVAILABLE,
                description=f"RescueTeam {team.resource_id} shift unavailable",
                payload={"team_id": team.resource_id},
            )
        )

        # 5. Hospital capacity change
        events.append(
            SimulationEvent(
                event_id="EVT_007_HOSP_CAP",
                time_min=30.0,
                event_type=EventType.HOSPITAL_CAPACITY_CHANGED,
                description=f"Hospital {hospital.hospital_id} capacity adjusted",
                payload={"hospital_id": hospital.hospital_id, "bed_delta": 5, "icu_delta": 1},
            )
        )

        # 6. Emergency cancellation
        events.append(
            SimulationEvent(
                event_id="EVT_008_CANCEL",
                time_min=35.0,
                event_type=EventType.EMERGENCY_CANCELLED,
                description=f"Emergency {cancel_emg.emergency_id} cancelled by caller",
                payload={"emergency_id": cancel_emg.emergency_id},
            )
        )

        events.sort(key=lambda ev: ev.time_min)
        return events
