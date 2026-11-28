# Reproducible Experimental Evaluation Framework

## 1. Reproducibility Guarantees
1. **Frozen Identical Scenario Files**: Every scenario configuration (`request_count × road_blockage_pct × resource_availability_pct × severity_preset`) is generated deterministically from `SeedManager`, saved to JSON under `scenarios/`, and reloaded so all 6 CSP algorithms and all 4 Graph Search algorithms execute against the exact same input graph and constraints.
2. **Multi-Trial Stochastic Execution**: `Min-Conflicts Local Search` runs across `stochastic_trials` seeded trials (`trial_number = 1..k`, `seed = base_seed + trial - 1`), while exact deterministic solvers run `deterministic_trials` trials.
3. **Full Statistical Reporting**: Aggregates report `mean`, sample `std`, `min_val`, `max_val`, `success_rate_pct`, `timeout_count`, and `failed_count`.
4. **Strict Time Separation**: `algorithm_runtime_ms` measures pure search/solver execution time, separately from `system_runtime_ms` (formulation + graph oracle + solver + validation / simulation).
5. **Separated Configuration & Raw Storage**: Saves `experiment_config.json` (config + hardware/software environment metadata), `raw_csp_results.csv`, `raw_graph_results.csv`, `raw_system_results.csv`, and `raw_results.json`.

---

## 2. Algorithmic Completeness, Optimality & Limitations
- **No Universal Superiority**: No single solver dominates across every problem regime:
  - **Backtracking** (`Basic`, `+MRV`, `+MRV+Degree`, `+MRV+Degree+LCV`) and **Conflict-Directed Backjumping (CBJ)** are **sound and complete** within step/time limits, but return the first hard-valid assignment (`guarantees_optimality = False`). Heuristic overhead (e.g., LCV neighbor checks) can occasionally cost more than it saves on trivially constrained waves while dramatically reducing thrashing on tightly coupled waves.
  - **Min-Conflicts Local Search** is **incomplete**: it can solve lightly constrained waves rapidly across seeded trials, but may stall in local minima, hit `max_steps` timeouts on tight instances, and cannot prove unsatisfiability.
  - **BFS** runs in $O(|V|+|E|)$ and optimizes hop count, which is **suboptimal** on weighted road networks.
  - **UCS**, **Dijkstra**, and **A*** (with our consistent Haversine lower-bound heuristic) guarantee identical optimal path costs for non-negative edge weights.
