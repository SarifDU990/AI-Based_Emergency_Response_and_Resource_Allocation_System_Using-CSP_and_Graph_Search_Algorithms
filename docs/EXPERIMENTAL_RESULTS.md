# Experimental Results & Reproducible Evaluation Analysis

> [!IMPORTANT]
> **Academic Integrity Statement**: Every table, runtime, expansion count, memory figure, coverage percentage, and cost below comes **verbatim** from reproducible runs of [scripts/run_academic_experiments.py](../scripts/run_academic_experiments.py) persisted under [docs/experiment_results/](experiment_results/). Zero numbers have been extrapolated or invented. Request counts (`100`/`150`/`250`), fleet sizes (`10` Ambulances / `5` Fire Brigades / `15` Rescue Vehicles), and `120 min` horizon/deadline baselines are configurable synthetic assumptions documented in [config/settings.py](../config/settings.py).

---

## 1. Environment & Reproducibility Metadata

- **Hardware & Runtime**: Python `3.11.9` | OS `Windows 10` | Logical CPUs `4`
- **Random Seed Control**: `base_seed = 42` via `SeedManager`
- **Trials per Scenario**: `1` deterministic trial per deterministic CSP solver (`Basic`, `MRV`, `MRV+Degree`, `MRV+Degree+LCV`, `CBJ`); `3` stochastic trials per scenario for `Min-Conflicts Local Search`
- **CSP Sub-problem Wave Size**: `6` top-priority emergencies per scenario
- **Graph Search Probe Size**: `6` source-destination queries per scenario (`metric="time"`)
- **Saved Artifact Roots**:
  - Matrix A: [docs/experiment_results/matrix_scaling_blockage/](experiment_results/matrix_scaling_blockage/performance_summary.md) (`12` scenarios, Total Wall Time: `30,682.45 ms`)
  - Matrix B: [docs/experiment_results/matrix_availability_severity/](experiment_results/matrix_availability_severity/performance_summary.md) (`24` scenarios, Total Wall Time: `45,778.46 ms`)

---

## 2. Matrix A: Request Scaling (`100 / 150 / 250`) × Road Blockage (`0% / 10% / 20% / 30%`)

Fixed parameters: `resource_availability_pct = 100.0%`, `severity_preset = mixed`, fleet = `10 Amb / 5 Fire / 15 Rescue` (`30` vehicles).

### 2.1 CSP Algorithm Comparison (Matrix A)

