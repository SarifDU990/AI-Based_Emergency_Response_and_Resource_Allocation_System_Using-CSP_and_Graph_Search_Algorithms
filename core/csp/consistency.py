"""From-scratch CSP consistency algorithms: Node Consistency, Arc Consistency, and AC-3.

NOTE ON CONSTRAINT ARITY:
- Node Consistency enforces UnaryConstraints (arity = 1).
- Arc Consistency and AC-3 enforce BinaryConstraints (arity = 2).
- GlobalConstraints (n-ary constraints such as hospital bed/ICU conservation and
  multi-vehicle aggregate capacity) are NOT enforced by AC-3; they are evaluated
  explicitly during search and audited by IndependentConstraintValidator.
"""

from collections import deque
from dataclasses import dataclass

from core.csp.model import BinaryConstraint, CSPProblem, UnaryConstraint


@dataclass(frozen=True)
class ConsistencyResult:
    """Immutable audit record of domain states before and after consistency propagation."""

    algorithm: str
    is_consistent: bool
    domains_before: dict[str, tuple[str, ...]]
    domains_after: dict[str, tuple[str, ...]]
    pruned_values: dict[str, tuple[str, ...]]
    total_pruned: int
    revisions_performed: int
    arcs_processed: int
    empty_domain_var: str | None = None
    trace: tuple[str, ...] = ()

    def format_domain_diff(self) -> str:
        """Format a readable before-and-after domain comparison for logs and UI."""
        lines: list[str] = []
        for var_id in self.domains_before:
            before = list(self.domains_before[var_id])
            after = list(self.domains_after[var_id])
            pruned = list(self.pruned_values.get(var_id, ()))
            if pruned:
                lines.append(f"{var_id}: {before} -> {after} (pruned {pruned})")
            else:
                lines.append(f"{var_id}: {before} -> {after} (unchanged)")
        return "\n".join(lines)


def snapshot_domains(problem: CSPProblem) -> dict[str, list[str]]:
    """Create a deep mutable copy of variable domains without mutating problem."""
    return {var_id: list(var.domain) for var_id, var in problem.variables.items()}


def apply_domains(problem: CSPProblem, domains: dict[str, list[str]]) -> None:
    """Write a working domain snapshot back onto a CSPProblem."""
    for var_id, values in domains.items():
        if var_id in problem.variables:
            problem.variables[var_id].domain = list(values)


def _freeze_domains(domains: dict[str, list[str]]) -> dict[str, tuple[str, ...]]:
    return {var_id: tuple(vals) for var_id, vals in domains.items()}


def _compute_pruned(
    before: dict[str, tuple[str, ...]],
    after: dict[str, tuple[str, ...]],
) -> tuple[dict[str, tuple[str, ...]], int]:
    pruned: dict[str, tuple[str, ...]] = {}
    total = 0
    for var_id, orig in before.items():
        after_set = set(after.get(var_id, ()))
        removed = tuple(v for v in orig if v not in after_set)
        if removed:
            pruned[var_id] = removed
            total += len(removed)
    return pruned, total


def _build_binary_constraint_index(
    problem: CSPProblem,
) -> tuple[dict[tuple[str, str], list[BinaryConstraint]], dict[str, list[str]]]:
    """Index binary constraints and ordered neighbors per variable."""
    constraints_by_arc: dict[tuple[str, str], list[BinaryConstraint]] = {}
    neighbors: dict[str, list[str]] = {vid: [] for vid in problem.variables}

    for bc in problem.binary_constraints:
        constraints_by_arc.setdefault((bc.var_a, bc.var_b), []).append(bc)
        constraints_by_arc.setdefault((bc.var_b, bc.var_a), []).append(bc)
        if bc.var_b not in neighbors[bc.var_a]:
            neighbors[bc.var_a].append(bc.var_b)
        if bc.var_a not in neighbors[bc.var_b]:
            neighbors[bc.var_b].append(bc.var_a)

    return constraints_by_arc, neighbors


