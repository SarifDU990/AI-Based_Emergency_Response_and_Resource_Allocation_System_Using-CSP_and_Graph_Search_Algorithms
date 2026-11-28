"""Reproducible synthetic scenario generator for Dhaka emergency experiments."""

from config.settings import ExperimentalAssumptions
from config.weights import default_road_classes
from core.data.dataset import ScenarioDataset
from core.data.dhaka_reference import (
    DHAKA_SYNTHETIC_HOSPITALS,
    DHAKA_SYNTHETIC_LINKS,
    DHAKA_SYNTHETIC_STATIONS,
    build_dhaka_nodes,
)
from core.data.validator import validate_dataset
from core.models import (
    EmergencyRequest,
    EmergencyStation,
    EmergencyType,
    Hospital,
    HospitalCapability,
    RescueTeam,
    RoadEdge,
    RoadNode,
    ScenarioMetadata,
    SeverityLevel,
    TeamSpecialization,
    Vehicle,
    VehicleType,
)
from utils.exceptions import ValidationError
from utils.geo import haversine_km
from utils.seed_manager import SeedManager


class ScenarioGenerator:
    """Generates deterministic, cross-validated synthetic Dhaka scenarios."""

    def __init__(
        self,
        seed_manager: SeedManager | None = None,
        assumptions: ExperimentalAssumptions | None = None,
    ) -> None:
        self._seed_manager = seed_manager or SeedManager(42)
        self._assumptions = assumptions or ExperimentalAssumptions()

    def build_road_network(self) -> tuple[list[RoadNode], list[RoadEdge]]:
        """Build synthetic Dhaka nodes and directed weighted road edges."""
        rng = self._seed_manager.get_python_rng("road_network")
        nodes = build_dhaka_nodes()
        node_map = {n.node_id: n for n in nodes}
        road_defaults = default_road_classes()

        edges: list[RoadEdge] = []
        edge_counter = 1
        for u, v, road_class, bidirectional, tortuosity in DHAKA_SYNTHETIC_LINKS:
            u_node = node_map[u]
            v_node = node_map[v]
            straight_km = haversine_km(u_node.lat, u_node.lon, v_node.lat, v_node.lon)
            length_km = round(max(0.35, straight_km * tortuosity), 3)
            cfg = road_defaults[road_class.value]

            congestion_uv = round(cfg.default_congestion_factor + rng.uniform(-0.15, 0.35), 2)
            edges.append(
                RoadEdge(
                    edge_id=f"EDGE_{edge_counter:03d}",
                    u=u,
                    v=v,
                    length_km=length_km,
                    road_class=road_class,
                    base_speed_kmh=cfg.base_speed_kmh,
                    congestion_factor=max(1.0, congestion_uv),
                )
            )
            edge_counter += 1

            if bidirectional:
                congestion_vu = round(cfg.default_congestion_factor + rng.uniform(-0.15, 0.35), 2)
                edges.append(
                    RoadEdge(
                        edge_id=f"EDGE_{edge_counter:03d}",
                        u=v,
                        v=u,
                        length_km=length_km,
                        road_class=road_class,
                        base_speed_kmh=cfg.base_speed_kmh,
                        congestion_factor=max(1.0, congestion_vu),
                    )
                )
                edge_counter += 1

        return nodes, edges

    def build_stations(self, node_map: dict[str, RoadNode]) -> list[EmergencyStation]:
        """Build synthetic Dhaka emergency stations."""
        stations: list[EmergencyStation] = []
        for sid, name, stype, nid, cap in DHAKA_SYNTHETIC_STATIONS:
            node = node_map[nid]
            stations.append(
                EmergencyStation(
                    station_id=sid,
                    name=name,
                    station_type=stype,
                    node_id=nid,
                    zone=node.zone,
                    lat=node.lat,
                    lon=node.lon,
                    capacity=cap,
                )
            )
        return stations

    def build_hospitals(self, node_map: dict[str, RoadNode]) -> list[Hospital]:
        """Build synthetic Dhaka hospitals with beds, ICU beds, and capabilities."""
        hospitals: list[Hospital] = []
        for hid, name, nid, total_b, avail_b, total_icu, avail_icu, caps, trauma in DHAKA_SYNTHETIC_HOSPITALS:
            node = node_map[nid]
            hospitals.append(
                Hospital(
                    hospital_id=hid,
                    name=name,
                    node_id=nid,
                    zone=node.zone,
                    lat=node.lat,
                    lon=node.lon,
                    total_beds=total_b,
                    available_beds=avail_b,
                    total_icu_beds=total_icu,
                    available_icu_beds=avail_icu,
                    supported_capabilities=caps,
                    trauma_level=trauma,
                )
            )
        return hospitals

    def build_fleet_and_teams(
        self,
        stations: list[EmergencyStation],
        ambulance_count: int,
        fire_brigade_count: int,
        rescue_vehicle_count: int,
    ) -> tuple[list[Vehicle], list[RescueTeam]]:
        """Build configurable vehicles and corresponding rescue teams anchored at stations."""
        if min(ambulance_count, fire_brigade_count, rescue_vehicle_count) < 0:
            raise ValidationError("Vehicle counts cannot be negative.")

        amb_stations = [s for s in stations if s.station_type.value == "ambulance_depot"] or stations
        fire_stations = [s for s in stations if s.station_type.value == "fire_station"] or stations
        rescue_stations = [s for s in stations if s.station_type.value == "rescue_hub"] or stations

        vehicles: list[Vehicle] = []
        teams: list[RescueTeam] = []

        for idx in range(ambulance_count):
            stn = amb_stations[idx % len(amb_stations)]
            vehicles.append(
                Vehicle(
                    resource_id=f"VEH_AMB_{idx + 1:03d}",
                    resource_type=VehicleType.AMBULANCE,
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=2,
                    personnel_capacity=4,
                    capabilities=frozenset({"basic_life_support", "advanced_life_support", "patient_transport"}),
                    operating_cost=30.0,
                    fixed_dispatch_cost=120.0,
                    speed_multiplier=1.1,
                )
            )
            teams.append(
                RescueTeam(
                    resource_id=f"TEAM_MED_{idx + 1:03d}",
                    resource_type=TeamSpecialization.PARAMEDIC,
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=3,
                    capabilities=frozenset({"first_aid", "trauma_care", "triage"}),
                    operating_cost=450.0,
                )
            )

        for idx in range(fire_brigade_count):
            stn = fire_stations[idx % len(fire_stations)]
            vehicles.append(
                Vehicle(
                    resource_id=f"VEH_FIRE_{idx + 1:03d}",
                    resource_type=VehicleType.FIRE_BRIGADE,
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=1,
                    personnel_capacity=6,
                    capabilities=frozenset({"fire_suppression", "water_tank", "ladder_rescue"}),
                    operating_cost=55.0,
                    fixed_dispatch_cost=250.0,
                    speed_multiplier=0.95,
                )
            )
            teams.append(
                RescueTeam(
                    resource_id=f"TEAM_FIRE_{idx + 1:03d}",
                    resource_type=TeamSpecialization.FIREFIGHTER,
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=5,
                    capabilities=frozenset({"firefighting", "thermal_entry", "first_aid"}),
                    operating_cost=650.0,
                )
            )

        for idx in range(rescue_vehicle_count):
            stn = rescue_stations[idx % len(rescue_stations)]
            is_flood_unit = idx % 3 == 0
            vehicles.append(
                Vehicle(
                    resource_id=f"VEH_RES_{idx + 1:03d}",
                    resource_type=VehicleType.RESCUE_VEHICLE,
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=3,
                    personnel_capacity=6,
                    capabilities=frozenset(
                        {"extrication", "flood_boat", "patient_transport", "basic_life_support"}
                        if is_flood_unit
                        else {"extrication", "heavy_cutting", "patient_transport", "basic_life_support"}
                    ),
                    operating_cost=40.0,
                    fixed_dispatch_cost=160.0,
                    speed_multiplier=1.0,
                )
            )
            teams.append(
                RescueTeam(
                    resource_id=f"TEAM_RES_{idx + 1:03d}",
                    resource_type=(
                        TeamSpecialization.FLOOD_RESPONSE
                        if is_flood_unit
                        else TeamSpecialization.RESCUE_SPECIALIST
                    ),
                    current_node=stn.node_id,
                    base_node=stn.node_id,
                    station_id=stn.station_id,
                    lat=stn.lat,
                    lon=stn.lon,
                    capacity=4,
                    capabilities=frozenset(
                        {"water_rescue", "first_aid"}
                        if is_flood_unit
                        else {"extrication", "structural_rescue", "first_aid"}
                    ),
                    operating_cost=550.0,
                )
            )

        return vehicles, teams

    def build_emergencies(
        self,
        nodes: list[RoadNode],
        request_count: int,
        deadline_minutes: float,
        horizon_minutes: float,
    ) -> list[EmergencyRequest]:
        """Generate deterministic synthetic emergency requests across Dhaka nodes."""
        if request_count <= 0:
            raise ValidationError(f"request_count must be > 0, got {request_count}.")

        rng = self._seed_manager.get_python_rng("emergencies")
        incident_types = (
            EmergencyType.MEDICAL,
            EmergencyType.ROAD_ACCIDENT,
            EmergencyType.FIRE,
            EmergencyType.FLOOD,
        )
        type_weights = (0.42, 0.28, 0.16, 0.14)
        severities = (
            SeverityLevel.CRITICAL,
            SeverityLevel.HIGH,
            SeverityLevel.MEDIUM,
            SeverityLevel.LOW,
        )
        sev_weights = (0.20, 0.35, 0.30, 0.15)

        emergencies: list[EmergencyRequest] = []
        for idx in range(request_count):
            node = rng.choice(nodes)
            etype = rng.choices(incident_types, weights=type_weights, k=1)[0]
            severity = rng.choices(severities, weights=sev_weights, k=1)[0]
            created_at = round(rng.uniform(0.0, max(0.0, horizon_minutes * 0.75)), 2)

            sev_slack = {
                SeverityLevel.CRITICAL: min(35.0, deadline_minutes),
                SeverityLevel.HIGH: min(55.0, deadline_minutes),
                SeverityLevel.MEDIUM: min(85.0, deadline_minutes),
                SeverityLevel.LOW: deadline_minutes,
            }[severity]
            deadline = round(created_at + sev_slack, 2)

            if etype == EmergencyType.MEDICAL:
                affected = rng.randint(1, 2)
                req_veh_caps = frozenset({"basic_life_support", "patient_transport"})
                req_team_caps = frozenset({"first_aid"})
                req_veh_types = (VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE)
                req_skill = TeamSpecialization.PARAMEDIC
                min_team = 2
                needs_hosp = True
                needs_icu = severity == SeverityLevel.CRITICAL and rng.random() < 0.5
                hosp_cap = HospitalCapability.CARDIAC if severity == SeverityLevel.CRITICAL else HospitalCapability.GENERAL_EMERGENCY
                service_dur = rng.uniform(6.0, 12.0)
            elif etype == EmergencyType.ROAD_ACCIDENT:
                affected = rng.randint(1, 3)
                req_veh_caps = frozenset({"patient_transport"})
                req_team_caps = frozenset({"first_aid"})
                req_veh_types = (VehicleType.AMBULANCE, VehicleType.RESCUE_VEHICLE)
                req_skill = TeamSpecialization.RESCUE_SPECIALIST
                min_team = 3
                needs_hosp = True
                needs_icu = severity == SeverityLevel.CRITICAL
                hosp_cap = HospitalCapability.TRAUMA
                service_dur = rng.uniform(10.0, 18.0)
            elif etype == EmergencyType.FIRE:
                affected = rng.randint(0, 3)
                req_veh_caps = frozenset({"fire_suppression"})
                req_team_caps = frozenset({"firefighting"})
                req_veh_types = (VehicleType.FIRE_BRIGADE,)
                req_skill = TeamSpecialization.FIREFIGHTER
                min_team = 4
                needs_hosp = affected > 0 and rng.random() < 0.45
                needs_icu = False
                hosp_cap = HospitalCapability.BURN if needs_hosp else None
                service_dur = rng.uniform(15.0, 30.0)
            else:  # FLOOD
                affected = rng.randint(1, 3)
                req_veh_caps = frozenset({"flood_boat"})
                req_team_caps = frozenset({"water_rescue"})
                req_veh_types = (VehicleType.RESCUE_VEHICLE,)
                req_skill = TeamSpecialization.FLOOD_RESPONSE
                min_team = 3
                needs_hosp = rng.random() < 0.4
                needs_icu = False
                hosp_cap = HospitalCapability.GENERAL_EMERGENCY if needs_hosp else None
                service_dur = rng.uniform(12.0, 22.0)

            emergencies.append(
                EmergencyRequest(
                    emergency_id=f"EMG_{idx + 1:04d}",
                    emergency_type=etype,
                    location_node=node.node_id,
                    lat=node.lat,
                    lon=node.lon,
                    severity=severity,
                    affected_people=affected,
                    deadline_min=deadline,
                    required_vehicle_capabilities=req_veh_caps,
                    required_team_capabilities=req_team_caps,
                    created_at_min=created_at,
                    required_vehicle_types=req_veh_types,
                    required_team_skill=req_skill,
                    min_team_size=min_team,
                    requires_hospital=needs_hosp,
                    requires_icu=needs_icu,
                    required_hospital_capability=hosp_cap,
                    service_duration_min=round(service_dur, 2),
                )
            )

        return emergencies

    def generate_scenario(
        self,
        *,
        request_count: int | None = None,
        ambulance_count: int | None = None,
        fire_brigade_count: int | None = None,
        rescue_vehicle_count: int | None = None,
        deadline_minutes: float | None = None,
        horizon_minutes: float | None = None,
        scenario_id: str | None = None,
    ) -> ScenarioDataset:
        """Generate a complete, validated synthetic Dhaka scenario."""
        req_count = request_count if request_count is not None else self._assumptions.default_request_count
        amb_count = ambulance_count if ambulance_count is not None else self._assumptions.ambulance_count
        fire_count = fire_brigade_count if fire_brigade_count is not None else self._assumptions.fire_brigade_count
        res_count = rescue_vehicle_count if rescue_vehicle_count is not None else self._assumptions.rescue_vehicle_count
        deadline = deadline_minutes if deadline_minutes is not None else self._assumptions.default_deadline_minutes
        horizon = horizon_minutes if horizon_minutes is not None else self._assumptions.simulation_horizon_minutes

        nodes, edges = self.build_road_network()
        node_map = {n.node_id: n for n in nodes}
        stations = self.build_stations(node_map)
        hospitals = self.build_hospitals(node_map)
        vehicles, teams = self.build_fleet_and_teams(stations, amb_count, fire_count, res_count)
        emergencies = self.build_emergencies(nodes, req_count, deadline, horizon)

        metadata = ScenarioMetadata(
            scenario_id=scenario_id or f"dhaka_synthetic_{req_count}_seed{self._seed_manager.base_seed}",
            seed=self._seed_manager.base_seed,
            data_source="SYNTHETIC_MODEL",
            request_count=req_count,
            vehicle_counts={
                VehicleType.AMBULANCE.value: amb_count,
                VehicleType.FIRE_BRIGADE.value: fire_count,
                VehicleType.RESCUE_VEHICLE.value: res_count,
            },
            deadline_minutes=deadline,
            disclaimer=self._assumptions.synthetic_data_disclaimer,
        )

        dataset = ScenarioDataset(
            metadata=metadata,
            nodes=nodes,
            edges=edges,
            stations=stations,
            hospitals=hospitals,
            vehicles=vehicles,
            rescue_teams=teams,
            emergencies=emergencies,
        )
        validate_dataset(
            dataset,
            dhaka_lat_bounds=self._assumptions.dhaka_lat_bounds,
            dhaka_lon_bounds=self._assumptions.dhaka_lon_bounds,
            enforce_dhaka_bounds=True,
            raise_on_error=True,
        )
        return dataset