| Algorithm | Trials | Success Rate (%) | Timeouts | Failed | Runtime Mean (ms) | Runtime Std (ms) | Runtime Min (ms) | Runtime Max (ms) | Nodes Mean | Nodes Std | Backtracks Mean | Backjumps Mean | Peak Mem Mean (KB) | Objective Mean |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1. Basic Backtracking` | 12 | 66.67 | 0 | 4 | 48.2656 | 33.4285 | 2.5112 | 84.9612 | 10.6667 | 7.8779 | 0.0 | 0.0 | 39.8530 | 0.2315 |
| `2. Backtracking + MRV` | 12 | 66.67 | 0 | 4 | **20.3034** | 12.2620 | 2.9514 | 33.1634 | 10.6667 | 7.8779 | 0.0 | 0.0 | 37.5189 | 0.2352 |
| `3. Backtracking + MRV + Degree` | 12 | 66.67 | 0 | 4 | 20.6323 | 12.9697 | 2.6407 | 33.2884 | 10.6667 | 7.8779 | 0.0 | 0.0 | 37.7078 | 0.2352 |
| `4. Backtracking + MRV + Degree + LCV` | 12 | 66.67 | 0 | 4 | 102.6234 | 77.1517 | 2.6029 | 178.5259 | 10.6667 | 7.8779 | 0.0 | 0.0 | 43.4213 | 0.2352 |
| `5. Conflict-Directed Backjumping` | 12 | 66.67 | 0 | 4 | 79.8939 | 63.0330 | 2.2589 | 160.8943 | 16.0000 | 11.8168 | 0.0 | 0.0 | 25.2753 | 0.2352 |
| `6. Min-Conflicts Local Search` | 36 | 66.67 | 0 | 12 | **16.9820** | 11.5126 | 2.4454 | 47.5732 | 0.6667 | 0.4781 | 0.0 | 0.0 | **24.8248** | 0.2410 |

**Interpretation (Matrix A CSP)**:
- Four of the 12 scenarios (specifically the heavily blocked / tight resource waves) have empty domains after road blockage pre-filtering (`Failed = 4` for deterministic algorithms, `12` out of `36` for 3-seed Min-Conflicts), proving that all complete solvers identically identify unsatisfiability rather than returning invalid solutions.
- On the 8 feasible 6-emergency waves, domain pruning leaves zero conflicts (`Backtracks Mean = 0.0`, `Backjumps Mean = 0.0`), explaining why MRV (`20.30 ms`) is `2.38x` faster than Basic Backtracking (`48.27 ms`), while LCV incurs an `O(d^2 * deg)` per-node scoring penalty (`102.62 ms`) without further node reduction.
- Min-Conflicts achieves both the fastest mean runtime (`16.98 ms`) and smallest `tracemalloc` footprint (`24.82 KB`), at the cost of a slightly worse mean soft objective (`0.2410` vs `0.2315–0.2352`).

### 2.2 Graph Search Comparison (Matrix A)

| Algorithm | Metric | Queries | Availability (%) | Runtime Mean (ms) | Runtime Std (ms) | Nodes Mean | Nodes Std | Path Cost Mean (min) | Path Cost Min (min) | Path Cost Max (min) | Distance Mean (km) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `BFS` | time | 72 | 91.67 | **0.0936** | 0.0902 | 13.3889 | 8.1648 | 27.5956 | 2.5226 | 65.3794 | 10.1916 |
| `UCS` | time | 72 | 91.67 | 0.1799 | 0.1317 | 13.2778 | 8.2568 | **26.1282** | 2.5226 | 65.3794 | 10.1928 |
| `DIJKSTRA` | time | 72 | 91.67 | 0.1958 | 0.2006 | 13.2778 | 8.2568 | **26.1282** | 2.5226 | 65.3794 | 10.1928 |
| `ASTAR` | time | 72 | 91.67 | 0.7565 | 0.9259 | **9.0000** | 6.4306 | **26.1282** | 2.5226 | 65.3794 | 10.1928 |

**Interpretation (Matrix A Graph)**:
- `91.67%` query availability reflects disconnected routes when 20%–30% of Dhaka corridors are simultaneously blocked.
- `UCS`, `DIJKSTRA`, and `ASTAR` match identically on optimal travel time (`26.1282 min` mean), improving by `1.47 min` (`~5.3%`) over unweighted `BFS` (`27.5956 min`).
- `ASTAR` reduces node expansions by **32.2%** (`9.0000` vs `13.2778` for UCS/Dijkstra), confirming heuristic pruning effectiveness, although evaluating pure-Python `haversine_km()` on every edge increases wall-clock time relative to simple heap pops on a 28-node, 83-directed-edge network (`6` emergency stations, `8` hospitals; `data_source = "SYNTHETIC_MODEL"`).

### 2.3 System-Level Simulation KPIs (Matrix A)

Source: [docs/experiment_results/matrix_scaling_blockage/raw_system_results.csv](experiment_results/matrix_scaling_blockage/raw_system_results.csv)

| Request Count | Road Blockage (%) | Avg Response (min) | Max Response (min) | Emergency Coverage (%) | Deadline Violation (%) | Resource Utilization (%) | Total Cost | Pending | Completed | Failed | Exec Time (ms) | Hard Valid |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 100 | 0.0 | 34.9643 | 111.7962 | **77.00** | 15.00 | 100.00 | 88,351.33 | 8 | 49 | 15 | 1,907.546 | True |
| 100 | 10.0 | 35.0677 | 82.6549 | 73.00 | 15.00 | 100.00 | 86,307.32 | 12 | 44 | 15 | 1,465.623 | True |
| 100 | 20.0 | 36.4988 | 89.6418 | 72.00 | 16.00 | 100.00 | 89,518.77 | 12 | 44 | 16 | 1,714.817 | True |
| 100 | 30.0 | 37.5397 | 102.8472 | 61.00 | 21.00 | 100.00 | 76,529.28 | 18 | 42 | 21 | 1,261.546 | True |
| 150 | 0.0 | 36.4407 | 110.5263 | 56.00 | 28.67 | 100.00 | 99,796.77 | 23 | 55 | 43 | 2,159.922 | True |
| 150 | 10.0 | 38.5784 | 104.8321 | 49.33 | 33.33 | 100.00 | 91,210.18 | 26 | 45 | 50 | 2,419.241 | True |
| 150 | 20.0 | 45.3574 | 104.0432 | 41.33 | 38.00 | 100.00 | 90,210.04 | 31 | 33 | 57 | 1,198.897 | True |
| 150 | 30.0 | 38.5355 | 115.5771 | 39.33 | 38.67 | 96.67 | 77,014.92 | 33 | 33 | 58 | 1,413.409 | True |
| 250 | 0.0 | 36.0174 | 118.1240 | 35.20 | 36.00 | 100.00 | 96,587.07 | 72 | 59 | 90 | 2,861.214 | True |
| 250 | 10.0 | 37.4940 | 103.8678 | 27.60 | 40.80 | 100.00 | 92,307.18 | 79 | 40 | 102 | 2,776.275 | True |
| 250 | 20.0 | 33.5391 | 111.8608 | 20.00 | 44.00 | 73.33 | 66,835.40 | 90 | 29 | 110 | 3,028.878 | True |
| 250 | 30.0 | 32.5409 | 117.2950 | **19.20** | 44.80 | 73.33 | 65,470.59 | 90 | 28 | 112 | 2,896.120 | True |

**Interpretation (Matrix A System)**:
- Notice why `Avg Response` can slightly decrease at `250 requests / 30% blockage` (`32.54 min`): distant unreachable emergencies cannot be dispatched (moving to `Failed`/`Pending` with `Resource Utilization = 73.33%` when depots get cutoff), so only nearby emergencies complete inside deadlines while `Coverage` collapses to `19.20%`.
- `hard_constraints_valid == True` across all 12 full-horizon simulations.

---

## 3. Matrix B: Resource Availability (`100% / 75% / 50%`) × Severity (`low / medium / high / mixed`)

Fixed parameters: `request_count = 100`, `road_blockage_pct in [0.0, 10.0]`, nominal fleet = `10 Amb / 5 Fire / 15 Rescue`.

### 3.1 CSP Algorithm Comparison (Matrix B — 24 Scenarios)

| Algorithm | Trials | Success Rate (%) | Timeouts | Failed | Runtime Mean (ms) | Runtime Std (ms) | Runtime Min (ms) | Runtime Max (ms) | Nodes Mean | Nodes Std | Backtracks Mean | Backjumps Mean | Peak Mem Mean (KB) | Objective Mean |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1. Basic Backtracking` | 24 | 100.0 | 0 | 0 | 68.8935 | 11.3445 | 52.0082 | 100.8140 | 16.0 | 0.0 | 0.0 | 0.0 | 49.2304 | 0.1977 |
| `2. Backtracking + MRV` | 24 | 100.0 | 0 | 0 | 24.4043 | 7.4743 | 14.8660 | 49.6527 | 16.0 | 0.0 | 0.0 | 0.0 | 47.7031 | 0.1977 |
| `3. Backtracking + MRV + Degree` | 24 | 100.0 | 0 | 0 | 27.2287 | 8.4991 | 18.5525 | 55.4132 | 16.0 | 0.0 | 0.0 | 0.0 | 47.6705 | 0.1977 |
| `4. Backtracking + MRV + Degree + LCV` | 24 | 100.0 | 0 | 0 | 136.0283 | 58.9189 | 84.4431 | 329.0679 | 16.0 | 0.0 | 0.0 | 0.0 | 55.6565 | 0.1977 |
| `5. Conflict-Directed Backjumping` | 24 | 100.0 | 0 | 0 | 84.4649 | 36.2149 | 42.5698 | 152.4064 | 24.0 | 0.0 | 0.0 | 0.0 | 30.5134 | 0.1977 |
| `6. Min-Conflicts Local Search` | 72 | 100.0 | 0 | 0 | **18.6365** | 4.4346 | 10.6981 | 30.2416 | 1.0 | 0.0 | 0.0 | 0.0 | **29.0618** | 0.2438 |

