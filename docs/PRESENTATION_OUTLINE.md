# Presentation Outline (15 Slides)

**Project Title**: AI-Based Emergency Response and Resource Allocation System for Dhaka City Using Constraint Satisfaction Problems and Graph Search Algorithms

---

## 1. Title
- **Slide Title**: AI-Based Emergency Response and Resource Allocation System for Dhaka City
- **Subtitle**: Integrating From-Scratch CSP Solvers, Manual Graph Search, and Dynamic Simulation
- **Metadata**: CSE-4101 & CSE-4111 (Artificial Intelligence Lab), Department of CSE, University of Dhaka
- **Visual**: System branding banner + core stack summary (`Python 3.11`, `NetworkX storage`, `Streamlit`, `69 Pytest Passing`).

## 2. Problem Background
- Urban emergencies (medical trauma, fire, traffic accidents, floods) arrive concurrently under hard deadlines.
- Heterogeneous requirements: Ambulances vs. Fire Brigades vs. Rescue Vehicles, specialized rescue teams, hospital regular/ICU beds, and multi-vehicle incidents.
- Why naive greedy assignment fails: causes double-booking risk, capability mismatch, blocked-corridor deadlocks, and hospital saturation.

## 3. Dhaka Emergency Context
- Directed urban corridors across `28` Dhaka reference landmarks (`28` nodes, `83` directed edges; `6` emergency stations, `8` hospitals; `data_source = "SYNTHETIC_MODEL"` covering Mohakhali, Farmgate, Shahbagh, Motijheel, Mirpur-10, Uttara, Banani, Gulshan, Dhanmondi).
- Realistic structural challenges modeled: asymmetric one-way roads, congestion factors (`1.35x` highway to `1.75x` collector), heavy-vehicle lane restrictions, and live corridor blockages.
- *Explicit Academic Disclosure*: Counts (`100/150/250` requests, `10/5/15` vehicles, `120 min` horizon) are configurable synthetic assumptions, not real Dhaka statistics.

## 4. Objectives
1. Implement **Node Consistency**, **Arc Consistency**, and **AC-3** from scratch without collapsing $n$-ary global constraints.
2. Implement **6 CSP search strategies** (BT, +MRV, +Degree, +LCV, CBJ, Min-Conflicts) and **4 Graph Search algorithms** (BFS, UCS, Dijkstra, A*) cleanly in Python without built-in NetworkX solvers.
3. Integrate priority scoring, multi-vehicle dispatch, and hospital bed/ICU selection into an event-driven simulation loop.
4. Deliver a 10-page Streamlit Command Center and reproducible benchmark evaluation.

## 5. System Overview
- Clean 4-layer architecture diagram:
  1. `core/models` + `core/data` + `config/` (Typed entities, SeedManager, validation).
  2. `core/graph` (Storage + BFS/UCS/Dijkstra/A* + `GraphTravelOracle`).
  3. `core/csp` (Model builder, AC-3, Heuristics, 6 Solvers, `IndependentConstraintValidator`).
  4. `core/allocation` + `core/simulation` + `ui/` (Priority, Hospitals, 9 dynamic events, 10-page dashboard).

## 6. Road Graph Model
- `DhakaRoadGraph` wraps `nx.DiGraph` strictly for storage/adjacency.
- Multi-metric edge weights (`distance` km, `time` min with congestion multiplier, `cost`).
- Dynamic mutability: road blockages, reopenings, one-way flags, and vehicle-class edge permissions.

## 7. CSP Mathematical Formulation
- Variables per emergency wave: multi-slot $X^{\text{veh}}_{e,s}$, $X^{\text{team}}_{e,s}$ ($s = 0 \dots k_e-1$), and $X^{\text{hosp}}_e$ (if medical/hospital needed).
- Hard constraints split cleanly by arity: Unary (capability, reachability, beds), Binary (distinctness, coupled trip deadline, slot ordering), Global $n$-ary (hospital regular & ICU capacity conservation).
- Soft Objective $J(A) \in [0, 1]$ balancing response time (`0.30`), operational cost (`0.20`), critical penalty (`0.20`), distance (`0.15`), and hospital load balance (`0.15`).

