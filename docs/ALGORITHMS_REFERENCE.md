# Complete Algorithms Reference

This document provides structured, textbook-accurate academic specifications for all **13 AI algorithms** implemented from scratch in this project (9 CSP algorithms/heuristics + 4 Graph Search algorithms), directly grounded in [core/csp/](../core/csp/) and [core/graph/](../core/graph/).

---

## Part A: CSP Consistency Algorithms ([core/csp/consistency.py](../core/csp/consistency.py))

### 1. Node Consistency (NC)

- **Definition**: A CSP is *node-consistent* if every value in every variable's domain satisfies all unary constraints imposed on that single variable.
- **Purpose**: Eliminate intrinsically illegal candidates (wrong vehicle type, missing capabilities, dead-end routes, inadequate hospital beds) before pairwise checks or search begin.
- **Working Principle**: Scans each variable $X_i$ and retains only values $v \in D_i$ passing every predicate in $C_{\text{unary}}(X_i)$.
- **Pseudocode**:
  ```text
  function NODE-CONSISTENCY(csp, domains):
      for each var in csp.variables:
          filtered <- []
          for each val in domains[var]:
              if all(uc.predicate(val) for uc in unary_constraints[var]):
                  filtered.append(val)
          domains[var] <- filtered
          if domains[var] is empty:
              return INCONSISTENT(empty_var=var)
      return CONSISTENT(domains)
  ```
- **Step-by-Step Example**: Variable $X^{\text{hosp}}_{E1}$ starts with domain `[DMCH, BSMMU, Kurmitola]`. `E1` requires ICU $\ge 2$ and Cardiac capability. If Kurmitola has only 1 ICU bed, `UC(E1, Kurmitola)` returns `False` $\implies$ domain becomes `[DMCH, BSMMU]`.
- **Time Complexity**: $O(n \cdot d \cdot c_u)$, where $n = |X|$, $d = \max_i |D_i|$, and $c_u$ is max unary constraints per variable.
- **Space Complexity**: $O(n \cdot d)$ for non-destructive domain snapshots.
- **Advantages**: Ultra-fast linear filtering; shrinks domains before expensive binary checks; detects obvious unassignability immediately.
- **Disadvantages**: Cannot detect conflicts across two or more variables (e.g., two emergencies competing for the sole ambulance).
- **Role in This Project**: Implemented in `enforce_node_consistency()`; first pass in consistency inspection and builder domain checks.

---

### 2. Arc Consistency (AC)

- **Definition**: A directed arc $(X_i, X_j)$ is *arc-consistent* iff for every value $x \in D_i$, there exists at least one support value $y \in D_j$ satisfying all binary constraints $C(X_i, X_j)$.
- **Purpose**: Prune values that are locally valid under unary checks but have zero compatible partners in connected variables.
- **Working Principle**: Uses pairwise `REVISE(Xi, Xj)` across binary constraint edges; in full arc consistency (`enforce_arc_consistency`), checks all directed binary arcs until a pass makes no change or finds an empty domain.
- **Pseudocode**:
  ```text
  function REVISE(csp, domains, Xi, Xj):
      revised <- false
      for each x in copy(domains[Xi]):
          has_support <- exists y in domains[Xj] such that all binary(Xi, Xj, x, y) hold
          if not has_support:
              remove x from domains[Xi]
              revised <- true
      return revised
  ```
- **Step-by-Step Example**: Suppose $X^{\text{veh}}_{E1}$ has `[AMB_1]` and $X^{\text{veh}}_{E2}$ has `[AMB_1, AMB_2]`, linked by $X^{\text{veh}}_{E1} \ne X^{\text{veh}}_{E2}$. `REVISE(E2_veh, E1_veh)` checks `AMB_1`: the only partner in $D(E1\_veh)$ is `AMB_1`, violating $\ne$, so `AMB_1` is pruned from $D(E2\_veh)$, leaving `[AMB_2]`. Unlike naive duplicate checking, `REVISE` also verifies heterogeneous binary predicates such as `effective_response(veh) + scene_to_hospital(hosp) <= deadline`.
- **Time Complexity**: $O(e \cdot d^2)$ per full sweep over $e$ directed binary arcs.
- **Space Complexity**: $O(n \cdot d + e)$.
- **Advantages**: Prunes deep dead ends early without guessing during backtracking; strictly uses actual binary constraint predicates.
- **Disadvantages**: Still blind to $n$-ary global constraints ($k \ge 3$), such as 3 emergencies each wanting 2 beds at a hospital with 4 beds total.
- **Role in This Project**: Implemented in `revise()` and `enforce_arc_consistency()`, enforcing genuine binary constraints (inequality, coupled total-trip deadlines, slot symmetry breaking).

