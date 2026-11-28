# CSP Consistency Algorithms: Node Consistency, Arc Consistency, and AC-3

## 1. Scope & Global Constraint Separation
Our emergency allocation CSP contains constraints of three arities:
1. **Unary Constraints (Arity 1)** — enforced by **Node Consistency** (`enforce_node_consistency`).
2. **Binary Constraints (Arity 2)** — enforced by **Arc Consistency** (`revise`, `enforce_arc_consistency`) and **AC-3** (`run_ac3`). Examples include Vehicle–Team personnel boarding capacity (`personnel_capacity >= team.capacity`), Vehicle–Hospital total range (`d_scene + d_hosp <= max_range_km`), distinct multi-resource slots, and mutual exclusivity across emergencies.
3. **Global Constraints (Arity $n > 2$)** — **NOT enforced by AC-3**:
   - Hospital regular bed conservation ($\sum_{i: H_i = h} \text{beds}_i \le h.\text{available\_beds}$)
   - Hospital ICU bed conservation ($\sum_{i: H_i = h \land \text{icu}_i} \text{beds}_i \le h.\text{available\_icu\_beds}$)
   - Multi-vehicle / multi-team aggregate capacity ($\sum_m \text{cap}(V_{i,m}) \ge \text{affected}_i$)

**Why Global Constraints are Handled Separately**: AC-3 operates strictly on directed binary arcs $(X_i, X_j)$. Higher-order capacity constraints (e.g., 5 ambulances all compatible individually with 1 hospital having only 3 beds) cannot be captured by pairwise binary constraints without auxiliary decomposition or global propagators. Therefore, Global Constraints are evaluated incrementally during Backtracking/Backjumping/Local Search and audited completely by `IndependentConstraintValidator`.

---

## 2. Node Consistency

### Logic & Pseudocode
Checks every unary constraint $U(X_i)$ against each value $v \in D(X_i)$ and removes values failing any unary predicate.

```text
ALGORITHM ENFORCE-NODE-CONSISTENCY(csp, domains):
    for each var in csp.variables:
        constraints <- unary_constraints_for(var)
        retained <- []
        for each val in domains[var]:
            if all c(val) == True for c in constraints:
                append val to retained
        domains[var] <- retained
        if retained is empty:
            mark inconsistency (empty_domain_var = var)
    return ConsistencyResult(domains_before, domains_after, pruned_values)
```

### Complexity
- Let $n = |V|$ variables, $d = \max_i |D_i|$ domain size, and $u$ unary constraints per variable.
- **Time**: $O(n \cdot d \cdot u)$.
- **Space**: $O(n \cdot d)$ when cloning domain snapshots.

---

## 3. Arc Consistency (`REVISE`)

### Logic & Pseudocode
An arc $(X_i, X_j)$ is arc-consistent iff for every $x \in D(X_i)$ there exists at least one support $y \in D(X_j)$ satisfying **all** binary constraints between $X_i$ and $X_j$.

```text
ALGORITHM REVISE(csp, domains, Xi, Xj):
    revised <- False
    constraints <- binary_constraints_between(Xi, Xj)
    if constraints is empty:
        return False
    retained <- []
    for each x in domains[Xi]:
        if exists y in domains[Xj] such that all c(Xi, x, y) == True for c in constraints:
            append x to retained
        else:
            revised <- True
    if revised:
        domains[Xi] <- retained
    return revised
```

### Complexity
- Checking one arc $(X_i, X_j)$ with $k$ shared binary constraints: **Time** $O(k \cdot d^2)$, **Space** $O(d)$.

---

## 4. AC-3 (Arc Consistency Algorithm #3)

### Logic & Pseudocode
Maintains a FIFO queue of directed arcs. Whenever `REVISE(Xi, Xj)` shrinks $D(X_i)$, every neighbor arc $(X_k, X_i)$ with $X_k \neq X_j$ is re-enqueued because removing values from $D(X_i)$ may eliminate the last support for values in $D(X_k)$.

```text
ALGORITHM AC-3(csp, domains, initial_arcs=None):
    queue <- FIFO queue of initial_arcs (or all directed binary arcs (Xi, Xj))
    while queue is not empty:
        (Xi, Xj) <- pop_front(queue)
        if REVISE(csp, domains, Xi, Xj):
            if domains[Xi] is empty:
                return INCONSISTENT(empty_domain_var = Xi)
            for each Xk in binary_neighbors(Xi) \ {Xj}:
                if (Xk, Xi) not in queue:
                    push_back(queue, (Xk, Xi))
    return CONSISTENT(domains)
```

### Complexity, Advantages, Disadvantages & Limitations
- Let $e = |E_{\text{binary}}|$ binary constraints (so $2e$ directed arcs) and $d = \max |D_i|$.
- **Worst-Case Time**: Each arc $(X_i, X_j)$ can be re-enqueued at most $d$ times (whenever $D(X_j)$ shrinks), and each `REVISE` takes $O(d^2)$, yielding **$O(e \cdot d^3)$**.
- **Space**: $O(e + n \cdot d)$ for the arc queue and domain snapshot.
- **Advantages**: Polynomial-time pruning before search; detects many dead-ends early; integrates seamlessly into search as MAC (`ConsistencyPropagator.propagate_assignment`).
- **Disadvantages / Limitations**:
  - Incomplete in general: an arc-consistent CSP can still be globally unsatisfiable (e.g., 3 variables each with domain `{A, B}` and pairwise `!=` constraints is arc-consistent, yet UNSAT by pigeonhole principle).
  - Does not enforce higher-order global constraints (hospital bed/ICU totals).

---

## 5. Example Execution (Before & After Domain States)

Consider 3 variables with a chain of binary constraints:
- $X_1$: Vehicle for `EMG_1`, initial domain `[V_SMALL, V_VAN]` (unary filter retains both).
- $X_2$: Team for `EMG_1`, initial domain `[T_2, T_4]` (`T_2` size 2, `T_4` size 4).
- $X_3$: Vehicle for `EMG_2`, initial domain `[V_VAN]` (only `V_VAN` meets `EMG_2` unary deadline).
- Binary constraints:
  1. $X_1 \neq X_3$ (no simultaneous reuse of `V_VAN`)
  2. `personnel_capacity(X_1) >= size(X_2)` (`V_SMALL` cap=2, `V_VAN` cap=4)

**Step-by-step AC-3 Trace**:
1. **Before AC-3**:
   - `X_1`: `['V_SMALL', 'V_VAN']`
   - `X_2`: `['T_2', 'T_4']`
   - `X_3`: `['V_VAN']`
2. `REVISE(X_1, X_3)` checks `X_1 != X_3`: `V_VAN` has no support in `['V_VAN']` $\implies$ removes `V_VAN` from `X_1`!
3. Neighbor arc `(X_2, X_1)` is re-enqueued because `D(X_1)` changed.
4. `REVISE(X_2, X_1)` checks `cap(X_1) >= size(X_2)`: with `D(X_1) = ['V_SMALL']` (cap=2), `T_4` (size 4) has no support $\implies$ removes `T_4` from `X_2`!
5. **After AC-3**:
   - `X_1`: `['V_SMALL']` *(pruned `['V_VAN']`)*
   - `X_2`: `['T_2']` *(pruned `['T_4']`)*
   - `X_3`: `['V_VAN']` *(unchanged)*
