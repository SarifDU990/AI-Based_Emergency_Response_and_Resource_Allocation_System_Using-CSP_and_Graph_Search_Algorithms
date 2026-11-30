# Technical Project Report: AI-Based Emergency Response and Resource Allocation System for Dhaka City Using Constraint Satisfaction Problems and Graph Search Algorithms

**Course**: CSE-4101 & CSE-4111 (Artificial Intelligence Lab) — 4th Year, 1st Semester  
**Codebase Root**: `emergency-response-system/`  
**Verification Baseline**: 69 passing unit/integration tests (`pytest`); reproducible Matrix A & Matrix B benchmarks executed on Python `3.11.9` (Windows 10).

---

## 1. Introduction

Urban emergency response systems operate at the intersection of combinatorial resource scheduling, multi-criteria decision analysis, and dynamic network routing. When simultaneous medical, fire, road accident, and flood incidents arise across a densely populated metropolis such as Dhaka City, dispatchers must assign heterogeneous vehicles and specialist rescue teams, reserve hospital beds or ICU capacity, and compute congestion-aware routes within strict response deadlines. Manual or myopic greedy dispatch easily causes resource starvation, capability mismatches, hospital overcrowding, or stalled dispatches along blocked corridors.

This report documents the design, mathematical formulation, from-scratch algorithmic implementation, dynamic event-driven simulation, experimental benchmarking, and interactive web dashboard for an **AI-Based Emergency Response and Resource Allocation System for Dhaka City**. Rather than calling opaque library shortest-path or constraint-solver APIs, every core artificial intelligence algorithm—Node Consistency, Arc Consistency, AC-3, Backtracking, Conflict-Directed Backjumping (CBJ), Min-Conflicts Local Search, MRV, Degree, LCV, Breadth-First Search (BFS), Uniform Cost Search (UCS), Dijkstra's Algorithm, and A* Search—is implemented cleanly from scratch in Python and verified with independent auditing.

---

## 2. Problem Statement

Given:
1. A directed weighted road network $G = (V, E)$ representing intersections, corridors, distances, speeds, congestion multipliers, one-way restrictions, vehicle-access constraints, and dynamic road blockages across Dhaka City;
2. A time-indexed stream or batch of emergency requests $E = \{e_1, \dots, e_n\}$ characterized by type, location node, severity, casualties, deadline, required capabilities, required vehicle counts ($k_i \ge 1$), rescue team specialization, and optional hospital/ICU requirement;
3. Finite pools of vehicles $V_{\text{fleet}}$, rescue teams $T_{\text{pool}}$, and operational hospitals $H$;

The system must compute and maintain over a continuous horizon $[0, T_{\max}]$ a **hard-constraint-valid allocation plan** and feasible road paths that:
- Strictly satisfy every hard feasibility condition (capability match, route accessibility, deadline compliance, no double-booking of busy resources, hospital bed/ICU conservation, and multi-slot vehicle/team satisfaction);
- Prioritize critical emergencies under resource scarcity;
- Minimize a normalized multi-objective soft penalty $J(A)$ spanning response time, operational cost, travel distance, critical delay penalty, and hospital load imbalance; and
- Dynamically detect and repair impacted allocations whenever roads block/reopen, vehicles fail/recover, teams become unavailable, hospital capacities shift, or new emergencies arrive.

---

## 3. Motivation

- **Addressing Dhaka Urban Complexity**: Dhaka features severe arterial congestion, asymmetric one-way corridors, specialized hospitals concentrated around central hubs (e.g., Shahbagh/DMCH/BSMMU, Banani/Kurmitola), and cascading disruptions during floods or accidents.
- **Pedagogical & Engineering Rigor**: Using `networkx.shortest_path` or an external CP-SAT black box would obscure algorithmic mechanics. Implementing search queues, domain-pruning cascades, conflict sets, heuristic tie-breakers, and heuristic admissibility proofs directly exposes the strengths and failure modes of each classical AI paradigm.
- **Separation of Feasibility and Preference**: Combining hard domain filtering/CSP backtracking with soft cost optimization ensures life-critical rules (such as ICU availability or Hazmat/fire equipment) are never violated for marginal cost savings.
- **Honest Scientific Evaluation**: Synthetic datasets and configurable assumptions (`100`/`150`/`250` requests, `10`/`5`/`15` fleet, `120 min` horizon) are isolated from core solvers via [config/settings.py](../config/settings.py) and explicitly labeled across reports and UI panels.

---

## 4. Objectives