---

### 3. AC-3 (Arc Consistency Algorithm #3)

- **Definition**: Queue-driven propagation algorithm (Mackworth, 1977) that achieves full arc consistency across a CSP network without rescanning unaffected arcs.
- **Purpose**: Efficiently propagate domain reductions transitively across chains of connected binary variables.
- **Working Principle**: Seeds a FIFO `deque` with all directed arcs $(X_i, X_j)$. Pops $(X_i, X_j)$ and calls `REVISE(Xi, Xj)`. If $D_i$ changes: (a) if $D_i = \emptyset$, abort immediately with `INCONSISTENT`; (b) otherwise re-enqueue $(X_k, X_i)$ for every binary neighbor $X_k \ne X_j$.
- **Pseudocode**:
  ```text
  function AC3(csp, domains):
      queue <- deque(all directed binary arcs (Xi, Xj))
      while queue is not empty:
          (Xi, Xj) <- queue.popleft()
          if REVISE(csp, domains, Xi, Xj):
              if domains[Xi] is empty:
                  return INCONSISTENT(empty_var=Xi)
              for each Xk in binary_neighbors(Xi) \ {Xj}:
                  if (Xk, Xi) not in queue:
                      queue.append((Xk, Xi))
      return CONSISTENT(domains)
  ```
- **Step-by-Step Example**: Consider chain $A \ne B$, $B \ne C$ with $D(A)=\{V1\}$, $D(B)=\{V1, V2\}$, $D(C)=\{V2\}$.
  1. `REVISE(B, A)` removes `V1` from $D(B) \implies D(B)=\{V2\}$; re-adds `(C, B)` (and `(A, B)` excluded since neighbor $A = X_j$).
  2. `REVISE(C, B)` finds `V2` in $D(C)$ has no $\ne$-support in $\{V2\}$ $\implies$ removes `V2` from $D(C) \implies D(C)=\emptyset$ $\implies$ returns `INCONSISTENT`.
- **Time Complexity**: $O(e \cdot d^3)$ worst case (each arc enters the queue at most $d$ times, costing $O(d^2)$ per revision).
- **Space Complexity**: $O(e + n \cdot d)$ for the arc queue and domain snapshot.
- **Advantages**: Avoids $O(n^2)$ blind passes; quickly exposes hidden multi-hop chain inconsistencies.
- **Disadvantages**: Cannot capture global capacity constraints (`GlobalConstraint`s of arity $n > 2$), which are handled separately in search and `IndependentConstraintValidator`.
- **Role in This Project**: Implemented in `enforce_ac3()`; supports pre-search consistency inspection in the UI (`p05_csp_solver.py`) and MAC propagation mode (`propagation_mode="ac3"`).

---

## Part B: CSP Search Algorithms & Heuristics ([core/csp/solvers.py](../core/csp/solvers.py), [core/csp/heuristics.py](../core/csp/heuristics.py))

### 4. Backtracking Search

