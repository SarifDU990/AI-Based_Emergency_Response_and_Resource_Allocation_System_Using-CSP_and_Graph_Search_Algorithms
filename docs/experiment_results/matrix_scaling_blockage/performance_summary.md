# Experimental Evaluation Performance Summary

## 1. Environment & Reproducibility Metadata
- **Python**: `3.11.9` | **OS**: `Windows 10` | **CPUs**: `4`
- **Base Seed**: `42` | **Stochastic Trials**: `3`
- **Request Sizes**: `[100, 150, 250]` | **Fleet**: `10` Amb / `5` Fire / `15` Rescue
- **Total Wall Time**: `30682.45 ms`

## 2. CSP Algorithm Summary (Mean ± Std)
| Algorithm | Trials | Success Rate (%) | Timeouts | Failed | Runtime Mean (ms) | Runtime Std (ms) | Runtime Min (ms) | Runtime Max (ms) | Nodes Mean | Nodes Std | Backtracks Mean | Backjumps Mean | Peak Mem Mean (KB) | Objective Mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1. Basic Backtracking | 12 | 66.67 | 0 | 4 | 48.2656 | 33.4285 | 2.5112 | 84.9612 | 10.6667 | 7.8779 | 0.0 | 0.0 | 39.853 | 0.2315 |
| 2. Backtracking + MRV | 12 | 66.67 | 0 | 4 | 20.3034 | 12.262 | 2.9514 | 33.1634 | 10.6667 | 7.8779 | 0.0 | 0.0 | 37.5189 | 0.2352 |
| 3. Backtracking + MRV + Degree | 12 | 66.67 | 0 | 4 | 20.6323 | 12.9697 | 2.6407 | 33.2884 | 10.6667 | 7.8779 | 0.0 | 0.0 | 37.7078 | 0.2352 |
| 4. Backtracking + MRV + Degree + LCV | 12 | 66.67 | 0 | 4 | 102.6234 | 77.1517 | 2.6029 | 178.5259 | 10.6667 | 7.8779 | 0.0 | 0.0 | 43.4213 | 0.2352 |
| 5. Conflict-Directed Backjumping | 12 | 66.67 | 0 | 4 | 79.8939 | 63.033 | 2.2589 | 160.8943 | 16.0 | 11.8168 | 0.0 | 0.0 | 25.2753 | 0.2352 |
| 6. Min-Conflicts Local Search | 36 | 66.67 | 0 | 12 | 16.982 | 11.5126 | 2.4454 | 47.5732 | 0.6667 | 0.4781 | 0.0 | 0.0 | 24.8248 | 0.241 |

## 3. Graph Search Summary (Mean ± Std)
| Algorithm | Metric | Queries | Availability (%) | Runtime Mean (ms) | Runtime Std (ms) | Nodes Mean | Nodes Std | Path Cost Mean | Path Cost Min | Path Cost Max | Distance Mean (km) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BFS | time | 72 | 91.67 | 0.0936 | 0.0902 | 13.3889 | 8.1648 | 27.5956 | 2.5226 | 65.3794 | 10.1916 |
| UCS | time | 72 | 91.67 | 0.1799 | 0.1317 | 13.2778 | 8.2568 | 26.1282 | 2.5226 | 65.3794 | 10.1928 |
| DIJKSTRA | time | 72 | 91.67 | 0.1958 | 0.2006 | 13.2778 | 8.2568 | 26.1282 | 2.5226 | 65.3794 | 10.1928 |
| ASTAR | time | 72 | 91.67 | 0.7565 | 0.9259 | 9.0 | 6.4306 | 26.1282 | 2.5226 | 65.3794 | 10.1928 |

## 4. Algorithmic Completeness, Optimality & Limitations
- **No Universal Winner**: Algorithm selection depends on problem structure, constraint tightness, and latency budgets:
  - **Basic Backtracking & Heuristic Variants (MRV/Degree/LCV)** and **Conflict-Directed Backjumping (CBJ)** are **complete** within step/time budgets and **sound**, but stop at the first hard-valid solution (`guarantees_optimality = False`).
  - **Min-Conflicts Local Search** is **incomplete**; it can repair conflicts quickly on loosely constrained waves over multiple seeded trials, yet may time out on tight instances and cannot prove unsatisfiability.
  - **BFS** minimizes hop count ($O(|V|+|E|)$) and is **not optimal** for travel time, distance, or operational cost on weighted Dhaka roads.
  - **UCS**, **Dijkstra**, and **A*** with an admissible Haversine lower-bound heuristic guarantee identical optimal path costs for non-negative edge weights, while A* typically expands fewer nodes when road geometry aligns with edge costs.