# Viva Preparation: 54 Technical Questions & Model Answers

Organized cleanly across **all 18 required AI & systems engineering topics** (3 detailed technical questions per topic, directly anchored to this codebase).

---

## Topic 1: CSP Fundamentals & Modeling

1. **Q1: How is emergency resource allocation formally defined as a CSP in your system?**
   - **A**: Formally $\mathcal{P} = \langle X, D, C_{\text{unary}}, C_{\text{binary}}, C_{\text{global}}, J \rangle$ in [core/csp/model.py](../core/csp/model.py). Variables $X$ represent required vehicle slots $X^{\text{veh}}_{e,s}$, team slots $X^{\text{team}}_{e,s}$, and hospital choices $X^{\text{hosp}}_e$; domains $D$ hold candidate resource/hospital IDs; $C$ captures hard operational rules, while $J(A)$ scores soft quality.
2. **Q2: Why did you separate multi-slot variables ($s = 0 \dots k_e-1$) instead of creating one composite tuple variable per emergency?**
   - **A**: Multi-slot variables allow an emergency requiring 2 fire trucks or 2 ambulances to use standard binary mutual-exclusion and slot symmetry-breaking constraints cleanly while avoiding combinatorial explosion of pre-enumerated team-vehicle-hospital Cartesian tuples.
3. **Q3: Why does the CSP builder avoid enumerating all feasible solutions before sorting by $J(A)$?**
   - **A**: With dozens of vehicles and emergencies, the combinatorial assignment space grows exponentially ($O(d^n)$). Separating hard feasibility first prevents ever returning unsafe plans while keeping dispatch latency within milliseconds.

---

## Topic 2: Hard vs. Soft Constraints

4. **Q4: What distinguishes a hard constraint from a soft constraint in emergency dispatch?**
   - **A**: Hard constraints ($C_{\text{hard}}$) are binary pass/fail safety invariants (wrong equipment, insufficient ICU beds, blocked route, exceeding deadline, busy double-booking) that *must never* be violated. Soft constraints ($J(A)$) quantify relative quality among valid plans (minimizing minutes, operational cost, km traveled, critical weighted delay, and hospital load imbalance).
5. **Q5: Give the exact weights of your soft objective function $J(A)$ and how they are normalized.**
   - **A**: In [config/weights.py](../config/weights.py) (`SoftObjectiveWeights`): `response_time_weight = 0.30`, `operational_cost_weight = 0.20`, `travel_distance_weight = 0.15`, `critical_priority_weight = 0.20`, `hospital_load_balance_weight = 0.15`, and configurable `deadline_slack_penalty_weight = 0.0`. Every component in `ObjectiveEvaluator` is clamped/scaled to $[0, 1]$ before weighted averaging.
6. **Q6: Why doesn't minimizing response time alone suffice as the objective?**
   - **A**: Pure response-time minimization could overload one flagship public hospital (e.g., DMCH) while leaving nearby capable hospitals idle, or dispatch expensive heavy rescue trucks for minor cases when lighter units exist.

---

## Topic 3: Node Consistency

7. **Q7: What exact checks belong in Node Consistency (`enforce_node_consistency`)?**
   - **A**: Only arity-1 predicates (`UnaryConstraint`): vehicle type/capability compatibility, team specialization/capability match, route reachability from depot to scene (and single-leg deadline for non-hospital events), and hospital operational/bed/ICU/specialty eligibility.
8. **Q8: Why is Node Consistency insufficient on its own to guarantee a valid dispatch?**
   - **A**: Two distinct emergencies can each pass every unary check with the *same* sole ambulance `[AMB_1]`, yet assigning `AMB_1` to both simultaneously violates binary mutual exclusion.
9. **Q9: How does `ConsistencyResult` preserve original CSP state?**
   - **A**: Unless `in_place=True` is explicitly requested, `enforce_node_consistency()` operates on a deep copy via `snapshot_domains()`, storing immutable tuples `domains_before` and `domains_after` for before/after inspection.

---

## Topic 4: Arc Consistency

10. **Q10: Define Arc Consistency mathematically.**
    - **A**: Arc $(X_i, X_j)$ is consistent iff $\forall x \in D_i,\ \exists y \in D_j$ such that $(x, y)$ satisfies every binary constraint $C(X_i, X_j)$.