1. Construct an immutable-friendly, schema-validated Dhaka road network representation in NetworkX strictly as a storage layer ([core/graph/dhaka_graph.py](../core/graph/dhaka_graph.py)).
2. Implement BFS, UCS, Dijkstra's Algorithm, and A* Search manually with configurable route metrics (`time`, `distance`, `cost`) and admissible Haversine heuristics ([core/graph/search.py](../core/graph/search.py)).
3. Formulate single-slot and multi-slot emergency resource allocation mathematically as a mixed Unary/Binary/Global CSP paired with a normalized 6-term objective $J(A)$ ([core/csp/model.py](../core/csp/model.py), [core/csp/objective.py](../core/csp/objective.py)).
4. Implement Node Consistency, Arc Consistency, and AC-3 propagation without collapsing $n$-ary global constraints into binary approximations ([core/csp/consistency.py](../core/csp/consistency.py)).
5. Implement and compare 6 CSP search strategies and 3 heuristics (MRV, Degree, LCV) plus an `IndependentConstraintValidator` ([core/csp/solvers.py](../core/csp/solvers.py), [core/csp/heuristics.py](../core/csp/heuristics.py), [core/csp/validator.py](../core/csp/validator.py)).
6. Build an integrated priority + hospital + allocation engine ([core/allocation/](../core/allocation/)) and a 9-event dynamic simulation engine ([core/simulation/engine.py](../core/simulation/engine.py)).
7. Build a reproducible evaluation runner ([core/evaluation/](../core/evaluation/)) and a 10-page interactive Streamlit Command Center ([app.py](../app.py), [ui/](../ui/)).

---

## 5. Background of Relevant AI Concepts

- **Constraint Satisfaction Problems (CSPs)**: Defined as $\langle X, D, C \rangle$ where variables $X = \{X_1, \dots, X_m\}$ take discrete values from finite domains $D = \{D_1, \dots, D_m\}$ subject to hard constraints $C$ of arity $k \in \{1, 2, \dots, m\}$. Consistency algorithms reduce search space *a priori* or during search (MAC/Forward Checking), while constructive search (Backtracking, CBJ) explores partial assignments and local search (Min-Conflicts) repairs complete assignments heuristically.
- **Informed vs. Uninformed Graph Search**: Uninformed breadth-first traversal (BFS) guarantees minimum hop count on unweighted graphs; Uniform Cost Search (UCS) and Dijkstra expand nodes by minimum accumulated path cost $g(n)$ on non-negative edge weights; A* combines $g(n)$ with an admissible heuristic $h(n) \le h^*(n)$ to evaluate $f(n) = g(n) + h(n)$ and focus expansion toward the goal without sacrificing optimality.
- **Dynamic Constraint Satisfaction & Discrete-Event Simulation**: Real-world operations require reactive incremental repair when the underlying graph $G_t$ or domain availability $D_t$ mutates at event timestamps $t_k$.

---

## 6. System Architecture

The codebase follows a clean layered architecture:

```text
+-------------------------------------------------------------------+
|  Presentation Layer: Streamlit 10-Page Command Center (app.py,    |
|  ui/pages/p01..p10, ui/components/{cards,charts,maps}.py, styles) |
+---------------------------------+---------------------------------+
                                  |
+---------------------------------v---------------------------------+
|  Orchestration & Experiment Layer:                                |
|  - SimulationEngine (core/simulation/engine.py)                   |
|  - ResourceAllocationEngine (core/allocation/allocator.py)        |
|  - ReproducibleExperimentRunner (core/evaluation/runner.py)       |
+-----------------+-------------------------------+-----------------+
                  |                               |
+-----------------v-----------------+ +-----------v-----------------+
|  CSP Engine (core/csp/)           | |  Graph Search Engine        |
|  - CSPFormulationBuilder          | |  (core/graph/)              |
|  - consistency.py (NC, AC, AC-3)  | |  - DhakaRoadGraph (storage) |
|  - heuristics.py (MRV, Deg, LCV)  | |  - search.py (BFS/UCS/      |
|  - solvers.py (BT, CBJ, MinCon)   | |    Dijkstra/A* manual)      |
|  - objective.py / validator.py    | |  - GraphTravelOracle        |
+-----------------+-----------------+ +-----------+-----------------+
                  |                               |
+-----------------v-------------------------------v-----------------+
|  Domain Data, Config & Utilities Layer                            |
|  - core/models/ (Emergency, Vehicle, Team, Hospital, Route, Eval) |
|  - core/data/ (Dhaka reference map, generator, validator, I/O)    |
|  - config/ (settings.py, weights.py) & utils/ (geo, seeds, logs)  |
+-------------------------------------------------------------------+
```

Key architectural invariants:
- No circular dependencies between `core/graph`, `core/csp`, and `ui/`.
- Determinism via `SeedManager` (`utils/seed_manager.py`).
- Strict separation between data generation/loading (`core/data/`), AI solvers (`core/csp/`, `core/graph/`), and presentation (`ui/`).

