# AI-Based Emergency Response and Resource Allocation System for Dhaka City Using Constraint Satisfaction Problems and Graph Search Algorithms

[![Python 3.11](https://img.shields.io/badge/Python-3.11-blue.svg)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/UI-Streamlit-FF4B4B.svg)](https://streamlit.io/)
[![Tests](https://img.shields.io/badge/Pytest-69%20Passing-brightgreen.svg)](tests/)

An academic AI laboratory system modeling multi-agency emergency dispatch, ambulance/fire/rescue routing, and hospital bed allocation across a directed Dhaka City road network using **from-scratch Constraint Satisfaction Problem (CSP) solvers** and **from-scratch Graph Search algorithms**, coupled with an event-driven dynamic simulation engine, reproducible evaluation benchmark suite, and a 10-page Streamlit Emergency Operations Command Center.

> [!IMPORTANT]
> **Academic Synthetic Data Disclaimer**: Unless explicitly configured with an offline-cached OpenStreetMap extract via `osmnx_loader.py`, the road topology (`28` reference intersections/nodes and `83` directed edges, `data_source = "SYNTHETIC_MODEL"`), `6` emergency stations, `8` hospitals, vehicle fleets (`10` Ambulances, `5` Fire Brigades, `15` Rescue Vehicles by default), emergency request presets (`100`, `150`, `250` requests), and hospital capacities are **synthetic simulation assumptions** built for reproducible AI benchmarking — not live Dhaka emergency statistics. All counts, weights, congestion factors, and deadlines are externally configurable in [config/settings.py](config/settings.py) and [config/weights.py](config/weights.py).

---

## 1. Project Overview & Problem Statement

Urban emergency management requires matching heterogeneous emergencies (medical trauma, fire, road accident, flood rescue) to compatible vehicles, rescue teams, hospitals, and accessible road routes under strict time deadlines and finite capacities. In congested metropolitan road networks like Dhaka City, unexpected road blockages, one-way corridors, fluctuating vehicle availability, and hospital ICU saturation render static greedy dispatch brittle.

This system decomposes emergency response into four tightly integrated AI modules:
1. **Weighted Directed Dhaka Road Network & Manual Graph Search Engine** ([core/graph/](core/graph/)) — implements BFS, UCS, Dijkstra's Algorithm, and A* Search completely from scratch (using NetworkX strictly for graph storage).
2. **Formal CSP Modeling, Consistency Propagation & Search Engine** ([core/csp/](core/csp/)) — separates unary/binary/global hard constraints from a normalized 6-term soft objective $J(A)$, implementing Node Consistency, Arc Consistency, AC-3, Backtracking (with MRV, Degree, and LCV heuristics), Conflict-Directed Backjumping (CBJ), Min-Conflicts Local Search, and an independent post-hoc audit (`IndependentConstraintValidator`).
3. **Priority-Driven Integrated Allocation & Event-Driven Simulation** ([core/allocation/](core/allocation/), [core/simulation/](core/simulation/)) — handles multi-vehicle requirements, hospital ranking, deadline feasibility diagnosis, dynamic chronological events (new requests, road blockage/reopening, vehicle breakdown/recovery, team unavailability, hospital capacity changes, cancellations), and stateful reallocation.
4. **Reproducible Experimental Framework & 10-Page Operations Dashboard** ([core/evaluation/](core/evaluation/), [ui/](ui/), [app.py](app.py)) — benchmarks 6 CSP algorithms, 4 graph search algorithms, and system KPIs across deterministic seeded scenarios (`100`/`150`/`250` requests, `0%`/`10%`/`20%`/`30%` road blockage, `100%`/`75%`/`50%` availability, `low`/`medium`/`high`/`mixed` severity).

---

## 2. Motivation & Objectives

### Motivation
- **Algorithmic Transparency**: Standard libraries hide search trees, pruning cascades, backjump conflict sets, and stale priority-queue handling. Writing every consistency, CSP search, and graph search algorithm from scratch exposes exact node expansions, constraint checks, backtrack/backjump counts, and memory overhead.
- **Hard vs. Soft Separation**: Real emergency dispatch cannot trade away hard life-safety constraints (wrong vehicle capability, missing ICU bed, dead-end road, busy unit double-booking) in order to improve average cost. Explicit hard/soft decoupling guarantees feasibility first.
- **Dynamic Resilience**: Static single-shot allocation fails when a major corridor (e.g., Mohakhali–Farmgate) blocks mid-dispatch or a vehicle breaks down.

### Objectives
1. Formulate multi-resource emergency dispatch (including emergencies requiring $>1$ vehicle/team) as a formal CSP $(X, D, C_{\text{hard}}, J)$.
2. Implement and audit Node Consistency, Arc Consistency, and queue-based AC-3 with explicit documentation separating binary propagation from $n$-ary global constraints.
3. Implement 6 CSP solvers (Basic Backtracking, +MRV, +MRV+Degree, +MRV+Degree+LCV, Conflict-Directed Backjumping, Min-Conflicts Local Search) and 4 Graph Search algorithms (BFS, UCS, Dijkstra, A*) from scratch.
4. Integrate priority scoring, hospital allocation, route planning, and chronological event simulation without allowing busy resources to be double-assigned.
5. Deliver reproducible benchmark matrices, unit/integration/regression tests (`pytest`), comprehensive academic documentation, and a professional Streamlit command center.

---

## 3. Implemented Features

- **From-Scratch Consistency Engine**: Node Consistency (unary filtering), Arc Consistency, and AC-3 queue propagation with empty-domain detection, non-destructive domain snapshots, and trace logging ([core/csp/consistency.py](core/csp/consistency.py)).
- **6 CSP Search Variants & 3 Heuristics**: Backtracking + optional Forward Checking / AC-3 propagation, genuine Conflict-Directed Backjumping (conflict sets per variable, set union on backtrack, jumping directly to max-index culprit), Min-Conflicts Local Search (with reproducible seeds and random restarts), MRV, Degree tie-breaker, and LCV ordering ([core/csp/solvers.py](core/csp/solvers.py), [core/csp/heuristics.py](core/csp/heuristics.py)).
- **4 Manual Graph Search Algorithms**: Queue-based BFS, priority-queue UCS, independent Dijkstra with stale-entry filtering, and A* with an admissible Haversine lower-bound heuristic ($h(u) = \text{dist}_{km}(u, g)$ or $60 \cdot \text{dist}_{km}(u,g)/v_{\max}$ for time) ([core/graph/search.py](core/graph/search.py)).
- **Integrated Allocation & Multi-Vehicle Support**: Emergency Priority Engine ([core/allocation/priority.py](core/allocation/priority.py)), Hospital Recommendation Engine ([core/allocation/hospital.py](core/allocation/hospital.py)), and 11-step Allocation Workflow ([core/allocation/allocator.py](core/allocation/allocator.py)) supporting multi-slot vehicle/team requests (`slot_index >= 0`).
- **Dynamic Chronological Simulation**: 9 domain event types + internal completion events, continuous state transitions (`AVAILABLE` → `EN_ROUTE` → `AT_SCENE` → `TRANSPORTING` → `AVAILABLE`), Start/Pause/Resume/Step/Reset/Run-to-End controls, speed control, and full `SimulationEventRecord` audit trail ([core/simulation/engine.py](core/simulation/engine.py)).
- **10-Page Streamlit Operations Center**: Light/Dark theme toggle, KPI cards, interactive Folium maps, Plotly analytics, CSP step trace viewer, route comparison explorer, live event injection, batch experiment runner, and CSV/JSON/Markdown exports ([ui/pages/](ui/pages/)).

---

## 4. Technology Stack

| Layer | Technologies Used | Purpose |
| :--- | :--- | :--- |
| **Language & Runtime** | Python 3.11 (`3.11.9` verified) | Core engine, dataclasses, typing, `heapq`, `collections.deque`, `tracemalloc` |
| **Graph Storage** | NetworkX (`>=3.2.0`), OSMnx (`>=1.9.0`, optional cached) | Directed road graph storage (`nx.DiGraph`) and optional OSM road import (zero built-in NX search calls) |
| **Data Processing** | NumPy (`>=1.26.0`), Pandas (`>=2.2.0`), `python-dotenv` (`>=1.0.0`) | Scenario I/O, CSV/JSON serialization, statistical aggregation |
| **Web Dashboard & Viz** | Streamlit (`>=1.35.0`), Plotly (`>=5.22.0`), Folium (`>=0.16.0`), `streamlit-folium` (`>=0.20.0`) | 10-page interactive Command Center, Dhaka geo-maps, analytical charts |
| **Quality Assurance** | Pytest (`>=8.2.0`) | Unit, integration, regression, consistency, algorithm, and UI smoke tests (69 test cases) |

---

## 5. Installation & Windows Setup

### Prerequisites
- Python 3.11+ installed on Windows (verified on Windows 10, Python `3.11.9`).
- PowerShell or Windows Terminal.

### Windows Setup Steps (PowerShell)

1. **Navigate to the project root**:
   ```powershell
   cd "d:\Study Materials DU\4th Year 1st Semester - CSEDU\CSE - 4101 & 4111 (AI)\Lab\Task_2\emergency-response-system"
   ```

2. **Create and activate a virtual environment** (if `.venv` does not already exist):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks script execution for activation only, you can run commands directly with `.\.venv\Scripts\python.exe` without activating.)*

3. **Install dependencies**:
   ```powershell
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. **Optional environment configuration**:
   Copy `.env.example` to `.env` if custom paths or defaults are needed.

---

## 6. Running Instructions

### Launch the Streamlit Operations Command Center
```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```
Then open the displayed local URL (typically `http://localhost:8501`).

### Run the Reproducible Live Demonstration Script
```powershell
.\.venv\Scripts\python.exe scripts\live_demo.py
```

### Run the Complete Experimental Evaluation Matrices
```powershell
.\.venv\Scripts\python.exe scripts\run_academic_experiments.py
```
This saves raw CSV/JSON records, scenario files, and Markdown summaries under [docs/experiment_results/](docs/experiment_results/).

### Run the Automated QA Test Suite
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
Latest verified run: **69 passed** (0 failed, 0 skipped).

---

## 7. Project Structure

```text
emergency-response-system/
├── app.py                              # Main Streamlit Command Center entry point
├── requirements.txt                    # Pinned minimum package dependencies
├── pyproject.toml                      # Project metadata & pytest configuration
├── config/
│   ├── settings.py                     # PathSettings, ExperimentalAssumptions, SolverSettings
│   └── weights.py                      # PriorityWeights, SoftObjectiveWeights, RoadClassConfig
├── core/
│   ├── allocation/                     # Priority scoring, hospital selection, integrated allocator
│   ├── csp/                            # CSPModel, builder, AC-3 consistency, heuristics, 6 solvers, validator
│   ├── data/                           # Dhaka reference network, dataset validator, generator, CSV/JSON I/O
│   ├── evaluation/                     # Benchmarks, metrics, reproducible runner, charts, report generator
│   ├── graph/                          # DhakaRoadGraph, OSMnx loader, manual BFS/UCS/Dijkstra/A* search
│   ├── models/                         # Strongly-typed domain dataclasses and enums
│   └── simulation/                     # Event-driven SimulationEngine and predefined stress scenarios
├── data/scenarios/                     # Pre-generated dhaka_sample_100, 150, 250 datasets
├── docs/                               # Technical reports, algorithm ref, experimental results, viva & demo guides
│   └── experiment_results/             # Saved Matrix A & Matrix B raw CSV/JSON and summaries
├── scripts/
│   ├── live_demo.py                    # End-to-end 5-step CLI demonstration script
│   └── run_academic_experiments.py     # Reproducible Matrix A & Matrix B benchmark runner
├── tests/                              # Unit and integration test suite (69 tests)
├── ui/
│   ├── components/                     # Reusable metric cards, Plotly charts, Folium maps
│   ├── pages/                          # 10 dashboard pages (p01_overview.py .. p10_reports.py)
│   ├── styles/                         # Light and Dark theme CSS stylesheets
│   ├── navigation.py                   # Page registry metadata
│   └── state.py                        # Streamlit session state controller
└── utils/                              # Exceptions, geo (Haversine), logging, SeedManager, validators
```

---

## 8. Dashboard Pages & Screenshots

To avoid fabricating mock screenshots, this repository provides a live interactive dashboard across 10 pages defined in [ui/navigation.py](ui/navigation.py):
1. **Overview Dashboard** ([p01_overview.py](ui/pages/p01_overview.py)) — KPI cards, coverage rate, response time, resource utilization, and synthetic assumptions card.
2. **Live Emergency Map** ([p02_live_map.py](ui/pages/p02_live_map.py)) — Folium Dhaka road network, severity markers, hospitals, road blockages, and route polylines.
3. **Emergency Management** ([p03_emergencies.py](ui/pages/p03_emergencies.py)) — Filterable emergency queue, priority breakdown charts, and manual emergency submission form.
4. **Resource Management** ([p04_resources.py](ui/pages/p04_resources.py)) — Fleet, rescue team, and hospital bed/ICU inventory inspection.
5. **CSP Solver** ([p05_csp_solver.py](ui/pages/p05_csp_solver.py)) — Consistency pruning preview (`NC` / `AC` / `AC-3`), solver selection, hard/soft breakdown, and independent audit report.
6. **Route Optimization** ([p06_route_optimization.py](ui/pages/p06_route_optimization.py)) — Side-by-side BFS vs. UCS vs. Dijkstra vs. A* path cost, distance, and node expansion comparison.
7. **Simulation Control Center** ([p07_simulation.py](ui/pages/p07_simulation.py)) — Step/Run/Pause/Reset/Speed controls, custom event injection (blockages, breakdowns), and chronological event audit table.
8. **Algorithm Comparison** ([p08_comparison.py](ui/pages/p08_comparison.py)) — Cross-algorithm charts for runtime, explored nodes, backtracks/backjumps, memory, and path optimality.
9. **Experiment Lab** ([p09_experiment_lab.py](ui/pages/p09_experiment_lab.py)) — Configurable batch experiments (`100`/`150`/`250` requests, blockage %, availability %, severity presets).
10. **Reports and Exports** ([p10_reports.py](ui/pages/p10_reports.py)) — Downloadable CSV, JSON, and Markdown audit reports.

To capture screenshots for report submission, run `.\.venv\Scripts\python.exe -m streamlit run app.py` and capture each page directly in your browser (or save PNGs into [ui/assets/](ui/assets/)).

---

## 9. Algorithm & Experimental Summary

- **CSP Algorithms Compared**: Basic Backtracking, Backtracking+MRV, Backtracking+MRV+Degree, Backtracking+MRV+Degree+LCV, Conflict-Directed Backjumping, and Min-Conflicts Local Search (see [docs/ALGORITHMS_REFERENCE.md](docs/ALGORITHMS_REFERENCE.md)).
- **Graph Search Algorithms Compared**: BFS, UCS, Dijkstra, A* (with admissible Haversine lower-bound heuristic).
- **Saved Benchmarks**: Executed Matrix A (`100`/`150`/`250` requests × `0%`/`10%`/`20%`/`30%` blockage; 12 scenarios, 30.68 s wall time) and Matrix B (`0%`/`10%` blockage × `100%`/`75%`/`50%` availability × `low`/`medium`/`high`/`mixed` severity; 24 scenarios, 45.78 s wall time). Full measured tables and analysis are documented in [docs/EXPERIMENTAL_RESULTS.md](docs/EXPERIMENTAL_RESULTS.md).

---

## 10. Limitations & Future Improvements

### Key Limitations
- Synthetic Dhaka road network (`28` nodes, `83` directed edges, `6` emergency stations, `8` hospitals; `data_source = "SYNTHETIC_MODEL"`) simplifies true micro-scale lane geometry and time-of-day traffic waveforms unless OSMnx caching is explicitly enabled.
- Constructive CSP solvers terminate at the first hard-constraint-valid solution (`guarantees_optimality = False`) rather than running Branch-and-Bound over the entire wave search tree.
- Single-threaded Python `heapq` / pure-Python Haversine incurs per-call function overhead relative to C-backed solvers, making A*'s fewer expanded nodes slower in wall-clock ms on tiny 28-node graphs while paying off on larger networks.

### Future Improvements
- Integrate Branch-and-Bound / anytime Large Neighborhood Search (LNS) over the normalized $J(A)$ soft objective.
- Support real-time Dhaka traffic feed ingestion and OSMnx cached urban extracts (`2,000+` nodes) with road-width emergency clearance constraints.
- Add stochastic demand forecasting for dynamic ambulance staging between calls.

---

## 11. Documentation Index

- **Full Technical Report (31 Sections)**: [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md)
- **Complete Algorithms Reference**: [docs/ALGORITHMS_REFERENCE.md](docs/ALGORITHMS_REFERENCE.md)
- **Measured Experimental Results**: [docs/EXPERIMENTAL_RESULTS.md](docs/EXPERIMENTAL_RESULTS.md)
- **15-Slide Presentation Outline**: [docs/PRESENTATION_OUTLINE.md](docs/PRESENTATION_OUTLINE.md)
- **Live Demonstration Guide**: [docs/LIVE_DEMONSTRATION.md](docs/LIVE_DEMONSTRATION.md)
- **50+ Viva Preparation Q&As**: [docs/VIVA_PREPARATION.md](docs/VIVA_PREPARATION.md)
- **Final Delivery Checklist**: [docs/DELIVERY_CHECKLIST.md](docs/DELIVERY_CHECKLIST.md)
