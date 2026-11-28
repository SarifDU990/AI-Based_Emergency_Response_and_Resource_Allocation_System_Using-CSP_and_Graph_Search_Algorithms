# Mathematical CSP Formulation for Emergency Resource Allocation

## 1. Decision Variables (Typed Slot Modeling)
For each active emergency $e_i \in E$ requiring $k_i^{\text{veh}} \ge 1$ vehicles, $k_i^{\text{team}} \ge 1$ rescue teams, and optionally a hospital ($\text{requires\_hospital}(e_i) \in \{\text{True}, \text{False}\}$):

- **Vehicle Assignment Variables**: $V_{i,m}$ for $m \in \{0, \dots, k_i^{\text{veh}} - 1\}$, representing a single `Vehicle` resource ID assigned to slot $m$ of emergency $e_i$.
- **Team Assignment Variables**: $T_{i,r}$ for $r \in \{0, \dots, k_i^{\text{team}} - 1\}$, representing a single `RescueTeam` resource ID assigned to slot $r$ of emergency $e_i$.
- **Hospital Assignment Variable**: $H_i$ (created if and only if `requires_hospital(e_i) == True`), representing a single `Hospital` ID receiving patients from $e_i$.

**Why typed slot variables instead of an opaque combined tuple?**
1. Explicitly distinguishes vehicle assignment, team assignment, and hospital assignment.
2. Naturally supports **multi-resource emergencies** ($k_i^{\text{veh}} > 1$ or $k_i^{\text{team}} > 1$) without combinatorial Cartesian domain blowup ($|V| \times |T| \times |H|$).
3. Enables direct application of Unary (Node Consistency), Binary (Arc Consistency / AC-3), and Global constraints.

---

## 2. Domains
Before filtering, raw domains are $V_{\text{all}}$, $T_{\text{all}}$, and $H_{\text{all}}$. Compatible domains $D(X)$ retain only candidates passing unary feasibility:
- **Vehicle Domain $D(V_{i,m})$**: Available vehicles matching `required_vehicle_types` and `required_vehicle_capabilities`, satisfying single-vehicle patient/personnel capacity when $k_i^{\text{veh}}=1$, reachable to $e_i.\text{location\_node}$ within `max_range_km`, and arriving at or before $e_i.\text{deadline\_min}$.
- **Team Domain $D(T_{i,r})$**: Available rescue teams matching `required_team_skill`, `required_team_capabilities`, size ($\ge \text{min\_team\_size}$ when $k_i^{\text{team}}=1$), and reachable to $e_i.\text{location\_node}$.
- **Hospital Domain $D(H_i)$**: Operational hospitals supporting `required_hospital_capability`, having `available_beds >= beds_needed`, `available_icu_beds >= beds_needed` (if `requires_icu`), and reachable from $e_i.\text{location\_node}$.

---

## 3. Hard Constraints (Must NEVER Be Violated)

### 3.1 Unary Constraints
- **Resource Availability**: $\text{status}(v) = \text{AVAILABLE}$, $\text{status}(t) = \text{AVAILABLE}$, $\text{is\_operational}(h) = \text{True}$.
- **Capability & Emergency-Specific Compatibility**: Vehicle type & capabilities, team specialization & capabilities, hospital medical specialty & ICU support.
- **Road Accessibility & Range (Scene Leg)**: Accessible path exists from $v.\text{current\_node}$ to $e_i.\text{location\_node}$ with distance $\le v.\text{max\_range\_km}$.
- **Deadline Feasibility**: $\max(t_{\text{now}}, v.\text{avail}, e_i.\text{created}) + \frac{\tau(v.\text{node}, e_i.\text{node})}{v.\text{speed\_mult}} \le e_i.\text{deadline\_min}$.

### 3.2 Binary Constraints
- **Within-Emergency Distinct Slots**: For $m \neq m'$, $V_{i,m} \neq V_{i,m'}$; for $r \neq r'$, $T_{i,r} \neq T_{i,r'}$.
- **No Simultaneous Use Across Emergencies**: For $e_i \neq e_j$, $V_{i,m} \neq V_{j,m'}$ and $T_{i,r} \neq T_{j,r'}$ in single-wave mode (or non-overlapping time windows in multi-trip scheduling).
- **Vehicle–Team Personnel Capacity**: $\text{personnel\_capacity}(V_{i,0}) \ge \text{capacity}(T_{i,0})$ for 1-to-1 dispatch.
- **Vehicle–Hospital Accessibility & Total Range**: Path $(e_i.\text{node} \to H_i.\text{node})$ is accessible and $d(V_{i,m}, e_i) + d(e_i, H_i) \le V_{i,m}.\text{max\_range\_km}$.