---

## 7. Graph Representation

`DhakaRoadGraph` ([core/graph/dhaka_graph.py](../core/graph/dhaka_graph.py)) wraps a `networkx.DiGraph` strictly as an adjacency container, storing domain metadata on every node and edge (`data_source = "SYNTHETIC_MODEL"` for the built-in Dhaka reference network, including `6` emergency stations and `8` hospitals):
- **Vertices (`RoadNode`)**: `28` Dhaka reference landmarks/intersections (e.g., `N_MOHAKHALI`, `N_FARMGATE`, `N_SHAHBAGH`, `N_MOTIJHEEL`, `N_MIRPUR10`, `N_UTTARA`, `N_BANANI`, `N_GULSHAN2`, `N_DHANMONDI`) with validated WGS-84 coordinates `(lat, lon)` in Dhaka bounding limits `[23.65, 23.95] x [90.30, 90.55]` and node types (intersection, station, hospital hub). Optional OSMnx integration ([core/graph/osmnx_loader.py](../core/graph/osmnx_loader.py)) caches real road graphs offline when explicitly requested.
- **Directed Edges (`RoadEdge`)**: `83` directed links (`41` bidirectional arterials/highways/collectors/locals expanded into `82` directed links + `1` one-way link) carrying:
  - `length_km` (positive geodesic/network distance),
  - `base_speed_kmh` and `congestion_factor` ($\ge 1.0$, configured per road class in [config/weights.py](../config/weights.py): `highway` 50 km/h / 1.35, `arterial` 35 km/h / 1.60, `collector` 25 km/h / 1.75, `local` 18 km/h / 1.50),
  - `is_blocked` flag, `is_one_way`, and `allowed_vehicle_types` (restricting corridors where heavy fire brigades or rescue trucks cannot enter narrow local lanes).
- **Dynamic Edge Weights**: For accessible edge $(u, v)$:
  - `distance`: $\text{length\_km}(u,v)$
  - `time`: $\frac{60 \cdot \text{length\_km}(u,v)}{\text{base\_speed\_kmh}(u,v)} \cdot \text{congestion\_factor}(u,v)$ (minutes)
  - `cost`: linear combination of travel time and distance operating cost.

---

## 8. Mathematical CSP Formulation

Each allocation wave builds a formal CSP instance $\mathcal{P} = \langle X, D, C_{\text{unary}}, C_{\text{binary}}, C_{\text{global}}, J \rangle$ via `CSPFormulationBuilder` ([core/csp/builder.py](../core/csp/builder.py)).

For every emergency $e \in E_{\text{wave}}$ requiring $k_e = \text{required\_vehicle\_count}(e) \ge 1$ units:
- **Multi-slot Vehicle Variables**: $X^{\text{veh}}_{e, s}$ for slot $s \in \{0, \dots, k_e - 1\}$ assigned to vehicle ID $v \in V_{\text{fleet}}$.
- **Multi-slot Team Variables**: $X^{\text{team}}_{e, s}$ for slot $s \in \{0, \dots, k_e - 1\}$ assigned to rescue team ID $t \in T_{\text{pool}}$.
- **Hospital Variable** (only if $e.\text{requires\_hospital} = \text{True}$): $X^{\text{hosp}}_e$ assigned to hospital ID $h \in H$.

This explicitly supports emergencies requiring multiple vehicles and rescue teams without collapsing slots into single-resource assumptions.

---

## 9. Variables and Domains

`CSPVariable` ([core/csp/model.py](../core/csp/model.py)) stores `var_id`, `emergency_id`, `kind` (`VEHICLE`, `TEAM`, `HOSPITAL`), `slot_index`, current mutable `domain: list[str]`, and immutable `initial_domain: tuple[str, ...]`.
- Initial vehicle domains list all `AVAILABLE` (and operational) vehicles; initial team domains list all `AVAILABLE` teams; initial hospital domains list operational hospitals.
- Route travel feasibility and time matrices are precomputed/cached through `GraphTravelOracle` ([core/graph/search.py](../core/graph/search.py)) using the configured manual Graph Search algorithm (`astar` by default), mapping $(u_{\text{start}}, u_{\text{goal}}, \text{vehicle\_type}) \mapsto (\text{found}, \text{time}, \text{dist}, \text{path})$.

---

## 10. Hard and Soft Constraints