- **Definition**: Systematic depth-first recursive search assigning one variable at a time and undoing invalid branches upon constraint violations.
- **Purpose**: Guarantee soundness and completeness (find a valid solution if one exists within time/step budgets, or prove unsatisfiability).
- **Working Principle**: Selects an unassigned variable, iterates candidate values, verifies unary + assigned binary + incremental global constraints, optionally prunes remaining domains via Forward Checking or AC-3, recurses, and restores domains if downstream recursion fails.
- **Pseudocode**:
  ```text
  function BACKTRACK(assignment, domains):
      if |assignment| == |csp.variables|:
          return VALIDATE_GLOBAL(assignment)
      var <- SELECT_UNASSIGNED_VARIABLE(csp, domains, unassigned)
      for each val in ORDER_DOMAIN_VALUES(csp, domains, var):
          if CONSISTENT(assignment + {var: val}):
              saved <- snapshot(domains)
              assign var = val
              if PROPAGATE(domains, var, val) succeeds:
                  res <- BACKTRACK(assignment, domains)
                  if res is solution: return res
              restore(domains, saved); unassign var
      backtracks += 1
      return FAILURE
  ```
- **Step-by-Step Example**: Assigns `E1_veh = AMB_1`. Forward checking removes `AMB_1` from `E2_veh`. Assigns `E1_hosp = DMCH` (verifying arrival deadline). Moves to `E2_veh`, finds `AMB_2` consistent. Completes leaf and passes `IndependentConstraintValidator`.
- **Time Complexity**: Worst case $O(d^n)$ (exponential), drastically pruned by propagation and heuristics in practice.
- **Space Complexity**: $O(n \cdot d)$ stack depth with forward-checking domain snapshots.
- **Advantages**: Complete, sound, deterministic, clean domain restoration.
- **Disadvantages**: Exhibits "thrashing" without ordering heuristics or backjumping; stops at first valid plan (`guarantees_optimality = False`).
- **Role in This Project**: Implemented in `solve_backtracking()`, serving as the baseline (`Basic`) and combined with `MRV`, `Degree`, and `LCV`.

---

### 5. Conflict-Directed Backjumping (CBJ)

- **Definition**: An intelligent backtracking algorithm (Prosser, 1993) that tracks per-variable conflict sets and jumps directly back to the most recent culprit variable responsible for a dead end.
- **Purpose**: Eliminate chronological thrashing across unrelated intermediate variables when solving loosely decoupled clusters or tight bottlenecks.
- **Working Principle**: Each variable level $i$ records ancestor assignment levels `conf[i]` that invalidated its values or triggered dead ends. If level $i$ exhausts all values, CBJ finds $b = \max(\text{conf}[i])$. If $b < i - 1$, it jumps straight back to level $b$ (`backjumps += 1`), clearing levels $b+1 \dots i$, and merges $\text{conf}[b] \leftarrow \text{conf}[b] \cup (\text{conf}[i] \setminus \{b\})$.
- **Pseudocode**:
  ```text
  function CBJ(level):
      if level == n: return SOLUTION
      X <- order[level]; conf[level] <- empty
      for each val in domain[X]:
          conflicts <- CHECK_CONSISTENCY_RETURN_ANCESTORS(X, val)
          if conflicts is empty:
              assign X = val
              status, jump_to <- CBJ(level + 1)
              if status == SOLVED: return SOLVED
              if jump_to < level:
                  unassign X; return FAILED, jump_to   // backjump past this level!
              conf[level] <- conf[level] U returned_conf_set
          else:
              conf[level] <- conf[level] U conflicts
      if conf[level] is empty: return UNSAT, -1
      target <- max(conf[level])
      if target < level - 1: backjumps += 1 else: backtracks += 1
      merge_conf[target] <- conf[level] \ {target}
      return FAILED, target
  ```
- **Step-by-Step Example**: Suppose levels 0..3 assign `(E1_veh, E2_hosp, E3_team, E4_veh)`. `E4_veh` fails exclusively against `E1_veh` (`conf[3] = {0}`). Instead of pointlessly re-trying alternative hospitals/teams at levels 2 and 1, CBJ jumps straight from level 3 to level 0 (`backjumps += 1`) and merges conflict information into level 0.
- **Time Complexity**: Worst-case $O(d^n)$, but exponentially fewer backtracks on structured conflict graphs compared to chronological backtracking.
- **Space Complexity**: $O(n^2)$ to track per-level conflict ancestor sets.
- **Advantages**: Provably skips futile intermediate re-assignments while remaining sound and complete.
- **Disadvantages**: Conflict-set maintenance overhead; if all failures come from immediate parent $i - 1$, behaves identically to chronological backtracking.
- **Role in This Project**: Implemented in `solve_backjumping()` (without reducing to simple backtracking).

