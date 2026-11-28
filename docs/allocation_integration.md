# Integrated Emergency Priority, Hospital Selection & Resource Allocation

## 1. Priority Scoring Weights & Normalization (`EmergencyPriorityEngine`)
Each emergency request $e_i$ receives a normalized priority score $P(e_i) \in [0, 1]$ using configurable `PriorityWeights` ($w_s = 0.45,\; w_c = 0.25,\; w_u = 0.20,\; w_t = 0.10$ by default):

- **Severity ($\hat{s}_i$)**: $\text{numeric\_rank}(\text{severity}_i) / 4.0 \in \{0.25, 0.50, 0.75, 1.00\}$.
- **Affected People ($\hat{c}_i$)**: $\min(1.0,\; \text{affected\_people}_i / A_{\text{ref}})$ (default $A_{\text{ref}} = 10$).
- **Deadline Urgency ($\hat{u}_i$)**: $1.0 - \min(1.0,\; \max(0.0,\; \text{deadline}_i - t_{\text{now}}) / H_{\text{ref}})$ (default $H_{\text{ref}} = 120.0$ min). Closer deadlines produce higher urgency.
- **Incident Type Urgency ($\hat{\tau}_i$)**: Configurable map (`fire=1.0`, `medical=0.90`, `road_accident=0.85`, `flood=0.75`).

$$P(e_i) = \frac{w_s \hat{s}_i + w_c \hat{c}_i + w_u \hat{u}_i + w_t \hat{\tau}_i}{w_s + w_c + w_u + w_t}$$

---

## 2. Hospital Selection (`HospitalAllocationEngine`)
For hospital-requiring emergencies, every `Hospital` is evaluated using our manual Graph Search Engine (`bfs`, `ucs`, `dijkstra`, or `astar`) and ranked by:
1. **Eligibility Gates**: `is_operational == True`, `required_hospital_capability in supported_capabilities`, `available_beds >= beds_needed`, `available_icu_beds >= beds_needed` (if `requires_icu`), and reachable road path from emergency node.
2. **Suitability Score** (lower is better):
   $$S(h) = 0.55 \min\!\left(1, \frac{\text{time}(e_i \to h)}{60}\right) + 0.25 \min\!\left(1, \frac{\text{dist}(e_i \to h)}{30}\right) + 0.20 \cdot \text{occupancy\_after}(h)$$

---

## 3. 11-Step Integrated Allocation Workflow (`ResourceAllocationEngine`)
1. Receive emergency requests.
2. Compute priority scores and sort descending by priority (`EmergencyPriorityEngine`).
3. Build compatible resource domains via `CSPFormulationBuilder` and `GraphTravelOracle` (using manual `bfs`/`ucs`/`dijkstra`/`astar`).
4. Check vehicle, team, and hospital availability.
5. Check road accessibility (`to_scene` and `to_hospital`).
6. Estimate arrival and completion times (factoring `vehicle.speed_multiplier`).
7. Enforce hard constraints via Node Consistency, AC-3, and solver checks.
8. Generate single-resource and multi-resource (`required_vehicle_count`, `required_team_count`) assignments via `solve_csp`.
9. Attach selected hospitals and ranked `HospitalRecommendation` lists.
10. Compute normalized multi-objective solution quality (`ObjectiveEvaluator`).
11. Independently validate all assignments via `IndependentConstraintValidator`.

---

## 4. Infeasible Solution Handling (No Silent Drops)
- When full-batch allocation is infeasible (e.g., `100` concurrent emergencies vs. `30` vehicles, blocked roads, or tight deadlines):
  - **Strict Mode (`allow_partial_priority_allocation=False`)**: Returns `SolverStatus.INFEASIBLE` with `assigned_emergencies=[]`, `pending_emergencies=all`, `unserved_emergencies=all`, `resource_shortages`, `inaccessible_emergencies`, `deadline_violations`, and per-emergency `failure_reasons_by_emergency`.
  - **Explicit Priority Subset Mode (`allow_partial_priority_allocation=True`)**: Allocates the highest-priority feasible subset without violating any hard constraint, passes full `IndependentConstraintValidator` verification, and reports every unserved request transparently with exact failure causes.