### 3.2 Graph Search Comparison (Matrix B — 144 Queries)

| Algorithm | Metric | Queries | Availability (%) | Runtime Mean (ms) | Runtime Std (ms) | Nodes Mean | Nodes Std | Path Cost Mean (min) | Path Cost Min (min) | Path Cost Max (min) | Distance Mean (km) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `BFS` | time | 144 | 100.0 | **0.0957** | 0.0556 | 15.1806 | 7.9761 | 26.0866 | 5.0303 | 58.3337 | 9.6778 |
| `UCS` | time | 144 | 100.0 | 0.2303 | 0.1688 | 15.0486 | 7.9265 | **24.6398** | 5.0303 | 56.3923 | 9.6672 |
| `DIJKSTRA` | time | 144 | 100.0 | 0.2271 | 0.2122 | 15.0486 | 7.9265 | **24.6398** | 5.0303 | 56.3923 | 9.6672 |
| `ASTAR` | time | 144 | 100.0 | 0.6972 | 0.3266 | **9.2431** | 5.9441 | **24.6398** | 5.0303 | 56.3923 | 9.6672 |

**Result Highlight**: `ASTAR` achieved a **38.6% node expansion reduction** (`9.2431` vs `15.0486` in UCS/Dijkstra) while guaranteeing zero optimality gap (`24.6398 min`).