### 3.3 Global (N-ary) Constraints
- **Hospital Bed Conservation**: $\forall h \in H,\; \sum_{i : H_i = h} \text{beds\_required}(e_i) \le h.\text{available\_beds}$.
- **Hospital ICU Conservation**: $\forall h \in H,\; \sum_{i : H_i = h \land e_i.\text{icu}} \text{beds\_required}(e_i) \le h.\text{available\_icu\_beds}$.
- **Multi-Resource Aggregate Capacity**: For $k_i^{\text{veh}} > 1$ with hospital transport, $\sum_m \text{capacity}(V_{i,m}) \ge e_i.\text{affected\_people}$; for $k_i^{\text{team}} > 1$, $\sum_r \text{capacity}(T_{i,r}) \ge e_i.\text{min\_team\_size}$.
- **Required Resource Quantity**: Every assigned emergency receives exact counts $k_i^{\text{veh}}$ and $k_i^{\text{team}}$.

---

## 4. CSP vs. Weighted CSP (COP) & Normalized Objective Function

### Conceptual Distinction
1. **Feasibility (Pure CSP)**: Answers *"Does an assignment $\mathcal{A}$ exist that satisfies 100% of Hard Constraints?"* Hard constraints are strict Boolean predicates; violating even one renders $\mathcal{A}$ invalid.
2. **Optimization (Weighted CSP / Constraint Optimization Problem)**: Among *hard-feasible* solutions, selects $\mathcal{A}^*$ minimizing the normalized soft objective $J(\mathcal{A}) \in [0, 1]$. Hard constraints are **never** converted into soft penalties.
3. **Priority Scheduling**: Ranks emergencies by urgency score $P(e_i) \in [0, 1]$ to determine variable/dispatch ordering, urgency weights, and subset selection only when the user explicitly enables fallback on an UNSAT instance.

### Priority Score Formula
$$P(e_i) = \frac{w_s \cdot \frac{\text{rank}(e_i)}{4} + w_c \cdot \min\!\left(1, \frac{\text{affected}(e_i)}{A_{\text{ref}}}\right) + w_u \cdot \left(1 - \min\!\left(1, \frac{\max(0, \text{deadline}_i - t_{\text{now}})}{H_{\text{ref}}}\right)\right) + w_t \cdot u(\text{type}_i)}{w_s + w_c + w_u + w_t}$$

### Unit-Normalized Soft Objective Function $J(\mathcal{A})$
Every term is dimensionless in $[0, 1]$ before combining:
$$J(\mathcal{A}) = \frac{\alpha_1 \bar{T}_{\text{norm}} + \alpha_2 \bar{C}_{\text{norm}} + \alpha_3 \bar{D}_{\text{norm}} + \alpha_4 \bar{P}_{\text{crit}} + \alpha_5 \bar{U}_{\text{imb}} + \alpha_6 \bar{S}_{\text{slack}}}{\sum_{k=1}^6 \alpha_k}$$
- $\bar{T}_{\text{norm}} = \frac{1}{|E|} \sum_i \min\!\left(1, \frac{T_{\text{arrival}}(i) - t_{\text{created}}(i)}{\text{deadline}_i - t_{\text{now}}}\right)$ (Response Time)
- $\bar{C}_{\text{norm}} = \frac{1}{|E|} \sum_i \min\!\left(1, \frac{\text{cost}_i}{C_{\text{ref}}}\right)$ (Operational Cost)
- $\bar{D}_{\text{norm}} = \frac{1}{|E|} \sum_i \min\!\left(1, \frac{\text{dist}_i}{D_{\text{ref}}}\right)$ (Travel Distance)
- $\bar{P}_{\text{crit}} = \frac{1}{|E|} \sum_i P(e_i) \cdot \tilde{T}_i$ (Critical Priority Response Penalty)
- $\bar{U}_{\text{imb}} = \min\!\left(1, 2 \cdot \sigma(\text{post\_occupancy}(H))\right)$ (Hospital Utilization Balance)
- $\bar{S}_{\text{slack}} = \frac{1}{|E|} \sum_i \max(0, 2(\frac{T_{\text{arrival}}(i)}{\text{deadline}_i} - 0.5))$ (Late-Slack Margin Penalty)