### Hard Constraints (Must Hold 100%)
1. **Unary Constraints ($C_{\text{unary}}$)**:
   - *Vehicle Capability & Type*: $v$ is available, operational, satisfies `required_vehicle_types(e)` and `required_vehicle_capabilities(e)`, and `passenger_capacity` / equipment rules.
   - *Reachability & Deadline (Station $\to$ Scene)*: Valid accessible route exists from `v.current_node` to `e.location_node`, and for non-hospital emergencies arrival time $t_{\text{now}} + \tau(v \to e) \le e.\text{deadline\_min}$.
   - *Team Specialization & Capability*: $t$ is available and matches `required_team_skill(e)` and `required_team_capabilities(e)`.
   - *Hospital Eligibility & Beds*: $h$ is operational, supports `required_hospital_capability(e)`, has regular beds $\ge b_e = \max(1, e.\text{affected\_people})$, ICU beds $\ge b_e$ if $e.\text{requires\_icu}$, and reachable from `e.location_node`.
2. **Binary Constraints ($C_{\text{binary}}$)**:
   - *Resource Mutual Exclusion*: Two distinct vehicle slots cannot receive the same vehicle ($X^{\text{veh}}_{e,s} \ne X^{\text{veh}}_{e',s'}$); two distinct team slots cannot receive the same team ($X^{\text{team}}_{e,s} \ne X^{\text{team}}_{e',s'}$).
   - *Same-Emergency Total-Trip Deadline Coupling* ($X^{\text{veh}}_{e,s} \leftrightarrow X^{\text{hosp}}_e$): When $e.\text{requires\_hospital}$, total response time $t_{\text{now}} + \tau_{\text{eff}}(v \to e) + \tau(e \to h) \le e.\text{deadline\_min}$ and reachable.
   - *Hospital-to-Vehicle Transport Coupling* and *Multi-slot Ordering Symmetry Breaking* ($X^{\text{veh}}_{e,0} < X^{\text{veh}}_{e,1}$ lexicographically to avoid duplicate slot permutations).
3. **Global Constraints ($C_{\text{global}}$, $n$-ary)**:
   - *Hospital Regular Bed Conservation*: $\sum_{e: X^{\text{hosp}}_e = h} b_e \le h.\text{available\_beds}\quad \forall h \in H$.
   - *Hospital ICU Bed Conservation*: $\sum_{e: X^{\text{hosp}}_e = h \wedge e.\text{requires\_icu}} b_e \le h.\text{available\_icu\_beds}\quad \forall h \in H$.
   - *Distinctness & Multi-slot Integrity Verification*: Audited independently in [core/csp/validator.py](../core/csp/validator.py).

### Soft Objectives $J(A)$ (Normalized Multi-Objective Penalty $\in [0, 1]$)
Implemented in `ObjectiveEvaluator` ([core/csp/objective.py](../core/csp/objective.py)) using `SoftObjectiveWeights` ([config/weights.py](../config/weights.py)):

$$J(A) = \frac{w_{\text{resp}}\bar{T}_{\text{resp}} + w_{\text{cost}}\bar{C}_{\text{op}} + w_{\text{dist}}\bar{D}_{\text{trav}} + w_{\text{crit}}\bar{P}_{\text{crit}} + w_{\text{bal}}I_{\text{hosp}} + w_{\text{slack}}\bar{S}_{\text{slack}}}{\sum w}$$

Default configured weights (`config/weights.py`):
- `response_time_weight = 0.30`
- `operational_cost_weight = 0.20`
- `travel_distance_weight = 0.15`
- `critical_priority_weight = 0.20`
- `hospital_load_balance_weight = 0.15` (measured via scaled standard deviation $2\sigma_{\text{occ}} \in [0, 1]$ across operational hospitals)
- `deadline_slack_penalty_weight = 0.0` (configurable additional penalty when arrival exceeds 50% of deadline span).

---

## 11. Node Consistency

`enforce_node_consistency()` ([core/csp/consistency.py](../core/csp/consistency.py)) iterates through each variable $X_i$ and filters every candidate $v \in D_i$ against all `UnaryConstraint` objects bound to $X_i$. Invalid values are removed from a working domain snapshot (`domains_after`), returning an immutable `ConsistencyResult` detailing `domains_before`, `domains_after`, `pruned_values`, `total_pruned`, `empty_domain_var`, and optional `trace`.

---

## 12. Arc Consistency and AC-3

- **Pairwise Arc Revision (`revise` & `enforce_arc_consistency`)**: Ensures every value $x \in D(X_i)$ has at least one compatible support $y \in D(X_j)$ satisfying every `BinaryConstraint` between $X_i$ and $X_j$ (not merely $x \ne y$ duplicate removal, because hospital-to-vehicle deadline constraints and symmetry breaking are heterogeneous predicates).
- **Queue-Based AC-3 (`enforce_ac3`)**: Initializes a `collections.deque` containing all directed arcs $(X_i, X_j)$ for binary constraints; whenever `revise(Xi, Xj)` removes values from $D(X_i)$, checks for an empty domain (returning `is_consistent=False` immediately with `empty_domain_var=Xi`) and re-enqueues neighboring arcs $(X_k, X_i)$ for all binary neighbors $X_k \ne X_j$.
- **Important Global-Constraint Boundary**: As documented at the top of [core/csp/consistency.py](../core/csp/consistency.py), AC-3 operates strictly on arity-1/arity-2 constraints; $n$-ary hospital bed/ICU conservation (`GlobalConstraint`) cannot be faithfully represented as binary edges and is therefore checked incrementally during search and verified in `IndependentConstraintValidator`.

