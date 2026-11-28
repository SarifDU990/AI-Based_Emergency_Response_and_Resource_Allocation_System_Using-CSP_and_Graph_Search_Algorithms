# Live Demonstration Script & Interactive Walkthrough Guide

This guide covers both the reproducible terminal demonstration ([scripts/live_demo.py](../scripts/live_demo.py)) and the live 10-page Streamlit UI presentation flow ([app.py](../app.py)).

---

## Part 1: Automated Reproducible CLI Live Demo

Run from the `emergency-response-system/` root:

```powershell
.\.venv\Scripts\python.exe scripts\live_demo.py
```

### Observed Walkthrough & Exact Output

1. **Step 1 — Problem Setup (`[Step 1] Fleet: 3 vehicles | Requests: 4`)**:
   Constructs a focused Dhaka scenario with `2` Ambulances, `1` Fire Brigade, and `4` incoming emergencies (`DEMO_E1` Critical Cardiac at Farmgate requiring ICU; `DEMO_E2` High Fire at Tejgaon; `DEMO_E3` Medium Medical at Shahbagh; `DEMO_E4` Low Medical at Mirpur-10).
2. **Step 2 — Priority Ordering & Partial Valid Allocation (`partial_fallback`)**:
   Because 4 emergencies exceed 3 total vehicles, `EmergencyPriorityEngine` ranks `DEMO_E1`, `DEMO_E2`, and `DEMO_E3` ahead of `DEMO_E4` and assigns a `100%` hard-valid subset while holding `DEMO_E4` cleanly as pending:
   ```text
   [Step 2] Allocation Status: partial_fallback | Valid: True
     Assigned: ['DEMO_E1', 'DEMO_E2', 'DEMO_E3'] | Pending/Unserved: ['DEMO_E4']
     -> DEMO_E1: VEH_AMB_001 + TEAM_MED_001 -> Hosp=HOSP_BSMMU | Arrival=5.74m | Route=N_MOHAKHALI -> N_FARMGATE
     -> DEMO_E2: VEH_FIRE_001 + TEAM_FIRE_001 -> Hosp=None | Arrival=0.00m | Route=N_TEJGAON
     -> DEMO_E3: VEH_AMB_002 + TEAM_MED_002 -> Hosp=HOSP_DMCH | Arrival=6.70m | Route=N_MOTIJHEEL -> N_SHAHBAGH
   ```
3. **Step 3 — Graph Search Comparison (`N_MOHAKHALI -> N_SHAHBAGH`, `metric=time`)**:
   Demonstrates identical optimal travel time across UCS, Dijkstra, and A* while showcasing A*'s dramatic node pruning (`3` nodes expanded vs `9` for UCS/Dijkstra and `12` for BFS):
   ```text
   BFS      | hops=2 | dist=5.71km | time=10.04m | expanded=12 | path=N_MOHAKHALI->N_FARMGATE->N_SHAHBAGH
   UCS      | hops=2 | dist=5.71km | time=10.04m | expanded=9 | path=N_MOHAKHALI->N_FARMGATE->N_SHAHBAGH
   DIJKSTRA | hops=2 | dist=5.71km | time=10.04m | expanded=9 | path=N_MOHAKHALI->N_FARMGATE->N_SHAHBAGH
   ASTAR    | hops=2 | dist=5.71km | time=10.04m | expanded=3 | path=N_MOHAKHALI->N_FARMGATE->N_SHAHBAGH
   ```
4. **Step 4 — CSP 6-Algorithm Side-by-Side Comparison (`DEMO_E1, DEMO_E2, DEMO_E3`)**:
   ```text
   1. Basic Backtracking                | feasible | nodes=  8 | bt= 0 | bj= 0 | valid=True
   2. Backtracking + MRV                | feasible | nodes=  8 | bt= 0 | bj= 0 | valid=True
   3. Backtracking + MRV + Degree       | feasible | nodes=  8 | bt= 0 | bj= 0 | valid=True
   4. Backtracking + MRV + Degree + LCV | feasible | nodes=  8 | bt= 0 | bj= 0 | valid=True
   5. Conflict-Directed Backjumping     | feasible | nodes= 10 | bt= 0 | bj= 0 | valid=True
   6. Min-Conflicts Local Search        | feasible | nodes=  1 | bt= 0 | bj= 0 | valid=True
   ```