---

### 6. Min-Conflicts Local Search

- **Definition**: Iterative repair heuristic local search starting from a complete assignment and minimizing constraint violations greedily over conflicted variables.
- **Purpose**: Provide fast anytime conflict repair with minimal memory footprint on loosely constrained waves.
- **Working Principle**: Generates an initial complete assignment across all variables using seeded RNG (`random.Random(seed)`). While conflicts remain and steps $< \text{max\_iterations}$: picks a conflicted variable, evaluates candidate domain values counting total remaining violations (unary + binary + global capacity), chooses a minimum-conflict value (with small random restart probability to escape plateaus).
- **Pseudocode**:
  ```text
  function MIN-CONFLICTS(csp, max_steps, seed):
      rng <- Random(seed)
      current <- INITIAL_SEEDED_ASSIGNMENT(csp, rng)
      for step in 1 .. max_steps:
          conflicted <- VARIABLES_IN_VIOLATED_CONSTRAINTS(current)
          if conflicted is empty: return VALID_SOLUTION(current)
          var <- rng.choice(conflicted)
          best_val <- argmin_{v in domain[var]} COUNT_CONFLICTS(current with var=v)
          current[var] <- best_val
      return TIMEOUT / INCOMPLETE
  ```
- **Step-by-Step Example**: Initial random assignment puts `AMB_1` on both `E1_veh` and `E2_veh` (1 conflict). Step 1 picks `E2_veh`, scans `[AMB_1 (1 conflict), AMB_2 (0 conflicts)]`, reassigns `E2_veh = AMB_2`, yielding 0 conflicts in 1 move (`nodes = 1`, `bt = 0`).
- **Time Complexity**: $O(I \cdot n \cdot d \cdot c)$ for $I$ iterations ($I \le \text{local\_search\_max\_iterations} = 2000$).
- **Space Complexity**: $O(n)$ (stores only current assignment, smallest memory profile in Matrix A/B: `24.82–29.06 KB`).
- **Advantages**: Extremely fast on under-constrained waves (`16.98 ms` / `18.64 ms` mean in our matrices); tiny memory footprint.
- **Disadvantages**: **Incomplete** — cannot prove infeasibility and can get trapped in local minima on tight multi-resource constraints.
- **Role in This Project**: Implemented in `solve_min_conflicts()`; evaluated across 3 stochastic seeds per scenario (`36` and `72` trials in Matrix A & B).

---

### 7. Minimum Remaining Values (MRV) Heuristic

- **Definition**: Variable ordering heuristic ("fail-first") selecting the unassigned variable with the smallest legal domain size $|D_i|$.
- **Purpose**: Expose inevitable dead ends at the top of the search tree before branching on variables with abundant options.
- **Working Principle**: Scans unassigned variables and minimizes `len(domains[var_id])`.
- **Pseudocode**: `return min(unassigned, key=lambda v: len(domains[v]))`
- **Step-by-Step Example**: Emergency $E_1$ (Cardiac ICU) has 1 eligible hospital (`BSMMU`), while $E_2$ (General Medical) has 6. MRV assigns $E_1$'s hospital first, preventing wasted branches that exhaust `BSMMU`'s last ICU bed.
- **Time Complexity**: $O(n)$ per node selection.
- **Space Complexity**: $O(1)$ extra space.
- **Advantages**: Cuts runtime by **2.3x–2.8x** in our experimental matrices (`48.27 ms -> 20.30 ms` in Matrix A; `68.89 ms -> 24.40 ms` in Matrix B) with negligible overhead.
- **Disadvantages**: Does not break ties alone among equal-sized domains (paired with Degree).
- **Role in This Project**: `use_mrv=True` in `select_unassigned_variable()` ([core/csp/heuristics.py](../core/csp/heuristics.py)).

---

### 8. Degree Heuristic