---

## 13. Backtracking

`solve_backtracking()` ([core/csp/solvers.py](../core/csp/solvers.py)) performs recursive depth-first assignment:
- **Propagation Modes**: Supports `"none"`, `"forward_checking"` (prunes neighboring unassigned domains upon each trial assignment and checks incremental global constraints), and `"ac3"` (MAC — Maintaining Arc Consistency after assignment).
- **Domain Restoration**: Saves snapshot copies cleanly before recursive calls and restores them on failure.
- **Counters & Termination**: Tracks `explored_nodes`, `constraint_checks`, `backtracks`, `peak_memory_kb` (via `tracemalloc`), `max_search_steps`, and `timeout_seconds`, returning the first hard-valid solution along with `ObjectiveEvaluator` diagnostics.

---

## 14. Conflict-Directed Backjumping

`solve_backjumping()` ([core/csp/solvers.py](../core/csp/solvers.py)) implements genuine Gaschnig/Prosser-style **Conflict-Directed Backjumping (CBJ)**:
- Each variable $X_k$ maintains a `conflict_set[k]` recording the assignment depths (ancestor variables) responsible for ruling out domain values during unary/binary/global checks.
- On a dead end at level $d$ (no consistent value in $D(X_d)$), CBJ computes `culprit = max(conflict_set[d])`.
- If `culprit < d - 1`, instead of retreating chronologically to $d - 1$, it increments `backjumps += 1`, jumps directly back to `culprit` (unassigning intermediate variables cleanly), and **merges** conflict sets: $\text{conflict\_set}[\text{culprit}] \leftarrow \text{conflict\_set}[\text{culprit}] \cup (\text{conflict\_set}[d] \setminus \{\text{culprit}\})$.
- When `culprit == d - 1`, CBJ reduces smoothly to chronological backtracking, incrementing `backtracks` instead.

---

## 15. Local Search

`solve_min_conflicts()` ([core/csp/solvers.py](../core/csp/solvers.py)) implements **Min-Conflicts Local Search**:
- Generates a seeded initial complete assignment across variables (preferring least-conflicting initial values).
- Iteratively scans violated constraints (binary + global hospital capacity/distinctness), selects a conflicting variable at random using a seeded `random.Random` instance, and selects the domain value minimizing total remaining hard conflicts (ties broken deterministically or via seeded choice; occasional random restarts controlled by `local_search_restart_prob`).
- Incomplete by nature: excels when many valid solutions exist (low latency and minimal memory), but cannot prove unsatisfiability on over-constrained instances.

---

## 16. CSP Heuristics (MRV, Degree, LCV)

Implemented in [core/csp/heuristics.py](../core/csp/heuristics.py):
1. **MRV (Minimum Remaining Values)**: Chooses the unassigned variable with fewest remaining legal domain values (`len(domains[var_id])`), failing early to prune futile subtrees.
2. **Degree Heuristic**: Breaks MRV ties by counting the highest number of binary constraints to *other unassigned variables*.
3. **LCV (Least Constraining Value)**: Sorts candidate values for the chosen variable in ascending order of how many compatible values they eliminate across neighboring unassigned variables' domains. (Note: computing LCV checks incurs $O(d \cdot \text{deg} \cdot d)$ extra constraint evaluations per node, which creates a runtime vs. branching-factor trade-off studied in Section 25.)

---

## 17. Graph Search Algorithms (BFS, UCS, Dijkstra, A*)

Implemented completely from scratch in [core/graph/search.py](../core/graph/search.py):
- **BFS**: Uses `collections.deque`, expands by FIFO hop order, maintains `visited` and `parent` maps, optimal only for unweighted hop count.
- **UCS**: Uses `heapq` priority queue ordered by accumulated path cost $g(n)$, stops on popping `goal_node` (optimal under non-negative weights).
- **Dijkstra**: Independent priority-queue implementation maintaining `best_cost` map, discarding stale `(cost, node)` heap entries when `cost > best_cost[node]`.
- **A* Search**: Uses $f(n) = g(n) + h(n)$ with admissible Haversine lower bounds:
  - `metric == "distance"`: $h(n) = \text{haversine\_km}(n, \text{goal})$ (always $\le$ road path length).
  - `metric == "time"`: $h(n) = \frac{60 \cdot \text{haversine\_km}(n, \text{goal})}{v_{\max}}$, where $v_{\max}$ is the maximum road speed across the entire graph (`edge.base_speed_kmh` with $\text{congestion\_factor} \ge 1.0$), ensuring $h(n) \le h^*(n)$ (both admissible and consistent by triangle inequality on geodesic distance).