11. **Q11: Why is Arc Consistency in your project NOT merely an all-different duplicate check?**
    - **A**: While mutual exclusion ($X_a \ne X_b$) is one binary predicate, our model also uses coupled total-trip deadline predicates ($X^{\text{veh}}_{e,s} \leftrightarrow X^{\text{hosp}}_e$ verifying $t_{\text{now}} + \tau_{\text{eff}}(v \to e) + \tau(e \to h) \le \text{deadline}_e$) and symmetry breaking ($v_0 < v_1$ across slots of one emergency). `revise()` evaluates all `BinaryConstraint` predicates on that arc.
12. **Q12: What is the cost of a single `REVISE(Xi, Xj)` call?**
    - **A**: Worst case $O(|D_i| \cdot |D_j| \cdot c_{ij})$, checking candidate supports in $D_j$ for each value in $D_i$.

---

## Topic 5: AC-3 Algorithm

13. **Q13: Explain how AC-3 improves on naive repeated Arc Consistency sweeps.**
    - **A**: Instead of blindly re-checking every arc on every pass, AC-3 maintains a FIFO `deque` of potentially unverified directed arcs. Whenever `REVISE(Xi, Xj)` shrinks $D_i$, only incoming arcs $(X_k, X_i)$ where $X_k \ne X_j$ need re-verification because $X_j$ triggered the change and no other variables lost supports.
14. **Q14: Prove AC-3 termination and state its worst-case time complexity.**
    - **A**: Suppose maximum domain size is $d$ and directed arc count is $2e$. Each time an arc $(X_k, X_i)$ re-enters the queue, $|D_i|$ strictly decreased by at least $1$. Since $|D_i| \le d$, any node enters as head at most $d$ times, giving $O(e \cdot d^3)$ worst-case time.
15. **Q15: How are $n$-ary Global Constraints handled separately from AC-3?**
    - **A**: AC-3 only propagates arity-2 constraints. Hospital regular-bed conservation and ICU conservation across $\ge 3$ emergencies (`GlobalConstraint`) cannot be decomposed into pairwise binary arcs without losing soundness; therefore solvers verify global constraints incrementally during assignment and audit leaves via `IndependentConstraintValidator`.

---

## Topic 6: Backtracking Search

16. **Q16: Explain how Backtracking restores domain state cleanly without corrupting sibling branches.**
    - **A**: Before recursing after assigning $X_i = v$ and applying Forward Checking or AC-3 propagation, `solve_backtracking()` saves a shallow copy of domain lists (`snapshot_domains`). Upon recursive failure, those saved lists replace mutated domains before trying the next candidate value.
17. **Q17: What counters and stopping conditions make your Backtracking implementation auditable?**
    - **A**: It logs exact `explored_nodes`, `constraint_checks`, `backtracks`, and `peak_memory_kb` (`tracemalloc`), terminating gracefully on `max_search_steps` or `timeout_seconds`.
18. **Q18: Why did Forward Checking / Propagation prevent backtracks in our Matrix A/B 6-emergency waves?**
    - **A**: Domain generation + propagation pruned invalid vehicles, teams, and deadline-violating pairs upfront, leaving sufficient distinct resources (`backtracks = 0`) on feasible waves while failing immediately during preliminary domain checks on impossible 30%-blocked waves.

---

## Topic 7: Conflict-Directed Backjumping (CBJ)

19. **Q19: How does genuine Conflict-Directed Backjumping differ from chronological backtracking?**
    - **A**: Chronological backtracking always steps back from level $d$ to $d-1$, even if level $d-1$ had nothing to do with the dead end ("thrashing"). CBJ tracks `conflict_set[d]` containing only the ancestor levels that actually ruled out values at $d$, and jumps directly back to `culprit = max(conflict_set[d])`.
20. **Q20: Why is merging conflict sets (`conf[culprit] |= conf[d] \ {culprit}`) essential for completeness?**
    - **A**: Suppose jumping to `culprit` also exhausts its remaining values. Without inheriting the reason why level $d$ failed, `culprit` wouldn't know which earlier ancestor caused the deeper downstream dead end, potentially looping or missing valid jumps and breaking completeness.
21. **Q21: When does CBJ behave identically to chronological backtracking?**
    - **A**: Whenever `max(conflict_set[d]) == d - 1` (the immediate predecessor caused the conflict) — in which case our code increments `backtracks` instead of `backjumps`.

---

## Topic 8: Min-Conflicts Local Search