- **Definition**: Variable ordering heuristic selecting the variable participating in the most constraints with *other unassigned variables*.
- **Purpose**: Act as a structural tie-breaker for MRV, prioritizing high-connectivity hub variables that constrain the rest of the problem most strongly.
- **Working Principle**: Computes `-sum(1 for nbr in binary_neighbors(v) if nbr in unassigned)` as secondary tuple key after MRV length.
- **Pseudocode**: `deg(v) = count(n in binary_neighbors(v) if n in unassigned); minimize (len(D[v]), -deg(v), idx(v))`
- **Step-by-Step Example**: Two ambulance slots both have domain size 2 (`AMB_1, AMB_2`). Slot A is coupled to both a hospital variable (deadline coupling) and another slot (`!=`), giving degree 2 vs. degree 1; Degree selects Slot A first.
- **Time Complexity**: $O(n + e)$ per variable selection step.
- **Space Complexity**: $O(1)$ auxiliary.
- **Advantages**: Strong tie-breaker reducing downstream branching when domains have identical sizes.
- **Disadvantages**: Minimal standalone impact when variables have uniform degrees (matched MRV closely at `20.63 ms` vs `20.30 ms` in Matrix A).
- **Role in This Project**: `use_degree=True` in `select_unassigned_variable()`.

---

### 9. Least Constraining Value (LCV) Heuristic

- **Definition**: Value ordering heuristic preferring the domain value $x \in D(X_i)$ that eliminates the fewest compatible options from neighboring unassigned variables' domains.
- **Purpose**: Maximize remaining flexibility so the first chosen branch is most likely to yield a complete solution without backtracking.
- **Working Principle**: For each candidate value $x \in D(X_i)$, iterates each active neighbor $X_j$ and counts how many $y \in D(X_j)$ fail binary constraints with $(X_i=x, X_j=y)$; sorts candidates ascending by total ruled-out count.
- **Pseudocode**:
  ```text
  function ORDER_LCV(csp, domains, var, unassigned):
      for each val in domains[var]:
          ruled_out <- sum(1 for nbr in unassigned_neighbors(var) for nv in domains[nbr]
                           if not constraints_hold(var=val, nbr=nv))
      return values sorted ascending by (ruled_out, original_index)
  ```
- **Step-by-Step Example**: Selecting a hospital for $E_1$: Hospital `H_A` has plenty of deadline slack allowing all ambulances to reach it (`0` ambulance values ruled out), whereas distant `H_B` eliminates 2 slower ambulances due to the binary total-trip deadline constraint $\implies$ LCV tries `H_A` first.
- **Time Complexity**: $O(d^2 \cdot \deg(X_i))$ per variable assignment node.
- **Space Complexity**: $O(d)$.
- **Advantages**: Avoids deep wrong-value guesses on tight multi-deadline waves.
- **Disadvantages**: Empirically measured as the clearest cost trade-off in our results: on 6-emergency waves with zero backtracks, LCV added `102.62 ms` (Matrix A) / `136.03 ms` (Matrix B) of per-node constraint scanning compared to MRV alone (`20.30 ms` / `24.40 ms`).
- **Role in This Project**: `use_lcv=True` in `order_domain_values()`.

---

## Part C: Graph Search Algorithms ([core/graph/search.py](../core/graph/search.py))

### 10. Breadth-First Search (BFS)

- **Definition**: Uninformed level-order graph traversal exploring nodes in increasing hop distance from the start node.
- **Purpose**: Provide an unweighted shortest-hop baseline and verify unweighted reachability when edge weights are ignored.
- **Working Principle**: Uses FIFO `collections.deque`, marks visited nodes on discovery to guarantee each node is enqueued once, and tracks `parent` pointers to reconstruct the hop-optimal path.
- **Pseudocode**:
  ```text
  function BFS(graph, start, goal):
      queue <- deque([start]); visited <- {start}; parent <- {start: None}
      while queue not empty:
          u <- queue.popleft(); expanded += 1
          if u == goal: return reconstruct(parent, start, goal)
          for v in accessible_neighbors(graph, u):
              if v not in visited:
                  visited.add(v); parent[v] <- u; queue.append(v)
      return NOT_FOUND
  ```
