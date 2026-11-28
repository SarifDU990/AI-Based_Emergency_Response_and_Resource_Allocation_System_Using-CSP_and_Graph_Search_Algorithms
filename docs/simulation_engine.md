# Dynamic Event-Driven Simulation Engine

## 1. Time Management: Simulation Time vs. Wall-Clock Time
- **Simulation Time (`sim_time_min`)**: Deterministic discrete minutes within the scenario horizon (e.g. `0.0 -> 120.0` min). All emergency deadlines, travel durations, scheduled arrivals, and event timestamps operate exclusively in simulation time.
- **Real Wall-Clock Time (`wall_clock_elapsed_sec`)**: Cumulative CPU execution seconds recorded via `time.perf_counter()` during `start()`, `step()`, and `step_next_event()`.
- **Adjustable Speed (`speed_multiplier`)**: Scales simulation step size when `apply_speed=True` (for interactive UI playback) without distorting underlying physics or travel-time mathematics.

---

## 2. Supported Event Types (All 9 Categories)
1. `NEW_EMERGENCY` — Registers a dynamic emergency and triggers priority-ordered allocation.
2. `ROAD_BLOCKED` — Blocks road edge(s); inspects active routes, recalculates detours using manual graph search, preserves still-valid assignments, and releases/reallocates only infeasible ones.
3. `ROAD_REOPENED` — Reopens road edge(s) and retries waiting emergencies.
4. `VEHICLE_BREAKDOWN` / `VEHICLE_FAILED` — Marks vehicle `FAILED`, frees partner team & hospital beds of its active emergency, and triggers reallocation.
5. `VEHICLE_AVAILABLE` / `VEHICLE_RECOVERED` — Restores vehicle availability and dispatches waiting emergencies.
6. `TEAM_UNAVAILABLE` — Marks rescue team unavailable, releases active assignment resources, and triggers reallocation.
7. `HOSPITAL_CAPACITY_CHANGED` — Adjusts regular/ICU beds or operational status; evicts & reallocates active incoming patients if a hospital closes.
8. `EMERGENCY_CANCELLED` — Cancels emergency and frees any assigned vehicle, team, and hospital bed.
9. `ASSIGNMENT_COMPLETED` / `EMERGENCY_COMPLETED` — Fires automatically at `completion_time_min` (or manually), updates resource coordinates, frees vehicles/teams for multi-trip dispatch, and triggers next wave.

---

## 3. Hard-Constraint Preservation During Dynamic Reallocation
- Busy vehicles and teams (`DISPATCHED`, `ON_SCENE`, `RETURNING`, `FAILED`) are strictly excluded from reallocation candidate sets.
- Unaffected active assignments remain untouched.
- Every new allocation batch is independently audited by `IndependentConstraintValidator` before committing to live state, and `validate_simulation_history()` verifies zero time-window overlap across the entire simulation run.