22. **Q22: Why is Min-Conflicts classified as incomplete?**
    - **A**: It repairs a complete assignment locally without systematically recording explored states. It can stall in local plateaus or exhaust `max_iterations` even when a solution exists, and it can never certify unsatisfiability (`SolverStatus.UNSATISFIABLE` is only provable by complete solvers).
23. **Q23: How did Min-Conflicts perform experimentally relative to constructive solvers?**
    - **A**: It achieved the lowest mean runtime (`16.98 ms` Matrix A, `18.64 ms` Matrix B) and lowest peak memory (`24.82 KB` / `29.06 KB`), though its soft objective was slightly worse (`0.2410` vs `0.2315–0.2352` in Matrix A; `0.2438` vs `0.1977` in Matrix B).
24. **Q24: How do you ensure reproducibility in randomized Min-Conflicts?**
    - **A**: By passing deterministic trial seeds from `SeedManager` into an isolated `random.Random(seed)` instance rather than calling global `random`.

---

## Topic 9: Minimum Remaining Values (MRV)

25. **Q25: Why is MRV called the "fail-first" heuristic?**
    - **A**: Picking the variable with the fewest legal remaining values (`len(domains[v])`) detects inevitable dead ends as shallowly in the search tree as possible, multiplying pruning leverage and minimizing wasted exponential exploration.
26. **Q26: How fast did MRV run compared to Basic Backtracking in your saved experiments?**
    - **A**: In Matrix A, mean runtime fell from `48.2656 ms` (Basic) to `20.3034 ms` (MRV) — a **2.38x speedup**; in Matrix B, from `68.8935 ms` to `24.4043 ms` (**2.82x speedup**).
27. **Q27: When can MRV tie across multiple variables?**
    - **A**: Whenever several unassigned emergencies have equal candidate fleet or team counts, necessitating the Degree heuristic as a tie-breaker.

---

## Topic 10: Degree Heuristic

28. **Q28: Does the Degree Heuristic count *all* constraints or only constraints to *unassigned* variables?**
    - **A**: In [core/csp/heuristics.py](../core/csp/heuristics.py), it explicitly counts `binary_neighbors(var_id)` that remain inside `unassigned`. Constraints to already-assigned variables have already acted (or been pruned) and no longer reduce future branching factor.
29. **Q29: Why is Degree usually used secondary to MRV rather than primary?**
    - **A**: MRV directly targets domain size = 0 or 1 (forced moves/dead ends). Degree is most valuable when multiple variables tie on domain size.
30. **Q30: Why did `MRV + Degree` track closely with `MRV` alone (`20.63 ms` vs `20.30 ms`) in Matrix A?**
    - **A**: On 6-emergency waves with zero backtracks (`bt = 0`), the extra unassigned-degree count slightly adds selection loop cost without reducing explored nodes (`10.67` nodes in both).

---

## Topic 11: Least Constraining Value (LCV)

31. **Q31: Why do variable ordering (MRV/Degree: fail-first) and value ordering (LCV: succeed-first) appear opposite?**
    - **A**: You *must* assign **every** variable eventually, so failing on a constrained variable immediately saves entire subtrees ("fail-first"). Conversely, you only need **one** valid value per variable, so trying the value least likely to block neighbors ("succeed-first") minimizes backtracking.
32. **Q32: What was the most surprising empirical observation about LCV in your Matrix A & B results?**
    - **A**: Adding LCV caused mean runtime to spike (`20.63 ms -> 102.62 ms` in Matrix A; `27.23 ms -> 136.03 ms` in Matrix B) because counting ruled-out values over all unassigned neighbor pairs at every step (`O(d^2 * deg)`) cost far more than fixed-order checking when `bt = 0`.
33. **Q33: When would LCV actually pay off despite its per-node overhead?**
    - **A**: On deeply coupled, tight instances near the phase transition where guessing the wrong hospital or multi-slot vehicle causes hundreds of expensive backtracks down-tree.

---

## Topic 12: BFS vs. UCS vs. Dijkstra vs. A*

34. **Q34: Why did BFS produce suboptimal routes (`27.60 min` vs `26.13 min` in Matrix A) compared to UCS/Dijkstra/A*?**
    - **A**: BFS minimizes hop count in FIFO edge order, completely ignoring `length_km`, speed limits, and congestion multipliers. A 2-hop congested collector route beats a 3-hop fast highway path in hops while costing more minutes.