---

## 5. Worked Numerical Example

Suppose $t_{\text{now}} = 0$, $C_{\text{ref}} = 5000$, $D_{\text{ref}} = 40\text{ km}$, and we have **2 emergencies**:
- **$E_1$ (Medical, Critical)**: At `N_FARMGATE`, `affected_people=2`, `deadline=30 min`, `requires_hospital=True`, `requires_icu=True`, `required_vehicle_count=1`, `required_team_count=1`.
- **$E_2$ (Fire, High)**: At `N_TEJGAON`, `affected_people=0`, `deadline=45 min`, `requires_hospital=False`, `required_vehicle_count=1`, `required_team_count=1`.

**Resources**:
- Vehicles: `V_AMB1` (Ambulance, `cap=2`, `pers_cap=4`, `speed_mult=1.0`, at `N_MOHAKHALI`, time to Farmgate = `8 min`, `3.0 km`, `fixed=120`, `op=30/km`); `V_FIRE1` (Fire Brigade, `cap=1`, `pers_cap=6`, at `N_TEJGAON`, time to Tejgaon = `0 min`, `0 km`, `fixed=250`, `op=55/km`).
- Teams: `T_MED1` (Paramedic, size 3), `T_FIRE1` (Firefighter, size 5).
- Hospitals: `H_1` (`N_SHAHBAGH`, `avail_beds=10/50`, `avail_icu=2/10`, supports `{TRAUMA, ICU, GENERAL_EMERGENCY}`, Farmgate $\to$ Shahbagh = `10 min`, `4.0 km`).

**CSP Instantiation**:
- Variables: $V_{1,0}, T_{1,0}, H_1, V_{2,0}, T_{2,0}$ (5 variables).
- Compatible Domains:
  - $D(V_{1,0}) = \{\text{V\_AMB1}\}$ (`V_FIRE1` pruned by type & capability)
  - $D(T_{1,0}) = \{\text{T\_MED1}\}$
  - $D(H_1) = \{\text{H\_1}\}$
  - $D(V_{2,0}) = \{\text{V\_FIRE1}\}$
  - $D(T_{2,0}) = \{\text{T\_FIRE1}\}$
- Hard Constraints Check:
  - `V_AMB1`: `cap=2 >= 2`, `pers_cap=4 >= 3`, `arrival=8 <= 30`, total dist $= 3 + 4 = 7 \le 150$, `H_1` has `ICU` and `2 >= 2` ICU beds $\implies$ **Hard-Valid!**
  - `V_FIRE1`: `pers_cap=6 >= 5`, `arrival=0 <= 45`, `requires_hospital=False` $\implies$ **Hard-Valid!**
- Soft Evaluation ($E_1$: `dist=7 km`, `cost = 120 + 7*30 = 330`, `resp_ratio=8/30=0.2667`; $E_2$: `dist=0`, `cost=250`, `resp_ratio=0`):
  - $\bar{T}_{\text{norm}} = (0.2667 + 0)/2 = 0.1333$
  - $\bar{C}_{\text{norm}} = (330/5000 + 250/5000)/2 = 0.0580$
  - $\bar{D}_{\text{norm}} = (7/40 + 0)/2 = 0.0875$

---

## 6. Infeasibility & Limitations
1. **Infeasibility Handling**: When any domain becomes empty or global capacity cannot be satisfied (e.g., 100 simultaneous emergencies vs. 30 vehicles in single-wave mode), `CSPFormulationBuilder` populates `InfeasibilityReport` (`empty_domain_vars`, `resource_shortages`, `hospital_shortages`) and `IndependentConstraintValidator` rejects any incomplete/violating plan. Hard constraints are never softened.
2. **Modeling Limitations**:
   - **Static Snapshot Assumption**: Single-wave CSP formulation assumes fixed travel times and simultaneous non-reuse; multi-trip sequential reuse requires rolling-horizon waves (handled by the Simulation/Allocation orchestration layer).
   - **Coarse Team Travel**: Teams co-located at stations are modeled with reachability checks; explicit rendezvous routing between separate vehicle and team base nodes is simplified to shared station or scene arrival compatibility.
   - **Discrete Slot Cardinality**: Multi-resource requests split demand across $k$ slots using aggregate vehicle/team capacity checks rather than continuous fractional flow.
