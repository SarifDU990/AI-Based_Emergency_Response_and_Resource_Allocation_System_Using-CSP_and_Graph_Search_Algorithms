# Architecture & Assumptions Notes

## Configurable Experimental Assumptions
- **Request Tiers**: `100`, `150`, `250` (configurable via `ExperimentalAssumptions.request_count_presets` and `.env`).
- **Vehicle Fleet**: `10` Ambulances, `5` Fire Trucks, `15` Rescue Vans (`30` total by default, configurable).
- **Deadline / Horizon**: `120.0` minutes default response cap / simulation horizon (configurable).
- **Allocation Modes**: `single_wave` (strict simultaneous assignment) and `multi_trip` (time-windowed reuse).
- **Graph Source**: `synthetic` (offline deterministic Dhaka topology) vs. `osmnx_cached` (cached real OSMnx extract).

## Strict Layer Boundaries
- `config/`: Immutable settings and weight dataclasses.
- `core/models/`: Validated domain entities with zero algorithm or UI dependencies.
- `utils/`: Exceptions, logging factory, deterministic `SeedManager`, input validators.
- `core/{data,graph,csp,allocation,simulation,evaluation}/`: Domain and AI algorithm packages (implemented incrementally in Phases 2–6).
- `ui/` and `app.py`: Presentation layer only.