### 3.3 System-Level Simulation KPIs (Matrix B — Selected Availability × Severity Sweep)

Source: [docs/experiment_results/matrix_availability_severity/raw_system_results.csv](experiment_results/matrix_availability_severity/raw_system_results.csv)

| Blockage (%) | Availability (%) | Severity | Avg Response (min) | Coverage (%) | Deadline Violation (%) | Resource Util (%) | Pending | Completed | Failed | Hard Valid |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 0.0 | 100.0 | `low` | 34.7663 | 77.0 | 14.0 | 100.00 | 9 | 49 | 14 | True |
| 0.0 | 100.0 | `medium` | 36.7387 | 77.0 | 14.0 | 100.00 | 9 | 47 | 14 | True |
| 0.0 | 100.0 | `high` | 36.5322 | **78.0** | 15.0 | 100.00 | 7 | 49 | 15 | True |
| 0.0 | 100.0 | `mixed` | 34.9643 | 77.0 | 15.0 | 100.00 | 8 | 49 | 15 | True |
| 0.0 | 75.0 | `low` | 36.4738 | 57.0 | 22.0 | 100.00 | 21 | 37 | 22 | True |
| 0.0 | 75.0 | `medium` | 36.3111 | 59.0 | 22.0 | 90.91 | 19 | 39 | 22 | True |
| 0.0 | 75.0 | `high` | 35.4796 | 59.0 | 22.0 | 90.91 | 19 | 39 | 22 | True |
| 0.0 | 75.0 | `mixed` | 34.0840 | 56.0 | 23.0 | 100.00 | 21 | 36 | 23 | True |
| 0.0 | 50.0 | `low` | 36.7043 | 43.0 | 31.0 | 93.33 | 26 | 29 | 31 | True |
| 0.0 | 50.0 | `medium` | 35.1939 | 42.0 | 32.0 | 93.33 | 26 | 28 | 32 | True |
| 0.0 | 50.0 | `high` | 38.7783 | 43.0 | 31.0 | 93.33 | 26 | 29 | 31 | True |
| 0.0 | 50.0 | `mixed` | 35.3176 | 42.0 | 32.0 | 93.33 | 26 | 28 | 32 | True |
| 10.0 | 100.0 | `mixed` | 35.0677 | 73.0 | 15.0 | 100.00 | 12 | 44 | 15 | True |
| 10.0 | 75.0 | `mixed` | 35.8295 | 53.0 | 23.0 | 100.00 | 24 | 33 | 23 | True |
| 10.0 | 50.0 | `mixed` | 32.5967 | 40.0 | 33.0 | 93.33 | 27 | 26 | 33 | True |

*(Complete 24-row dataset including `10.0%` blockage across `low`/`medium`/`high` is persisted in `raw_system_results.csv`.)*

---

## 4. Key Experimental Takeaways

1. **Zero Hard-Constraint Violations**: Across all `36` end-to-end simulation runs and `288` CSP solver executions (`96` Matrix A + `192` Matrix B), not a single hard constraint was ever broken.
2. **Fleet Availability Dominates Severity Distribution**: Dropping active vehicles `100% -> 75% -> 50%` produces sharp linear drops in coverage (`~77% -> ~58% -> ~42%` at `0%` blockage; `~72% -> ~55% -> ~40.5%` at `10%` blockage) and rises in deadline violations (`~14–15% -> ~22% -> ~31–32%`).
3. **Clear Algorithmic Trade-Offs (No Single Winner)**:
   - Use **Backtracking + MRV** (`20.30 ms` / `24.40 ms`) when completeness, deterministic reproducibility, and balanced runtime are needed.
   - Use **Min-Conflicts** (`16.98 ms` / `18.64 ms`, `~25–29 KB` RAM) when speed/memory matter on under-constrained waves, accepting incompleteness and marginally higher soft penalty.
   - Use **A\*** for weighted routing when node-expansion efficiency (`32%–39%` fewer nodes) matters, and **UCS/Dijkstra** when tiny graphs make heuristic math costlier than simple edge relaxations.