- **Step-by-Step Example**: From `N_MOHAKHALI` to `N_SHAHBAGH`, BFS expands hop-1 neighbors (`N_BANANI`, `N_GULSHAN1`, `N_TEJGAON`, `N_FARMGATE`, etc.) — `12` nodes total in `scripts/live_demo.py` — discovering the 2-hop path `N_MOHAKHALI -> N_FARMGATE -> N_SHAHBAGH` (`10.04 min`).
- **Time Complexity**: $O(|V| + |E|)$.
- **Space Complexity**: $O(|V|)$ for `visited`, `parent`, and FIFO queue.
- **Advantages**: Fastest raw execution (`0.0936–0.0957 ms` mean), trivial implementation, hop-optimal.
- **Disadvantages**: **Ignores traffic time, distance, and congestion**, yielding suboptimal weighted travel times (`27.60 min` mean vs. `26.13 min` for UCS/Dijkstra/A* in Matrix A).
- **Role in This Project**: Baseline unweighted pathfinder (`algorithm="bfs"`).

---

### 11. Uniform Cost Search (UCS)

- **Definition**: Best-first search expanding the frontier node with lowest accumulated path cost $g(n)$ from `start`.
- **Purpose**: Guarantee optimal minimum-cost routing on non-negative weighted directed roads without requiring a heuristic.
- **Working Principle**: Uses a min-heap (`heapq`) keyed by `(g_cost, counter, node)`, skipping popped stale entries once `best_cost` is better, relaxing outgoing edges $(u, v)$ when $g(u) + w(u,v) < \text{best\_cost}[v]$, and halting immediately upon popping `goal_node`.
- **Pseudocode**:
  ```text
  function UCS(graph, start, goal, metric):
      pq <- [(0.0, start)]; best <- {start: 0.0}; parent <- {start: None}
      while pq not empty:
          g, u <- heappop(pq)
          if g > best[u]: continue
          expanded += 1
          if u == goal: return reconstruct(parent, start, goal)
          for v in accessible_neighbors(graph, u):
              ng <- g + edge_weight(u, v, metric)
              if ng < best.get(v, inf):
                  best[v] <- ng; parent[v] <- u; heappush(pq, (ng, v))
      return NOT_FOUND
  ```
- **Step-by-Step Example**: On `N_MOHAKHALI -> N_SHAHBAGH` (`metric="time"`), UCS pops nodes by cumulative minutes and reaches `N_SHAHBAGH` cleanly after expanding `9` nodes (`10.04 min`).
- **Time Complexity**: $O((|V| + |E|)\log |V|)$.
- **Space Complexity**: $O(|V|)$ for heap entries and best-cost table.
- **Advantages**: Provably optimal for any non-negative `time`, `distance`, or `cost` metric; does not expand disconnected/worse-cost tails unnecessarily after reaching the goal.
- **Disadvantages**: Explores radially in all cost directions because it has no directional estimate toward `goal`.
- **Role in This Project**: Uninformed weighted optimal search (`algorithm="ucs"`).

---

### 12. Dijkstra's Algorithm

- **Definition**: Classic single-source shortest-path algorithm with non-negative edge weights, maintaining settled nodes and stale priority-queue pruning.
- **Purpose**: Provide an independent shortest-path verifier and alternative optimal weighted router alongside UCS.
- **Working Principle**: Uses a `settled: set[str]` along with `dist[node]` and `heapq`, pushing relaxed targets `(new_dist, v)` (lazy deletion — avoiding $O(|V|)$ decrease-key re-indexing) and ignoring stale pops whenever `u in settled` or `d > dist[u]`. Halts once `goal_node` is settled.
- **Pseudocode**:
  ```text
  function DIJKSTRA(graph, start, goal, metric):
      pq <- [(0.0, start)]; dist <- {start: 0.0}; settled <- {}; parent <- {start: None}
      while pq not empty:
          d, u <- heappop(pq)
          if u in settled or d > dist[u]: continue
          settled.add(u); expanded += 1
          if u == goal: return reconstruct(parent, start, goal)
          for v in accessible_neighbors(graph, u):
              nd <- d + edge_weight(u, v, metric)
              if nd < dist.get(v, inf):
                  dist[v] <- nd; parent[v] <- u; heappush(pq, (nd, v))
      return NOT_FOUND
  ```