def enforce_node_consistency(
    problem: CSPProblem,
    *,
    domains: dict[str, list[str]] | None = None,
    in_place: bool = False,
    record_trace: bool = False,
) -> ConsistencyResult:
    """Enforce all UnaryConstraints by removing invalid values from variable domains."""
    working = (
        {vid: var.domain for vid, var in problem.variables.items()}
        if in_place and domains is None
        else (domains if domains is not None else snapshot_domains(problem))
    )
    before = _freeze_domains(working)
    trace: list[str] = []

    unary_by_var: dict[str, list[UnaryConstraint]] = {}
    for uc in problem.unary_constraints:
        unary_by_var.setdefault(uc.var_id, []).append(uc)

    empty_var: str | None = None
    revisions = 0

    for var_id in problem.variables:
        constraints = unary_by_var.get(var_id, [])
        current_vals = working[var_id]
        if not current_vals and empty_var is None:
            empty_var = var_id

        if not constraints:
            continue

        revisions += 1
        retained: list[str] = []
        for val in current_vals:
            if all(uc.predicate(val) for uc in constraints):
                retained.append(val)
            elif record_trace:
                trace.append(f"NC pruned {val!r} from {var_id}")
        working[var_id] = retained

        if not retained and empty_var is None:
            empty_var = var_id

    after = _freeze_domains(working)
    pruned, total_pruned = _compute_pruned(before, after)

    return ConsistencyResult(
        algorithm="node_consistency",
        is_consistent=(empty_var is None),
        domains_before=before,
        domains_after=after,
        pruned_values=pruned,
        total_pruned=total_pruned,
        revisions_performed=revisions,
        arcs_processed=0,
        empty_domain_var=empty_var,
        trace=tuple(trace),
    )


def revise(
    problem: CSPProblem,
    domains: dict[str, list[str]],
    xi: str,
    xj: str,
    *,
    constraints_by_arc: dict[tuple[str, str], list[BinaryConstraint]] | None = None,
    trace: list[str] | None = None,
) -> bool:
    """Remove values from domains[xi] that have no compatible support in domains[xj].

    Checks every BinaryConstraint defined between xi and xj.
    Returns True iff at least one value was removed from domains[xi].
    """
    if constraints_by_arc is not None:
        arc_constraints = constraints_by_arc.get((xi, xj), [])
    else:
        arc_constraints = problem.constraints_between(xi, xj)

    if not arc_constraints:
        return False

    domain_i = domains[xi]
    domain_j = domains[xj]
    revised = False
    retained: list[str] = []

    for x_val in domain_i:
        has_support = False
        for y_val in domain_j:
            if all(bc.check(xi, x_val, y_val) for bc in arc_constraints):
                has_support = True
                break
        if has_support:
            retained.append(x_val)
        else:
            revised = True
            if trace is not None:
                trace.append(f"REVISE({xi}, {xj}) pruned {x_val!r} from {xi}")

    if revised:
        domains[xi] = retained
    return revised


def enforce_arc_consistency(
    problem: CSPProblem,
    *,
    domains: dict[str, list[str]] | None = None,
    in_place: bool = False,
    record_trace: bool = False,
) -> ConsistencyResult:
    """Perform a single sweep of directed Arc Consistency (REVISE) across all binary arcs.

    Unlike AC-3, this does not re-queue neighbor arcs upon modification; use
    `run_ac3` for full iterative fixed-point propagation.
    """
    working = (
        {vid: var.domain for vid, var in problem.variables.items()}
        if in_place and domains is None
        else (domains if domains is not None else snapshot_domains(problem))
    )
    before = _freeze_domains(working)
    trace: list[str] = []
    constraints_by_arc, neighbors = _build_binary_constraint_index(problem)

    empty_var: str | None = next((vid for vid, d in working.items() if not d), None)
    revisions = 0
    arcs_processed = 0

    for xi, nbrs in neighbors.items():
        for xj in nbrs:
            arcs_processed += 1
            if revise(
                problem,
                working,
                xi,
                xj,
                constraints_by_arc=constraints_by_arc,
                trace=trace if record_trace else None,
            ):
                revisions += 1
                if not working[xi] and empty_var is None:
                    empty_var = xi

    after = _freeze_domains(working)
    pruned, total_pruned = _compute_pruned(before, after)

    return ConsistencyResult(
        algorithm="arc_consistency",
        is_consistent=(empty_var is None),
        domains_before=before,
        domains_after=after,
        pruned_values=pruned,
        total_pruned=total_pruned,
        revisions_performed=revisions,
        arcs_processed=arcs_processed,
        empty_domain_var=empty_var,
        trace=tuple(trace),
    )