35. **Q35: How do your UCS and Dijkstra implementations differ technically in [core/graph/search.py](../core/graph/search.py)?**
    - **A**: Both are implemented independently using `heapq` without calling NetworkX. UCS follows best-first AI goal termination (`if g > best[u]: continue`, stopping on goal pop), while Dijkstra explicitly maintains a `settled` closed set alongside stale-entry pruning (`if u in settled or d > dist[u]: continue`) for single-source settlement.
36. **Q36: How did you verify no NetworkX search functions were used?**
    - **A**: NetworkX is restricted strictly inside `DhakaRoadGraph` storage (`nx.DiGraph`) and `osmnx_loader`; `core/graph/search.py` performs manual `deque`, `heapq`, relaxation, visited/settled sets, and parent backtracking, enforced cleanly by inspection and unit tests (`test_graph_search.py`).

---

## Topic 13: Admissible Heuristics & Consistency in A*

37. **Q37: Prove why your Haversine heuristic $h(n)$ is admissible for `metric="time"`.**
    - **A**: For any nodes $n, g$: geodesic great-circle distance $d_{\text{Hav}}(n, g) \le d_{\text{road}}(n, g)$. Along any actual route edges $e_k$, speed $\le v_{\max} = \max_{e \in E} \text{base\_speed}(e)$ and congestion $\ge 1.0$, so actual travel time $h^*(n) = \sum \frac{60 \cdot d_k}{\text{speed}_k}\text{cong}_k \ge \frac{60 \cdot d_{\text{road}}(n, g)}{v_{\max}} \ge \frac{60 \cdot d_{\text{Hav}}(n, g)}{v_{\max}} = h(n)$. Hence $h(n) \le h^*(n)$.
38. **Q38: Is your Haversine heuristic also consistent (monotone)? Why?**
    - **A**: Yes. By the spherical triangle inequality, $d_{\text{Hav}}(u, g) \le d_{\text{Hav}}(u, v) + d_{\text{Hav}}(v, g) \le d_{\text{road}}(u, v) + d_{\text{Hav}}(v, g)$. Dividing by $v_{\max}/60$ yields $h(u) \le c_{\text{min-time}}(u, v) + h(v) \le c(u, v) + h(v)$, guaranteeing optimality on first goal expansion without re-opening closed nodes.
39. **Q39: Why did A* take slightly longer wall-clock ms than UCS (`0.70 ms` vs `0.23 ms`) even though it expanded 38.6% fewer nodes in Matrix B?**
    - **A**: On a small 28-node, 83-directed-edge network (`6` emergency stations, `8` hospitals; `SYNTHETIC_MODEL`), `heapq` pops take nanoseconds, whereas calling pure-Python trigonometric `haversine_km()` (`sin`, `cos`, `atan2`, `sqrt`) per edge adds fixed microsecond overhead. On `2,000+`-node road networks, exponential expansion savings overwhelm per-node math.

---

## Topic 14: Graph Representation

40. **Q40: Why model Dhaka roads as a *directed* graph (`nx.DiGraph`) rather than undirected?**
    - **A**: Urban Dhaka features one-way flyovers, divided U-turn corridors, and directional peak-hour bottlenecks where `u -> v` and `v -> u` have different accessibility, congestion factors, or blockages.
41. **Q41: How are vehicle-type access restrictions modeled?**
    - **A**: Every `RoadEdge` stores `allowed_vehicle_types`. Narrow local lanes can disallow heavy `FIRE_BRIGADE` or `RESCUE_VEHICLE` units while still allowing `AMBULANCE` transit, checked dynamically per `vehicle_type` during `accessible_neighbors()`.
42. **Q42: How does your system distinguish synthetic reference roads from real OSM data?**
    - **A**: `DhakaRoadGraph.data_source` tags `"SYNTHETIC_MODEL"` alongside explicit disclaimers in [config/settings.py](../config/settings.py), and optional `osmnx_loader.py` only reads offline-cached GraphML files when selected.

---

## Topic 15: Dynamic Simulation Engine

43. **Q43: Explain the distinction between simulation clock time and system computation runtime.**
    - **A**: Simulation time (`current_time_min`, `0..120 min`) tracks virtual operational timelines (dispatch at `t=0`, road blockage at `t=2.0m`, hospital handover at `t=43.5m`), whereas `system_execution_time_ms` measures real CPU wall-clock execution via `time.perf_counter()`.
