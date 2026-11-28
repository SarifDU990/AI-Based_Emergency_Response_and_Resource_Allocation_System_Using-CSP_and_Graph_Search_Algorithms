# Graph Search Engine: BFS, UCS, Dijkstra, and A* Search

## 1. Implementation Integrity
All four search algorithms in `core/graph/search.py` are implemented manually in Python using `collections.deque` (BFS) and `heapq` (UCS, Dijkstra, A*). NetworkX built-in search/shortest-path functions are **never** invoked.

---

## 2. Algorithm Summary & Complexity

| Algorithm | Data Structure | Objective Optimized | Optimal on Weighted Graphs? | Time Complexity | Space Complexity |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BFS** | FIFO Queue (`deque`) | Hop count ($|E(P)|$) | **No** (ignores edge weights) | $O(|V| + |E|)$ | $O(|V|)$ |
| **UCS** | Min-Heap (`heapq`) on $g(n)$ | Non-negative selected cost | **Yes** | $O((|V| + |E|)\log |V|)$ | $O(|V|)$ |
| **Dijkstra** | Min-Heap (`heapq`) on $d[n]$ | Non-negative selected cost | **Yes** (single-pair & SSSP) | $O((|V| + |E|)\log |V|)$ | $O(|V|)$ |
| **A*** | Min-Heap (`heapq`) on $f(n)=g(n)+h(n)$ | Non-negative selected cost | **Yes** (with admissible $h$) | $O((|V| + |E|)\log |V|)$ worst-case; pruned by $h$ | $O(|V|)$ |

---

## 3. Pseudocode

### 3.1 Breadth-First Search (BFS)
```text
FUNCTION BFS(G, start, goal):
    queue <- FIFO([start]); visited <- {start}; parent[start] <- None
    while queue not empty:
        u <- pop_left(queue)
        if u == goal: return reconstruct_path(parent, start, goal)
        for v in accessible_neighbors(G, u):
            if v not in visited:
                visited.add(v); parent[v] <- u; push_right(queue, v)
    return NOT_FOUND
```

### 3.2 Uniform Cost Search (UCS)
```text
FUNCTION UCS(G, start, goal, weight_fn):
    frontier <- MinHeap([(0, start)]); best_cost[start] <- 0; explored <- {}
    while frontier not empty:
        (g, u) <- pop_min(frontier)
        if u in explored or g > best_cost[u]: continue
        explored.add(u)
        if u == goal: return reconstruct_path(parent, start, goal)
        for edge (u -> v) in accessible_outgoing(G, u):
            w <- weight_fn(u, v)  # must be >= 0
            if g + w < best_cost.get(v, inf):
                best_cost[v] <- g + w; parent[v] <- u
                push(frontier, (g + w, v))
    return NOT_FOUND
```

### 3.3 Dijkstra's Algorithm (with Stale Entry Handling)
```text
FUNCTION DIJKSTRA(G, start, goal, weight_fn):
    dist[v] <- inf for all v; dist[start] <- 0
    pq <- MinHeap([(0, start)])
    while pq not empty:
        (d_u, u) <- pop_min(pq)
        if d_u > dist[u]: continue   # skip stale heap entry
        if u == goal: return reconstruct_path(parent, start, goal)
        for edge (u -> v) in accessible_outgoing(G, u):
            alt <- d_u + weight_fn(u, v)
            if alt < dist[v]:
                dist[v] <- alt; parent[v] <- u
                push(pq, (alt, v))
    return NOT_FOUND
```

### 3.4 A* Search & Heuristic Consistency Proof
```text
FUNCTION A_STAR(G, start, goal, weight_fn, h):
    g_score[start] <- 0
    open_heap <- MinHeap([(h(start, goal), 0, start)]); closed <- {}
    while open_heap not empty:
        (f, g, u) <- pop_min(open_heap)
        if u in closed or g > g_score[u]: continue
        closed.add(u)
        if u == goal: return reconstruct_path(parent, start, goal)
        for edge (u -> v) in accessible_outgoing(G, u):
            tentative_g <- g + weight_fn(u, v)
            if tentative_g < g_score.get(v, inf):
                g_score[v] <- tentative_g; parent[v] <- u
                push(open_heap, (tentative_g + h(v, goal), tentative_g, v))
    return NOT_FOUND
```

#### Admissibility & Consistency Proof (`build_admissible_heuristic`)
Let $d_{\text{hav}}(u, v)$ denote the WGS84 Haversine great-circle distance between nodes $u$ and $v$. Define:
$$r_{\min} = \min_{(u,v) \in E_{\text{open}}} \frac{w(u, v)}{d_{\text{hav}}(u, v)} \ge 0$$
(and $r_{\min} = 0$ if any open edge has $w(u, v) = 0$). Then set $h(n) = r_{\min} \cdot d_{\text{hav}}(n, \text{goal})$.
1. **Consistency (Monotonicity)**: For every accessible edge $(u, v)$:
   $$h(u) = r_{\min} \cdot d_{\text{hav}}(u, \text{goal}) \le r_{\min} \cdot \left(d_{\text{hav}}(u, v) + d_{\text{hav}}(v, \text{goal})\right) \le w(u, v) + h(v)$$
   by the spherical triangle inequality and definition of $r_{\min}$.
2. **Admissibility**: Since $h(\text{goal}) = 0$ and $h$ is consistent, $h(n) \le c^*(n, \text{goal})$ holds for every node $n$, guaranteeing A* finds an optimal path upon popping `goal`.

---

## 4. Route Objectives & Limitations
- **Shortest Distance $\neq$ Fastest Route**: A short congested `local` street (`1.0 km` at `10 km/h` = `6.0 min`) can be slower than a longer `highway` bypass (`2.5 km` at `50 km/h` = `3.0 min`).
- **BFS vs. Weighted Search**: BFS minimizes edge hops, which can choose slow or distant routes through high-weight hubs.
- **Limitations**: Non-negative edge weights are required by UCS, Dijkstra, and A*; dynamic road blockages invalidate cached paths (`GraphTravelOracle.clear_cache()`).