## 8. CSP Algorithms
- **Consistency**: Node Consistency (`UnaryConstraint`), Arc Consistency + `REVISE` (`BinaryConstraint`), Queue-based AC-3 with empty-domain halt.
- **Constructive & Local Search**: Backtracking (with FC/AC-3 propagation), MRV (`2.38x–2.82x` faster than Basic), Degree tie-breaker, LCV value ordering, true Conflict-Directed Backjumping (culprit conflict-set merging), and Min-Conflicts Local Search.

## 9. Graph Search Algorithms
- Strict from-scratch implementations: `deque` BFS, `heapq` UCS, independent Dijkstra with lazy stale-pop discard, and A* using admissible Haversine lower bounds ($h(n) = d_{\text{Haversine}} / v_{\max}$).
- Live trace comparison (`N_MOHAKHALI -> N_SHAHBAGH`): BFS `12` nodes, UCS `9`, Dijkstra `9`, A* **`3` nodes** at identical optimal `10.04 min` (`5.71 km`).

## 10. Dynamic Simulation
- Chronological discrete-event engine handling 9 event types (new emergency, road blockage/reopen, vehicle breakdown/available, team unavailable, hospital capacity change, cancellation, completion).
- Live self-healing demonstrated: Mohakhali–Farmgate blockage triggers automatic detour rerouting; vehicle breakdown releases impacted task to pending queue and dispatches next freed unit without double-booking (`validate_simulation_history().is_valid == True`).

## 11. Dashboard Demo
- Tour of the 10-page Streamlit Command Center (`Overview`, `Live Map`, `Emergencies`, `Resources`, `CSP Solver`, `Route Optimization`, `Simulation`, `Comparison`, `Experiment Lab`, `Reports`).
- Light/Dark theme toggle, Folium geographic polylines, Plotly analytics, and instant CSV/JSON/Markdown exports.

## 12. Experimental Setup
- Automated via `ReproducibleExperimentRunner` (`seed=42`, Windows 10, Python `3.11.9`).
- **Matrix A**: `100 / 150 / 250` requests × `0% / 10% / 20% / 30%` blockage (`12` scenarios).
- **Matrix B**: `100% / 75% / 50%` availability × `low / medium / high / mixed` severity × `0% / 10%` blockage (`24` scenarios).

## 13. Key Results
- **CSP**: MRV cuts runtime from `48.27 ms -> 20.30 ms` (Matrix A) and `68.89 ms -> 24.40 ms` (Matrix B); LCV overhead (`102.62 ms` / `136.03 ms`) outweighs gains on small waves; Min-Conflicts is fastest (`16.98–18.64 ms`) and lightest (`24.8–29.1 KB`).
- **Graph Search**: UCS/Dijkstra/A* tie on optimal time (`26.13 min` Matrix A, `24.64 min` Matrix B vs BFS `27.60`/`26.09`), while A* cuts expansions by `32%–39%`.
- **System KPIs**: 100% hard-constraint validity across all 36 scenarios; fleet scarcity drives coverage cleanly from `77%` (`100` reqs, `100%` avail) to `42%` (`50%` avail) and `19.2%` (`250` reqs, `30%` blocked).

## 14. Limitations
- Constructive solvers return first hard-valid plan rather than global Branch-and-Bound optimum over $J(A)$.
- 28-node / 83-edge synthetic network (`6` stations, `8` hospitals; `SYNTHETIC_MODEL`) abstracts fine-grained alleys (though optional cached OSMnx mode is provided).
- Per-node Haversine math in Python exceeds heap pop savings on tiny 28-node graphs.

## 15. Future Work
- Anytime Branch-and-Bound / Large Neighborhood Search polishing $J(A)$ after initial feasible assignment.
- Full-scale cached Dhaka OSMnx benchmarks (`2,000+` nodes) showing A* wall-clock dominance.
- Proactive idle-vehicle staging using historical demand heatmaps.
