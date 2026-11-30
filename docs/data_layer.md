# Data Layer Documentation

## 1. Synthetic Data Disclaimer & Provenance
All generated datasets (`data/scenarios/dhaka_sample_100/`, `dhaka_sample_100.json`, `dhaka_sample_150.json`, `dhaka_sample_250.json`) are **synthetic experimental datasets** (`data_source = "SYNTHETIC_MODEL"`).
- Road topology consists of `28` Dhaka reference nodes and `83` directed edges (`6` emergency stations, `8` hospitals), with node coordinates representing approximate zone centroids within Dhaka City (`lat` in `[23.65, 23.95]`, `lon` in `[90.30, 90.55]`) for plausible spatial graph structure.
- Emergency counts (`100`, `150`, `250`), fleet counts (`10` Ambulances, `5` Fire Brigades, `15` Rescue Vehicles), `120`-minute deadlines, road speeds, congestion factors, and hospital bed/ICU counts are **configurable simulation parameters** and do **not** represent real Dhaka municipal emergency statistics.

## 2. Validated Data Models (`core/models/`)
1. **`EmergencyRequest`**: `emergency_id`, `emergency_type` (`medical`, `fire`, `road_accident`, `flood`), `location_node`, `lat`, `lon`, `severity`, `affected_people`, `deadline_min`, `required_vehicle_capabilities`, `required_team_capabilities`, `status`, `created_at_min`, plus hospital/team compatibility fields.
2. **`Vehicle`**: `resource_id`, `resource_type` (`ambulance`, `fire_brigade`, `rescue_vehicle`), `current_node`, `base_node`, `station_id`, `lat`, `lon`, `capacity`, `personnel_capacity`, `capabilities`, `status`, `operating_cost`, `current_assignment`.
3. **`RescueTeam`**: `resource_id`, `resource_type` (`paramedic`, `firefighter`, `rescue_specialist`, `flood_response`), `current_node`, `base_node`, `station_id`, `lat`, `lon`, `capacity`, `capabilities`, `status`, `operating_cost`, `current_assignment`.
4. **`Hospital`**: `hospital_id`, `name`, `node_id`, `zone`, `lat`, `lon`, `total_beds`, `available_beds`, `total_icu_beds`, `available_icu_beds`, `supported_capabilities`, `trauma_level`, `is_operational`.
5. **`EmergencyStation`**: `station_id`, `name`, `station_type`, `node_id`, `zone`, `lat`, `lon`, `capacity`.
6. **`RoadNode`**: `node_id`, `name`, `zone`, `lat`, `lon`, `node_type`.
7. **`RoadEdge`**: `edge_id`, `u`, `v`, `length_km`, `road_class`, `base_speed_kmh`, `congestion_factor`, `is_blocked`, `blockage_reason`.
8. **`AllocationResult`** (+ `AllocationPlan`, `ValidationReport`): `emergency_id`, `vehicle_id`, `team_id`, `hospital_id`, `to_scene_path`, `to_hospital_path`, `dispatch_time_min`, `arrival_time_min`, `completion_time_min`, `total_distance_km`, `operating_cost`, `soft_penalty`, `hard_constraints_valid`.
9. **`RouteResult`**: `algorithm`, `start_node`, `goal_node`, `found`, `path`, `total_cost`, `total_distance_km`, `total_time_min`, `hop_count`, `nodes_expanded`, `runtime_ms`.
10. **`SimulationEvent`** (+ `SimulationSnapshot`, `ScenarioMetadata`): `event_id`, `time_min`, `event_type`, `description`, `payload`.
11. **`ExperimentResult`**: `run_id`, `algorithm_name`, `heuristic_config`, `dataset_id`, `seed`, `runtime_ms`, `nodes_expanded`, `backtracks`, `domain_prunings`, `feasible`, `assigned_count`, `total_requests`, `avg_response_time_min`, `total_cost`, `hard_constraints_valid`.

## 3. Data Validation Rules (`core/data/validator.py` & `utils/validators.py`)
- **Uniqueness**: Rejects duplicate IDs across nodes, edges, stations, hospitals, vehicles, rescue teams, and emergency requests.
- **Referential Integrity**: Ensures every edge endpoint, station node, hospital node, vehicle/team node & station, emergency location node, and active assignment ID resolves to an existing entity.
- **Coordinate & Physical Bounds**: Enforces WGS84 limits (`lat` in `[-90, 90]`, `lon` in `[-180, 180]`), Dhaka bounding box check when enabled, non-self-loop edges, `congestion_factor >= 1.0`, `available_beds <= total_beds`, `available_icu_beds <= total_icu_beds`, and warns if an edge length is physically shorter than Haversine distance.
- **CSV & JSON Error Handling**: Missing files, malformed JSON, missing CSV columns/fields, invalid enums, or invalid numeric values raise `ValidationError` with exact row/field context.
