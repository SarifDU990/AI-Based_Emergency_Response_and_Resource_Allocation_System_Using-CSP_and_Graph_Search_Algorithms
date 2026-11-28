"""From-scratch CSP variable and value ordering heuristics: MRV, Degree, and LCV."""

from core.csp.model import CSPProblem


def select_unassigned_variable(
    problem: CSPProblem,
    domains: dict[str, list[str]],
    unassigned: set[str],
    *,
    use_mrv: bool = True,
    use_degree: bool = True,
    ordered_var_ids: tuple[str, ...] | None = None,
) -> str:
    """Select the next unassigned variable using configurable MRV and Degree heuristics.

    - MRV (Minimum Remaining Values): fewest remaining legal domain values.
    - Degree Heuristic: most binary constraints connecting to other unassigned variables.
    - When both MRV and Degree are enabled, Degree breaks MRV ties.
    - Final tie-breaker is deterministic variable order.
    """
    candidates = (
        [vid for vid in ordered_var_ids if vid in unassigned]
        if ordered_var_ids is not None
        else [vid for vid in problem.variables if vid in unassigned]
    )
    if not candidates:
        raise ValueError("Cannot select variable from an empty unassigned set.")

    if not use_mrv and not use_degree:
        return candidates[0]

    def _degree_score(var_id: str) -> int:
        # Count unassigned binary neighbors (higher degree -> chosen earlier)
        return sum(1 for nbr in problem.binary_neighbors(var_id) if nbr in unassigned)

    def _priority_key(var_id: str) -> tuple[int, int, int]:
        mrv_part = len(domains[var_id]) if use_mrv else 0
        deg_part = -_degree_score(var_id) if use_degree else 0
        order_part = candidates.index(var_id)
        return (mrv_part, deg_part, order_part)

    return min(candidates, key=_priority_key)


def order_domain_values(
    problem: CSPProblem,
    domains: dict[str, list[str]],
    var_id: str,
    unassigned: set[str],
    *,
    use_lcv: bool = True,
) -> tuple[list[str], int]:
    """Order candidate values for `var_id` using Least Constraining Value (LCV).

    Returns (ordered_values, constraint_checks_performed).
    LCV prefers values that rule out the fewest choices for neighboring
    unassigned variables.
    """
    values = list(domains[var_id])
    if not use_lcv or len(values) <= 1:
        return values, 0

    active_neighbors = [
        nbr for nbr in problem.binary_neighbors(var_id) if nbr in unassigned and nbr != var_id
    ]
    if not active_neighbors:
        return values, 0

    checks = 0
    scored: list[tuple[int, int, str]] = []

    for idx, val in enumerate(values):
        ruled_out = 0
        for nbr in active_neighbors:
            arc_constraints = problem.constraints_between(var_id, nbr)
            if not arc_constraints:
                continue
            for nbr_val in domains[nbr]:
                checks += len(arc_constraints)
                if not all(bc.check(var_id, val, nbr_val) for bc in arc_constraints):
                    ruled_out += 1
        scored.append((ruled_out, idx, val))

    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored], checks