---

## 18. Emergency Priority Modeling

`EmergencyPriorityEngine` ([core/allocation/priority.py](../core/allocation/priority.py)) computes a bounded urgency score $P(e) \in [0, 1]$ from four normalized terms ([config/weights.py](../config/weights.py)):

$$P(e) = \frac{w_s S_{\text{norm}} + w_c C_{\text{norm}} + w_u U_{\text{norm}} + w_t T_{\text{norm}}}{w_s + w_c + w_u + w_t}$$

- $S_{\text{norm}} = \text{severity\_rank} / 4.0$ (`LOW=1`, `MEDIUM=2`, `HIGH=3`, `CRITICAL=4`) — weight `0.45`
- $C_{\text{norm}} = \min(1.0,\ \text{affected\_people} / \text{max\_affected\_ref})$ (`ref = 10`) — weight `0.25`
- $U_{\text{norm}} = 1.0 - \min(1.0,\ \max(0, \text{deadline} - t_{\text{now}}) / \text{horizon\_ref})$ (`ref = 120 min`) — weight `0.20`
- $T_{\text{norm}} \in \{0.75\text{ Flood}, 0.85\text{ Road Accident}, 0.90\text{ Medical}, 1.0\text{ Fire}\}$ — weight `0.10`

---

## 19. Resource Allocation Workflow

`ResourceAllocationEngine` ([core/allocation/allocator.py](../core/allocation/allocator.py)) runs a documented 11-step workflow:
1. Score and sort emergencies descending by priority (`EmergencyPriorityEngine`).
2. Rank candidate hospitals per hospital-requiring emergency (`HospitalAllocationEngine`).
3. Pre-warm / query shortest accessible routes via `GraphTravelOracle` (manual BFS/UCS/Dijkstra/A*).
4. Construct the formal `CSPProblem` (including multi-slot variables when `required_vehicle_count > 1`).
5. Run preliminary domain/shortage diagnostics (`_diagnose_emergency_feasibility`).
6. Solve using the configured CSP solver (`backtracking`, `backtracking_mrv`, `backtracking_mrv_degree`, `backtracking_mrv_degree_lcv`, `backjumping`, or `min_conflicts`).
7. If `allow_priority_subset_fallback=True` and the full batch exceeds fleet supply, iteratively greedily include emergencies in strict priority order while preserving hard-CSP validity at each step, marking remaining requests `pending`.
8. Audit the resulting plan through `IndependentConstraintValidator`.
9. Compute `ObjectiveBreakdown` ($J(A)$).
10. Optionally commit state transitions (`AVAILABLE` $\to$ `EN_ROUTE`) onto vehicles, teams, and hospital beds.
11. Return `DetailedAllocationOutcome` with clear separation between assigned, pending, unassignable emergencies, shortages, and deadline violations.

---

## 20. Hospital Selection Model

`HospitalAllocationEngine` ([core/allocation/hospital.py](../core/allocation/hospital.py)) evaluates each hospital on:
- **Hard Eligibility Gates**: `is_operational`, `supported_capabilities` match, `available_beds >= max(1, affected_people)`, `available_icu_beds >= beds_needed` when `requires_icu`, and accessible graph route.
- **Suitability Scoring**: Combines route travel time, route distance, and post-admission occupancy ratio (`occupancy_ratio_after`) so nearby capable hospitals are preferred while avoiding saturating a single facility.

---

## 21. Dynamic Simulation Engine

`SimulationEngine` ([core/simulation/engine.py](../core/simulation/engine.py)) executes a discrete-event chronological loop over `[0, horizon_minutes]`:
- **Handled Event Types**: `NEW_EMERGENCY`, `ROAD_BLOCKED`, `ROAD_REOPENED`, `VEHICLE_BREAKDOWN`, `VEHICLE_AVAILABLE`, `TEAM_UNAVAILABLE`, `HOSPITAL_CAPACITY_CHANGED`, `EMERGENCY_CANCELLED`, `EMERGENCY_COMPLETED` (plus internal transition milestones).
- **Controls**: `start()`, `pause()`, `resume()`, `step()`, `reset()`, `run_to_end()`, and adjustable simulation speed.
- **Consistency Guarantees**: Busy resources (`EN_ROUTE`, `AT_SCENE`, `TRANSPORTING`) are never double-assigned; road blockages immediately inspect all active allocations, rerouting along detours if still within deadline, or cleanly releasing the emergency back to `PENDING` (freeing vehicle/team/hospital slots for reallocation) when no valid route remains; vehicle breakdowns release impacted incidents cleanly and trigger reallocation over pending queues once vehicles recover or complete earlier incidents.

