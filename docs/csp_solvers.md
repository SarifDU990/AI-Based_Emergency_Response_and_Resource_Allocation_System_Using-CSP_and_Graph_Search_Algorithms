# CSP Search Algorithms & Heuristics

## 1. Summary of Completeness, Soundness, and Optimality

| Solver | Soundness | Completeness | Global Optimality | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Backtracking Search** | Yes (audited by `IndependentConstraintValidator`) | Yes (within step/time budget) | **No** (returns first hard-valid solution) | Can use static order or MRV/Degree/LCV + FC/MAC |
| **Conflict-Directed Backjumping (CBJ)** | Yes (audited by `IndependentConstraintValidator`) | Yes (within step/time budget) | **No** (returns first hard-valid solution) | Tracks conflict sets and jumps directly to deepest culprit |
| **Min-Conflicts Local Search** | Yes (invalid assignments rejected) | **No** (incomplete stochastic search) | **No** | May fail within `max_steps`; cannot prove UNSAT |

> **Important Distinction**: Finding a feasible solution in Backtracking or CBJ proves **hard-constraint satisfiability**, NOT **soft-objective optimality**. Selecting the minimum-cost plan requires branch-and-bound or exhaustive search over all feasible plans.

---

## 2. Variable & Value Ordering Heuristics

1. **Minimum Remaining Values (MRV)**: Selects the unassigned variable with the smallest remaining legal domain $|D(X)|$ ("fail-first" principle).
   - Complexity per selection: $O(n)$ where $n$ is unassigned variables.
2. **Degree Heuristic**: Selects (or breaks MRV ties with) the unassigned variable participating in the highest number of binary constraints with other **unassigned** variables.
   - Complexity per selection: $O(n + e)$.
3. **Least Constraining Value (LCV)**: Orders values $v \in D(X)$ by ascending number of compatible values eliminated from unassigned binary neighbors ("succeed-first" principle).
   - Complexity per variable: $O(d^2 \cdot \deg(X))$.

---

## 3. Backtracking Search

### Pseudocode
```text
FUNCTION BACKTRACK(assignment, domains, unassigned):
    if unassigned is empty: return SUCCESS(assignment)
    X <- SELECT-UNASSIGNED-VARIABLE(unassigned, MRV, Degree)
    for each val in ORDER-DOMAIN-VALUES(X, LCV):
        if CHECK-HARD-CONSTRAINTS(X = val, assignment):
            assignment[X] <- val
            ok, next_domains <- PROPAGATE(X = val, domains)  # None / FC / MAC
            if ok and BACKTRACK(assignment, next_domains, unassigned \ {X}):
                return SUCCESS
            remove X from assignment; restore domains
            backtracks <- backtracks + 1
    return FAILURE
```
- **Worst-Case Complexity**: Time $O(d^n \cdot c)$ where $c$ is constraint check cost; Space $O(n \cdot d)$ for domain snapshots along recursion depth $n$.

---

## 4. Genuine Conflict-Directed Backjumping (CBJ)

### Relationship with Chronological Backtracking
Chronological Backtracking always steps back exactly 1 level to $X_{k-1}$ when $X_k$ fails, even if $X_{k-1}$ had nothing to do with $X_k$'s failure ("thrashing"). **CBJ** maintains a conflict set $\text{conf}(X_k)$ recording which already-assigned ancestor variables actually violated constraints against $X_k$'s candidate values. When all values of $X_k$ fail:
1. If $\text{conf}(X_k) = \emptyset$, the CSP is unsatisfiable at root level.
2. Otherwise, CBJ identifies the deepest (most recently assigned) culprit $X_c \in \text{conf}(X_k)$.
3. CBJ merges $\text{conf}(X_c) \leftarrow \text{conf}(X_c) \cup (\text{conf}(X_k) \setminus \{X_c\})$ so conflict history is never lost.
4. If $X_c$ is earlier than the immediate parent $X_{k-1}$, CBJ **jumps directly** back to $X_c$, skipping all irrelevant intermediate assignments.

### Complexity, Advantages & Limitations
- **Worst-Case Complexity**: Still exponential $O(d^n)$ in the worst case, Space $O(n^2)$ for conflict sets.
- **Advantage**: Eliminates redundant thrashing across independent intermediate variables.
- **Disadvantage**: Conflict-set bookkeeping overhead; with strong MRV+MAC propagation, many conflicts are already detected earlier via domain wipeout.

---

## 5. Min-Conflicts Local Search

### Logic & Pseudocode
```text
FUNCTION MIN-CONFLICTS(csp, max_steps, seed):
    assignment <- GREEDY-SEEDED-INITIAL-ASSIGNMENT(csp)
    for step = 1 to max_steps:
        conflicted <- { X in vars | CONFLICTS(X, assignment) > 0 }
        if conflicted is empty:
            return FEASIBLE(assignment)
        X <- RANDOM-CHOICE(conflicted)
        if RANDOM() < noise_prob:
            assignment[X] <- RANDOM-OTHER-VALUE(D[X])
        else:
            assignment[X] <- ARGMIN_{v in D[X]} CONFLICTS(X = v, assignment)
    return TIMEOUT / FAILED (if conflicts remain)
```
- **Complexity**: Time $O(\text{max\_steps} \cdot (n + d \cdot \text{checks}))$; Space $O(n)$.
- **Limitation**: Incomplete—cannot prove unsatisfiability and may stall in local minima or exceed `max_steps` on tightly constrained instances.