def run_ac3(
    problem: CSPProblem,
    *,
    domains: dict[str, list[str]] | None = None,
    initial_arcs: list[tuple[str, str]] | None = None,
    apply_node_consistency_first: bool = False,
    in_place: bool = False,
    record_trace: bool = False,
) -> ConsistencyResult:
    """Execute the standard queue-based AC-3 constraint propagation algorithm.

    Args:
        problem: Formal CSPProblem containing variables and binary constraints.
        domains: Optional mutable working domain dict (preserves problem domains if omitted).
        initial_arcs: Optional subset of directed arcs (xi, xj) to seed the queue (e.g. for MAC).
        apply_node_consistency_first: Optionally run Node Consistency before AC-3.
        in_place: Mutate problem.variables[*].domain directly when domains is None.
        record_trace: Record individual value-pruning steps for inspection.
    """
    working = (
        {vid: var.domain for vid, var in problem.variables.items()}
        if in_place and domains is None
        else (domains if domains is not None else snapshot_domains(problem))
    )
    before = _freeze_domains(working)
    trace: list[str] = []

    if apply_node_consistency_first:
        nc_res = enforce_node_consistency(
            problem,
            domains=working,
            in_place=False,
            record_trace=record_trace,
        )
        trace.extend(nc_res.trace)
        if not nc_res.is_consistent:
            after_nc = _freeze_domains(working)
            pruned_nc, total_nc = _compute_pruned(before, after_nc)
            return ConsistencyResult(
                algorithm="ac3",
                is_consistent=False,
                domains_before=before,
                domains_after=after_nc,
                pruned_values=pruned_nc,
                total_pruned=total_nc,
                revisions_performed=nc_res.revisions_performed,
                arcs_processed=0,
                empty_domain_var=nc_res.empty_domain_var,
                trace=tuple(trace),
            )

    # Check pre-existing empty domains
    for var_id, vals in working.items():
        if not vals:
            after_empty = _freeze_domains(working)
            pruned_empty, total_empty = _compute_pruned(before, after_empty)
            return ConsistencyResult(
                algorithm="ac3",
                is_consistent=False,
                domains_before=before,
                domains_after=after_empty,
                pruned_values=pruned_empty,
                total_pruned=total_empty,
                revisions_performed=0,
                arcs_processed=0,
                empty_domain_var=var_id,
                trace=tuple(trace),
            )

    constraints_by_arc, neighbors = _build_binary_constraint_index(problem)

    queue: deque[tuple[str, str]] = deque()
    in_queue: set[tuple[str, str]] = set()

    if initial_arcs is not None:
        seed_arcs = initial_arcs
    else:
        seed_arcs = [
            (xi, xj)
            for xi, nbrs in neighbors.items()
            for xj in nbrs
        ]

    for arc in seed_arcs:
        if arc not in in_queue and arc in constraints_by_arc:
            queue.append(arc)
            in_queue.add(arc)

    arcs_processed = 0
    revisions = 0
    empty_var: str | None = None

    while queue:
        xi, xj = queue.popleft()
        in_queue.discard((xi, xj))
        arcs_processed += 1

        if revise(
            problem,
            working,
            xi,
            xj,
            constraints_by_arc=constraints_by_arc,
            trace=trace if record_trace else None,
        ):
            revisions += 1
            if not working[xi]:
                empty_var = xi
                break
            for xk in neighbors.get(xi, ()):
                if xk != xj:
                    arc_k = (xk, xi)
                    if arc_k not in in_queue:
                        queue.append(arc_k)
                        in_queue.add(arc_k)

    after = _freeze_domains(working)
    pruned, total_pruned = _compute_pruned(before, after)

    return ConsistencyResult(
        algorithm="ac3",
        is_consistent=(empty_var is None),
        domains_before=before,
        domains_after=after,
        pruned_values=pruned,
        total_pruned=total_pruned,
        revisions_performed=revisions,
        arcs_processed=arcs_processed,
        empty_domain_var=empty_var,
        trace=tuple(trace),
    )


