# Experimental Evaluation Performance Summary

## 1. Environment & Reproducibility Metadata
- **Python**: `3.11.9` | **OS**: `Windows 10` | **CPUs**: `4`
- **Base Seed**: `42` | **Stochastic Trials**: `3`
- **Request Sizes**: `[100]` | **Fleet**: `10` Amb / `5` Fire / `15` Rescue
- **Total Wall Time**: `45778.46 ms`

## 2. CSP Algorithm Summary (Mean ± Std)
| Algorithm | Trials | Success Rate (%) | Timeouts | Failed | Runtime Mean (ms) | Runtime Std (ms) | Runtime Min (ms) | Runtime Max (ms) | Nodes Mean | Nodes Std | Backtracks Mean | Backjumps Mean | Peak Mem Mean (KB) | Objective Mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1. Basic Backtracking | 24 | 100.0 | 0 | 0 | 68.8935 | 11.3445 | 52.0082 | 100.814 | 16.0 | 0.0 | 0.0 | 0.0 | 49.2304 | 0.1977 |
| 2. Backtracking + MRV | 24 | 100.0 | 0 | 0 | 24.4043 | 7.4743 | 14.866 | 49.6527 | 16.0 | 0.0 | 0.0 | 0.0 | 47.7031 | 0.1977 |
| 3. Backtracking + MRV + Degree | 24 | 100.0 | 0 | 0 | 27.2287 | 8.4991 | 18.5525 | 55.4132 | 16.0 | 0.0 | 0.0 | 0.0 | 47.6705 | 0.1977 |
| 4. Backtracking + MRV + Degree + LCV | 24 | 100.0 | 0 | 0 | 136.0283 | 58.9189 | 84.4431 | 329.0679 | 16.0 | 0.0 | 0.0 | 0.0 | 55.6565 | 0.1977 |
| 5. Conflict-Directed Backjumping | 24 | 100.0 | 0 | 0 | 84.4649 | 36.2149 | 42.5698 | 152.4064 | 24.0 | 0.0 | 0.0 | 0.0 | 30.5134 | 0.1977 |
| 6. Min-Conflicts Local Search | 72 | 100.0 | 0 | 0 | 18.6365 | 4.4346 | 10.6981 | 30.2416 | 1.0 | 0.0 | 0.0 | 0.0 | 29.0618 | 0.2438 |

## 3. Graph Search Summary (Mean ± Std)
| Algorithm | Metric | Queries | Availability (%) | Runtime Mean (ms) | Runtime Std (ms) | Nodes Mean | Nodes Std | Path Cost Mean | Path Cost Min | Path Cost Max | Distance Mean (km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BFS | time | 144 | 100.0 | 0.0957 | 0.0556 | 15.1806 | 7.9761 | 26.0866 | 5.0303 | 58.3337 | 9.6778 |
| UCS | time | 144 | 100.0 | 0.2303 | 0.1688 | 15.0486 | 7.9265 | 24.6398 | 5.0303 | 56.3923 | 9.6672 |
| DIJKSTRA | time | 144 | 100.0 | 0.2271 | 0.2122 | 15.0486 | 7.9265 | 24.6398 | 5.0303 | 56.3923 | 9.6672 |
| ASTAR | time | 144 | 100.0 | 0.6972 | 0.3266 | 9.2431 | 5.9441 | 24.6398 | 5.0303 | 56.3923 | 9.6672 |

## 4. Algorithmic Completeness, Optimality & Limitations
- **No Universal Winner**: Algorithm selection depends on problem structure, constraint tightness, and latency budgets:
  - **Basic Backtracking & Heuristic Variants (MRV/Degree/LCV)** and **Conflict-Directed Backjumping (CBJ)** are **complete** within step/time budgets and **sound**, but stop at the first hard-valid solution (`guarantees_optimality = False`).
  - **Min-Conflicts Local Search** is **incomplete**; it can repair conflicts quickly on loosely constrained waves over multiple seeded trials, yet may time out on tight instances and cannot prove unsatisfiability.
  - **BFS** minimizes hop count ($O(|V|+|E|)$) and is **not optimal** for travel time, distance, or operational cost on weighted Dhaka roads.
  - **UCS**, **Dijkstra**, and **A*** with an admissible Haversine lower-bound heuristic guarantee identical optimal path costs for non-negative edge weights, while A* typically expands fewer nodes when road geometry aligns with edge costs.