---

## 22. Streamlit Command Center Architecture

The web frontend ([app.py](../app.py), [ui/](../ui/)) uses CSS-styled cards, dual Light/Dark themes (`ui/styles/light.css`, `dark.css`), centralized reactive session management (`ui/state.py`), Folium geographic overlays (`ui/components/maps.py`), Plotly analytical figures (`ui/components/charts.py`), and 10 specialized operational pages ([ui/navigation.py](../ui/navigation.py)). Zero business logic lives inside UI files; every dashboard action calls `core/` directly.

---

## 23. Dataset Design

Built in [core/data/](../core/data/) using [dhaka_reference.py](../core/data/dhaka_reference.py) and `ScenarioGenerator` ([generator.py](../core/data/generator.py)):
- **Road Graph**: `28` named Dhaka hubs connected by `83` directed links (`6` emergency stations, `8` hospitals; `data_source = "SYNTHETIC_MODEL"`) across 4 road classes (`highway`, `arterial`, `collector`, `local`).
- **Pre-generated Scenarios**: Persisted under [data/scenarios/](../data/scenarios/) (`dhaka_sample_100`, `dhaka_sample_150.json`, `dhaka_sample_250.json`).
- **Validation**: `DatasetValidator` ([core/data/validator.py](../core/data/validator.py)) rejects duplicate IDs, non-positive speeds, invalid coordinates, missing node references, or inconsistent capacities.

---

## 24. Experimental Evaluation Setup

Executed reproducibly via [scripts/run_academic_experiments.py](../scripts/run_academic_experiments.py) backed by `ReproducibleExperimentRunner` ([core/evaluation/runner.py](../core/evaluation/runner.py)):
- **Environment**: Python `3.11.9`, Windows 10, 4 CPUs, `base_seed = 42`, `3` stochastic trials for Min-Conflicts and `1` deterministic trial per deterministic solver per scenario.
- **Matrix A (Scaling & Road Blockage)**: `request_counts = [100, 150, 250]` × `road_blockage_pcts = [0%, 10%, 20%, 30%]`, `100%` availability, `mixed` severity (`12` system scenarios, `csp_wave_size = 6`, `6` route queries per scenario).
- **Matrix B (Resource Scarcity & Severity)**: `request_count = 100` × `road_blockage_pcts = [0%, 10%]` × `resource_availability_pcts = [100%, 75%, 50%]` × `severity_presets = [low, medium, high, mixed]` (`24` system scenarios).

---

## 25. Experimental Results and Comparative Analysis

*(All figures below are quoted directly from saved runs under [docs/experiment_results/](experiment_results/).)*

- **CSP Comparison (Matrix A — 12 Scenarios)**: On 6-emergency CSP waves, 4 of 12 scenarios had $0\%$ wave feasibility due to severe 30% blockages or local shortages across all solvers (`66.67%` success rate for all 6 solvers). Among runs, **Backtracking + MRV** (`20.3034 ms` mean runtime) and **Backtracking + MRV + Degree** (`20.6323 ms`) reduced Basic Backtracking runtime (`48.2656 ms`) by **> 2.3x**. Conversely, **Backtracking + MRV + Degree + LCV** jumped to `102.6234 ms` because computing binary constraint-elimination counts across unassigned neighbors at every node cost more CPU time than the search savings on shallow trees. **Min-Conflicts** was fastest (`16.9820 ms`, lowest memory `24.8248 KB`) with slightly higher mean objective penalty (`0.2410` vs `0.2352`).
- **CSP Comparison (Matrix B — 24 Scenarios)**: All 6 solvers achieved `100.0%` success on the 6-emergency wave (`0` backtracks, `0` backjumps after domain pre-filtering): MRV averaged `24.4043 ms` vs Basic `68.8935 ms` and LCV `136.0283 ms`, while Min-Conflicts averaged `18.6365 ms` (objective `0.2438` vs `0.1977`).
- **Graph Search Comparison**: Across 72 route queries in Matrix A (`91.67%` path availability due to severe blockage scenarios) and 144 queries in Matrix B (`100.0%` availability):
  - **UCS, Dijkstra, and A\*** achieved **identical minimum travel time** (`26.1282 min` in Matrix A, `24.6398 min` in Matrix B), outperforming unweighted **BFS** (`27.5956 min` / `26.0866 min`).
  - **A\*** cut expanded nodes by **~32% in Matrix A** (`9.0` vs `13.28` for UCS/Dijkstra, and `13.39` for BFS) and **~38.6% in Matrix B** (`9.24` vs `15.05`), though its per-node pure-Python Haversine trigonometric evaluation made wall-clock mean (`0.7565 ms` / `0.6972 ms`) higher than UCS (`0.1799 ms` / `0.2303 ms`) on the 28-node network.