44. **Q44: Walk through the vehicle lifecycle states during an emergency mission.**
    - **A**: `AVAILABLE` $\to$ `EN_ROUTE` (station to scene) $\to$ `AT_SCENE` (on-site stabilization/service) $\to$ `TRANSPORTING` (scene to hospital, if required) $\to$ `AVAILABLE` (hospital handover complete, slot freed, position updated, pending queue re-evaluated), or `UNAVAILABLE` during breakdown.
45. **Q45: How does `SimulationEngine` prevent an already-busy vehicle from being double-assigned in step-by-step execution?**
    - **A**: Only resources strictly in `ResourceStatus.AVAILABLE` enter candidate pools for subsequent pending/new emergencies, verified across every step by `validate_simulation_history()`.

---

## Topic 16: Reallocation & Recovery Logic

46. **Q46: What happens in `SimulationEngine` if an active emergency's corridor is blocked mid-route?**
    - **A**: `_recalculate_or_release_assignment()` detects every active plan whose `to_scene_path` or `to_hospital_path` traverses the blocked edge `(u, v)`. It invokes `GraphTravelOracle` from the current node: if an accessible detour fits within `deadline_min`, the path updates in place (e.g., `DEMO_E1` at `t=2.0m`); otherwise, the assignment is safely cancelled back to `PENDING` and resources freed.
47. **Q47: What happens when a vehicle breaks down mid-dispatch (`VEHICLE_BREAKDOWN`)?**
    - **A**: As observed in `live_demo.py` (`t=5.0m`), the vehicle status switches to `UNAVAILABLE`, active hospital reservations/team slots for that mission are cleanly released (`DEMO_E1` returns to `pending`), and once another compatible vehicle completes its run (`t=21.4m`), `DEMO_E1` is automatically reallocated.
48. **Q48: How is an incident requiring multiple vehicles handled if 1 vehicle breaks down?**
    - **A**: Any mission disruption involving one assigned slot cleanly releases/resets the incident's slot consistency so partial ghost dispatches do not violate multi-slot hard constraints.

---

## Topic 17: Computational Complexity & Scaling

49. **Q49: Why did emergency coverage drop from `77.0%` (`100` reqs) to `35.2%` (`250` reqs) at 0% blockage?**
    - **A**: Because fleet capacity (`30` vehicles total: `10/5/15`) and mission duration (`~35–36 min` mean arrival + return) cap total throughput over a fixed `120 min` horizon; even `100%` fleet utilization saturates around `55–60` completed + `~20` active dispatches before new arrivals miss deadlines.
50. **Q50: Why did `Pending + Completed + Failed` not equal simple addition in naive intuition?**
    - **A**: In `compute_system_metrics()`, `covered_cnt = completed_cnt + assigned_cnt` (where active in-progress emergencies at horizon end are `IN_PROGRESS`/`ASSIGNED` rather than `PENDING` or `FAILED`). `Completed + Assigned + Pending + Failed` partitions all 100% of requests cleanly.
51. **Q51: What is the difference in complexity between AC-3 preprocessing and full Backtracking search?**
    - **A**: AC-3 is polynomial in variables/edges/domain size ($O(e d^3)$) and scales cleanly across batches, whereas general CSP backtracking is worst-case exponential $O(d^n)$, motivating priority-ordered wave batching (`partial_priority_allocation`) when $n = 250$.

---

## Topic 18: Practical Limitations & Engineering Rigor

52. **Q52: Why does your constructive CSP solver report `guarantees_optimality = False` on $J(A)$?**
    - **A**: Because Backtracking and CBJ stop at the *first* assignment satisfying 100% of hard constraints rather than proving no better soft-objective assignment $J(A') < J(A)$ exists across the entire search tree (which would require Branch-and-Bound).
53. **Q53: How did you independently verify your CSP solver results aren't silently buggy?**
    - **A**: Via `IndependentConstraintValidator` ([core/csp/validator.py](../core/csp/validator.py)), which independently audits unary, binary, multi-slot distinctness, deadline feasibility, and hospital regular/ICU bed sums from scratch outside the solver loop — alongside 69 automated `pytest` checks.
54. **Q54: What real-world data engineering would be needed to deploy this for Dhaka 999 emergency dispatch?**
    - **A**: Replacing static synthetic speed factors with live GPS/traffic API feeds, importing full OSMnx road networks (`~10,000+` intersections with turn penalties), modeling hospital ER handover turnaround times, and backing in-memory simulation state with transactional PostgreSQL/PostGIS storage.