- **Step-by-Step Example**: Matches UCS path cost identically on all 72 Matrix A queries (`26.1282 min`) and all 144 Matrix B queries (`24.6398 min`) with `13.2778` and `15.0486` mean expanded nodes respectively.
- **Time Complexity**: $O((|V| + |E|)\log |V|)$.
- **Space Complexity**: $O(|V|)$ (or $O(|E|)$ heap entries with lazy deletion).
- **Advantages**: Simple, rock-solid optimality for non-negative edge weights; cleanly handles stale priority-queue duplicates.
- **Disadvantages**: Like UCS, expands nodes blindly away from the destination when unguided.
- **Role in This Project**: Independent manual Dijkstra implementation (`algorithm="dijkstra"`).

---

### 13. A* Search

- **Definition**: Informed best-first shortest-path algorithm ordering nodes by $f(n) = g(n) + h(n)$, where $g(n)$ is exact path cost from start and $h(n)$ estimates remaining cost to goal.
- **Purpose**: Minimize node expansions toward Dhaka destinations while retaining exact optimality via admissible & consistent heuristics.
- **Working Principle**: Evaluates outgoing edges using $f(v) = g(v) + h(v)$ where $h(v)$ uses geodesic Haversine distance divided by maximum network speed (for `time`) or minimum per-km scaling (for `cost`). Because $d_{\text{Haversine}}(u, g) \le d_{\text{network}}(u, g)$ and actual speeds $\le v_{\max}$ with $\text{congestion} \ge 1$, $h(v) \le h^*(v)$ (admissible) and $h(u) \le c(u, v) + h(v)$ (consistent by triangle inequality).
- **Pseudocode**:
  ```text
  function ASTAR(graph, start, goal, metric, h_fn):
      pq <- [(h_fn(start, goal), 0.0, start)]; g_best <- {start: 0.0}; parent <- {start: None}
      while pq not empty:
          f, g, u <- heappop(pq)
          if g > g_best[u]: continue
          expanded += 1
          if u == goal: return reconstruct(parent, start, goal)
          for v in accessible_neighbors(graph, u):
              ng <- g + edge_weight(u, v, metric)
              if ng < g_best.get(v, inf):
                  g_best[v] <- ng; parent[v] <- u
                  heappush(pq, (ng + h_fn(v, goal), ng, v))
      return NOT_FOUND
  ```
- **Step-by-Step Example**: On `N_MOHAKHALI -> N_SHAHBAGH`, A* expands only **3 nodes** (`N_MOHAKHALI -> N_FARMGATE -> N_SHAHBAGH`) compared to **9 nodes** in UCS/Dijkstra and **12 nodes** in BFS, achieving the exact optimal `10.04 min` (`5.71 km`) route! Across Matrix A/B, A* cut expansions by `32%–39%` (`9.00` vs `13.28`; `9.24` vs `15.05`) with zero loss of optimality.
- **Time Complexity**: $O((|V| + |E|)\log |V|)$ worst case; dramatically sub-linear in practice when heuristic is tight.
- **Space Complexity**: $O(|V|)$ (`g_best`, `parent`, priority heap).
- **Advantages**: Provably optimal and optimally efficient (no admissible search expands fewer nodes up to ties).
- **Disadvantages**: On tiny graphs (28 nodes, 83 directed edges), calling `haversine_km()` per edge in pure Python adds `~0.5 ms` overhead compared to plain UCS (`0.70 ms` vs `0.23 ms`), though node-expansion savings dominate on larger urban extracts.
- **Role in This Project**: Default routing engine (`algorithm="astar"`) used by `GraphTravelOracle`, `HospitalAllocationEngine`, `ResourceAllocationEngine`, and `SimulationEngine`.
