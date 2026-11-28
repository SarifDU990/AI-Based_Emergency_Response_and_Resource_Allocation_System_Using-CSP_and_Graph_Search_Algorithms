"""Page 5: CSP Solver — Consistency Pruning, Heuristics, Search & Independent Audit."""

import pandas as pd
import streamlit as st

from core.allocation import IntegratedAllocationConfig, ResourceAllocationEngine
from core.csp import (
    CSPFormulationBuilder,
    CSPSearchConfig,
    ConsistencyPropagator,
)
from core.graph import GraphTravelOracle
from ui.components import render_disclaimer, render_empty_state, render_kpi_card, render_page_header
from ui.state import get_dataset, get_graph


def render() -> None:
    dataset = get_dataset()
    graph = get_graph()

    render_page_header(
        "🧩 CSP Resource Allocation Solver",
        "Configure Backtracking, CBJ, or Local Search with Node/Arc Consistency and heuristics.",
        badge_text="FROM-SCRATCH CSP ENGINE",
        badge_tone="blue",
    )
    render_disclaimer(dataset.metadata.disclaimer)

    with st.container():
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            alg_label = st.selectbox(
                "CSP Algorithm",
                options=["Backtracking", "Conflict-Directed Backjumping", "Min-Conflicts Local Search"],
            )
            alg_map = {
                "Backtracking": "backtracking",
                "Conflict-Directed Backjumping": "backjumping",
                "Min-Conflicts Local Search": "local_search",
            }
            alg_key = alg_map[alg_label]
        with c2:
            route_alg = st.selectbox("Route Search Engine", options=["astar", "dijkstra", "ucs", "bfs"])
            prop_mode = st.selectbox("Propagation Mode", options=["forward_checking", "mac", "none"])
        with c3:
            use_nc = st.checkbox("Node Consistency", value=True)
            use_ac3 = st.checkbox("Arc Consistency (AC-3)", value=True)
            partial_fallback = st.checkbox("Allow Priority Subset Fallback", value=True)
        with c4:
            use_mrv = st.checkbox("MRV Heuristic", value=True)
            use_deg = st.checkbox("Degree Heuristic", value=True)
            use_lcv = st.checkbox("LCV Heuristic", value=True)

        sc1, sc2 = st.columns([2, 1])
        with sc1:
            batch_limit = st.slider(
                "Emergencies Batch Size (sorted by priority)",
                min_value=1,
                max_value=len(dataset.emergencies),
                value=min(10, len(dataset.emergencies)),
            )
        with sc2:
            max_steps = st.number_input("Max Search Steps", min_value=500, max_value=100_000, value=25_000)

    if st.button("Run CSP Solver & Consistency Analysis", type="primary"):
        with st.spinner("Running Node Consistency, AC-3, CSP Search, and Independent Validator..."):
            subset = dataset.emergencies[:batch_limit]
            csp_cfg = CSPSearchConfig(
                algorithm=alg_key,  # type: ignore[arg-type]
                use_node_consistency=use_nc,
                use_arc_consistency=use_ac3,
                propagation_mode=prop_mode,  # type: ignore[arg-type]
                use_mrv=use_mrv,
                use_degree=use_deg,
                use_lcv=use_lcv,
                max_steps=int(max_steps),
                seed=dataset.metadata.seed,
            )
            alloc_cfg = IntegratedAllocationConfig(
                route_algorithm=route_alg,  # type: ignore[arg-type]
                csp_config=csp_cfg,
                allow_partial_priority_allocation=partial_fallback,
            )

            # Inspect CSP formulation & consistency diff explicitly
            oracle = GraphTravelOracle(graph, algorithm=route_alg, metric="time", enable_cache=True)  # type: ignore[arg-type]
            raw_problem = CSPFormulationBuilder().build(
                emergencies=subset,
                vehicles=dataset.vehicles,
                rescue_teams=dataset.rescue_teams,
                hospitals=dataset.hospitals,
                travel_oracle=oracle,
                populate_filtered_domains=False,
            )
            cons_res = ConsistencyPropagator.preprocess(
                raw_problem,
                use_node_consistency=use_nc,
                use_arc_consistency=use_ac3,
                record_trace=False,
            )

            outcome = ResourceAllocationEngine(alloc_cfg).allocate(
                emergencies=subset,
                vehicles=dataset.vehicles,
                rescue_teams=dataset.rescue_teams,
                hospitals=dataset.hospitals,
                graph=graph,
            )
            st.session_state["last_allocation_outcome"] = outcome
            st.session_state["last_csp_problem_inspect"] = (raw_problem, cons_res)

    outcome = st.session_state.get("last_allocation_outcome")
    inspect_pair = st.session_state.get("last_csp_problem_inspect")

    if outcome is None:
        render_empty_state(
            "Solver Not Run Yet",
            "Configure solver options and heuristics above, then click 'Run CSP Solver & Consistency Analysis'.",
        )
        return

    stats = outcome.search_stats
    val_ok = outcome.plan.validation.is_valid
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Solver Status", outcome.plan.status.value.upper(), f"Valid: {val_ok}", tone="green" if val_ok else "red")
    with k2:
        render_kpi_card("Explored Nodes", str(stats.get("explored_nodes", 0)), f"Time: {stats.get('runtime_ms', 0)} ms", tone="blue")
    with k3:
        render_kpi_card("Backtracks / Jumps", f"{stats.get('backtracks', 0)} / {stats.get('backjumps', 0)}", f"Checks: {stats.get('constraint_checks', 0)}", tone="orange")
    with k4:
        render_kpi_card("Assigned", f"{len(outcome.assigned_emergencies)}/{len(outcome.prioritized_emergencies)}", f"Pending: {len(outcome.pending_emergencies)}", tone="green" if not outcome.pending_emergencies else "yellow")
    with k5:
        render_kpi_card("Objective Score", f"{outcome.objective_breakdown.weighted_total_score:.4f}", "Normalized [0, 1] lower=better", tone="slate")

    tab_assign, tab_hosp, tab_vars, tab_diag = st.tabs(
        ["✅ Final Assignments", "🏥 Hospital Selection & Quality", "🔍 Variables & Consistency", "⚠️ Constraints & Infeasibility"]
    )

    with tab_assign:
        if outcome.plan.results:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Emergency": r.emergency_id,
                            "Vehicle": r.vehicle_id,
                            "Team": r.team_id,
                            "Hospital": r.hospital_id or "None",
                            "Arrival (min)": r.arrival_time_min,
                            "Completion (min)": r.completion_time_min,
                            "Dist (km)": r.total_distance_km,
                            "Op Cost": r.operating_cost,
                            "Route": " -> ".join(r.to_scene_path),
                        }
                        for r in outcome.plan.results
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.error("No feasible assignments generated under current constraints.")

    with tab_hosp:
        ob = outcome.objective_breakdown
        st.markdown("**Normalized Soft Objective Breakdown** (all terms normalized in `[0, 1]`, lower is better)")
        oc1, oc2, oc3, oc4, oc5 = st.columns(5)
        oc1.metric("Response Time", f"{ob.normalized_response_time:.4f}")
        oc2.metric("Operational Cost", f"{ob.normalized_operational_cost:.4f}")
        oc3.metric("Travel Distance", f"{ob.normalized_travel_distance:.4f}")
        oc4.metric("Critical Penalty", f"{ob.normalized_critical_penalty:.4f}")
        oc5.metric("Hospital Imbalance", f"{ob.normalized_utilization_imbalance:.4f}")

        if outcome.hospital_recommendations:
            rec_rows = []
            for eid, recs in outcome.hospital_recommendations.items():
                eligible_recs = [r for r in recs if r.is_eligible]
                if eligible_recs:
                    top = eligible_recs[0]
                    rec_rows.append(
                        {
                            "Emergency": eid,
                            "Recommended Hospital": top.hospital_id,
                            "Travel Time (min)": round(top.travel_time_min, 2),
                            "Route Dist (km)": round(top.route_distance_km, 2),
                            "Avail Beds / ICU": f"{top.available_beds} / {top.available_icu_beds}",
                            "Suitability Score": top.recommendation_score,
                        }
                    )
            if rec_rows:
                st.dataframe(pd.DataFrame(rec_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No hospital-requiring emergencies in this batch.")

    with tab_vars:
        if inspect_pair is not None:
            raw_prob, cons_res = inspect_pair
            st.write(
                f"**Variables**: `{len(raw_prob.variables)}` | "
                f"**Unary Constraints**: `{len(raw_prob.unary_constraints)}` | "
                f"**Binary Constraints**: `{len(raw_prob.binary_constraints)}` | "
                f"**Global Constraints**: `{len(raw_prob.global_constraints)}` | "
                f"**Pruned by NC/AC-3**: `{cons_res.total_pruned}`"
            )
            var_rows = [
                {
                    "Variable ID": vid,
                    "Emergency": var.emergency_id,
                    "Kind": var.kind.value,
                    "Initial Domain": len(cons_res.domains_before.get(vid, ())),
                    "Post-Consistency": len(cons_res.domains_after.get(vid, ())),
                    "Pruned": len(cons_res.pruned_values.get(vid, ())),
                }
                for vid, var in list(raw_prob.variables.items())[:100]
            ]
            st.dataframe(pd.DataFrame(var_rows), use_container_width=True, hide_index=True)

    with tab_diag:
        if outcome.plan.validation.is_valid:
            st.success(f"Independent Constraint Validator passed ({outcome.plan.validation.checked_assignments} assignment(s) verified, 0 violations).")
        else:
            st.error("Independent Constraint Validator reported violations:")
            for v in outcome.plan.validation.violations:
                st.write(f"- {v}")

        if outcome.unserved_emergencies:
            st.warning(
                f"Unserved / Pending Emergencies: {len(outcome.unserved_emergencies)} | "
                f"Shortages: {outcome.resource_shortages}"
            )
            fail_df = pd.DataFrame(
                [
                    {"Emergency ID": eid, "Reasons": " ; ".join(reasons)}
                    for eid, reasons in list(outcome.failure_reasons_by_emergency.items())[:50]
                ]
            )
            st.dataframe(fail_df, use_container_width=True, hide_index=True)