class ConsistencyPropagator:
    """Integration interface for CSP search solvers (preprocessing, FC, and MAC)."""

    @staticmethod
    def preprocess(
        problem: CSPProblem,
        *,
        use_node_consistency: bool = True,
        use_arc_consistency: bool = True,
        in_place: bool = False,
        record_trace: bool = False,
    ) -> ConsistencyResult:
        """Run configured pre-search consistency propagation."""
        working = (
            {vid: var.domain for vid, var in problem.variables.items()}
            if in_place
            else snapshot_domains(problem)
        )
        before = _freeze_domains(working)
        trace: list[str] = []
        revisions = 0
        arcs_processed = 0
        empty_var: str | None = None

        if use_node_consistency:
            nc = enforce_node_consistency(
                problem,
                domains=working,
                in_place=False,
                record_trace=record_trace,
            )
            trace.extend(nc.trace)
            revisions += nc.revisions_performed
            if not nc.is_consistent:
                empty_var = nc.empty_domain_var

        if empty_var is None and use_arc_consistency:
            ac3 = run_ac3(
                problem,
                domains=working,
                apply_node_consistency_first=False,
                in_place=False,
                record_trace=record_trace,
            )
            trace.extend(ac3.trace)
            revisions += ac3.revisions_performed
            arcs_processed += ac3.arcs_processed
            if not ac3.is_consistent:
                empty_var = ac3.empty_domain_var

        after = _freeze_domains(working)
        pruned, total_pruned = _compute_pruned(before, after)

        return ConsistencyResult(
            algorithm="preprocess",
            is_consistent=(empty_var is None),
            domains_before=before,
            domains_after=after,
            pruned_values=pruned,
            total_pruned=total_pruned,
            revisions_performed=revisions,
            arcs_processed=arcs_processed,
            empty_domain_var=empty_var,
            trace=tuple(trace),
        )

    @staticmethod
    def propagate_assignment(
        problem: CSPProblem,
        domains: dict[str, list[str]],
        assigned_var: str,
        assigned_value: str,
        *,
        unassigned_vars: set[str] | None = None,
        maintain_arc_consistency: bool = True,
    ) -> tuple[bool, dict[str, list[str]], int]:
        """Propagate `assigned_var = assigned_value` on a cloned domain state.

        Supports both Maintaining Arc Consistency (MAC via AC-3 seeded with neighbor
        arcs) and Forward Checking (1-step REVISE on unassigned neighbors).
        Returns (is_consistent, new_domains, pruned_count) without mutating input `domains`.
        """
        new_domains = {vid: list(vals) for vid, vals in domains.items()}
        new_domains[assigned_var] = [assigned_value]

        neighbors = [
            nbr
            for nbr in problem.binary_neighbors(assigned_var)
            if unassigned_vars is None or nbr in unassigned_vars
        ]
        seed_arcs = [(nbr, assigned_var) for nbr in neighbors]

        if maintain_arc_consistency:
            res = run_ac3(
                problem,
                domains=new_domains,
                initial_arcs=seed_arcs,
                apply_node_consistency_first=False,
                in_place=False,
            )
            return res.is_consistent, new_domains, res.total_pruned

        # Forward Checking: revise only direct neighbors of assigned_var
        pruned_count = 0
        for nbr in neighbors:
            before_len = len(new_domains[nbr])
            if revise(problem, new_domains, nbr, assigned_var):
                pruned_count += before_len - len(new_domains[nbr])
                if not new_domains[nbr]:
                    return False, new_domains, pruned_count
        return True, new_domains, pruned_count