5. **Step 5 — Dynamic Chronological Simulation & Automatic Reallocation**:
   Injects two mid-dispatch disruptions (`ROAD_BLOCKED` on `N_MOHAKHALI -> N_FARMGATE` at $t = 2.0\text{ m}$ and `VEHICLE_BREAKDOWN` on `VEH_AMB_001` at $t = 5.0\text{ m}$) and proves all 4 emergencies eventually complete without constraint violations (`Simulation History Valid: True`):
   ```text
   t=  2.0m | road_blocked         | Block Mohakhali-Farmgate | changes=('Rerouted active emergency DEMO_E1 cleanly without violating constraints',)
   t=  5.0m | vehicle_breakdown    | Breakdown on VEH_AMB_001 | changes=('Released active assignment for DEMO_E1 (status=pending)',)
   t= 10.0m | assignment_completed | Completed emergency DEMO_E2 | changes=('Finalized DEMO_E2 completion; freed 1 dispatch slot(s)',)
   t= 21.4m | assignment_completed | Completed emergency DEMO_E3 | changes=('Finalized DEMO_E3 completion; freed 1 dispatch slot(s)', 'Allocated 1 emergency(ies) (Resources freed by completion of DEMO_E3); 1 still pending')
   t= 43.5m | assignment_completed | Completed emergency DEMO_E1 | changes=('Finalized DEMO_E1 completion; freed 1 dispatch slot(s)', 'Allocated 1 emergency(ies) (Resources freed by completion of DEMO_E1); 0 still pending')
   t=113.8m | assignment_completed | Completed emergency DEMO_E4 | changes=('Finalized DEMO_E4 completion; freed 1 dispatch slot(s)',)
   ```

---

## Part 2: Interactive 10-Page Dashboard Demo Flow (~8 Minutes)

Launch Command:
```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

1. **Problem Setup (`Overview Dashboard` + sidebar)**: Toggle between `100`, `150`, `250` presets and Light/Dark themes; highlight the explicit Synthetic Assumptions notice.
2. **Priority Inspection (`Emergency Management`)**: Filter by `CRITICAL` and inspect normalized priority scores ($0.45$ severity, $0.25$ casualty, $0.20$ slack, $0.10$ type). Optionally inject a new manual emergency (including a multi-vehicle incident requiring 2 ambulances).
3. **Consistency & CSP Solving (`CSP Solver`)**: Run **AC-3 Propagation** to inspect domain reductions (`domains_before -> domains_after`), switch between `Basic`, `MRV+Degree+LCV`, `CBJ`, and `Min-Conflicts`, and point out `IndependentConstraintValidator` hard-constraint checks + soft objective $J(A)$.
4. **Route Optimization (`Route Optimization` + `Live Emergency Map`)**: Select `N_MOHAKHALI -> N_SHAHBAGH`, toggle metric (`time` vs `distance`), show all 4 algorithms side by side, and inspect the Folium Dhaka map polyline.
5. **Dynamic Reallocation (`Simulation Control Center`)**: Click **Start**, step forward, inject a **Road Blockage** or **Vehicle Breakdown**, and point out the live Event Log (`previous_state`, `new_state`, `reason`, `allocation_changes`) as pending emergencies automatically dispatch when vehicles complete earlier runs.
6. **Benchmarks & Exports (`Algorithm Comparison`, `Experiment Lab`, `Reports and Exports`)**: Show side-by-side Plotly comparison charts and export audited CSV/JSON/Markdown deliverables.