- **System KPI Scaling**: As requests rose `100 -> 150 -> 250` with a fixed 30-vehicle fleet (10/5/15) over a 120-minute horizon, `0%`-blockage coverage dropped `77.0% -> 56.0% -> 35.2%` while deadline violations rose `15.0% -> 28.67% -> 36.0%`. Adding `30%` blockage dropped 100-request coverage from `77.0%` to `61.0%` and 250-request coverage from `35.2%` to `19.2%`, with `100.0%` hard-constraint validity across every scenario (`36 / 36` total). Full tables appear in [EXPERIMENTAL_RESULTS.md](EXPERIMENTAL_RESULTS.md).

---

## 26. Key Findings

1. **MRV Consistently Accelerates Constructive Search (~2.3–2.8x faster than Basic BT)** without weakening completeness or hard-constraint soundness.
2. **Heuristic Overhead Matters on Small Graphs/Waves**: LCV and Haversine A* dramatically prune node counts (`~32–39%` fewer nodes in A*), yet on compact domains/28-node networks their per-node Python computation exceeds raw expansion savings — underscoring the importance of reporting both *expanded nodes* and *wall-clock latency*.
3. **Fleet Sizing Dictates Urban Coverage Ceiling**: With `30` total vehicles (`10/5/15`) and realistic 35–40 min round-trip mission durations over 120 minutes, coverage saturates around `~77%` at 100 requests and drops smoothly under `75%`/`50%` availability (`~57–59%` and `~42–43%`).
4. **Dynamic Rerouting Recovers Detours Safely**: Live road blockages force immediate route recomputation or graceful emergency re-queuing without double-booking or violating hard constraints (`validate_simulation_history().is_valid == True`).

---

## 27. Practical Feasibility Assessment

The software architecture, strict hard-constraint audit trail, and event-driven state machine are engineering-ready as a **decision-support prototype and training sandbox**. Transitioning to live municipal Dhaka emergency deployment (e.g., 999 dispatch) would additionally require live GPS telemetry feeds, dynamic speed APIs, ambulance Turnaround/Cleaning delays, and persistent database backing rather than in-memory state.

---

## 28. Limitations

1. Synthetic 28-node / 83-directed-edge graph (`6` emergency stations, `8` hospitals; `SYNTHETIC_MODEL`) abstracts micro-level alleys and turn restrictions unless paired with an OSMnx road extract.
2. Constructive CSP solvers stop at first hard-valid plan (`guarantees_optimality = False`), optimizing $J(A)$ opportunistically through variable/value ordering and subset fallback rather than exhaustive Branch-and-Bound.
3. Static travel-time edge weights do not drift autonomously over time of day unless updated via simulation events.
4. Min-Conflicts local search is incomplete and cannot certify unsatisfiability when resources are exhausted.

---

## 29. Ethical and Safety Considerations

- **No Silent Hard-Constraint Relaxation**: Hospital ICU capacity, firefighting capability, and route reachability are hard constraints; the system reports shortages explicitly instead of dispatching incompatible units.
- **Equitable Priority Transparency**: Priority weights (`0.45 / 0.25 / 0.20 / 0.10`) are inspectable and configurable to avoid opaque triage bias, while hospital load-balancing avoids exhausting one public hospital when peer facilities remain open.
- **Synthetic Data Labeling**: Every experiment summary and dashboard view explicitly states that counts are simulation assumptions.

---

## 30. Future Work

- **Anytime Branch-and-Bound / LNS Optimization**: Use MRV/CBJ for an instant feasible baseline, then refine soft cost $J(A)$ within remaining millisecond budgets.
- **Large-Scale Cached OSMnx Benchmarks**: Benchmark A* vs. Dijkstra on 2,000–10,000 intersection Dhaka OSM graphs where node-expansion savings dominate trigonometric overhead.
- **Multi-Depot Proactive Repositioning**: Predictive standby relocation during low-demand intervals.

---

## 31. Conclusion

This project demonstrates how classical AI techniques—AC-3 constraint propagation, Conflict-Directed Backjumping, Min-Conflicts Local Search, variable/value ordering heuristics, and manual weighted graph search—integrate coherently into a realistic Dhaka emergency operations engine. Supported by 69 automated QA tests, full experimental raw datasets across 36 system scenarios, a reproducible CLI live demo, and a 10-page Command Center, the system validates both algorithmic correctness and operational trade-offs transparently.
