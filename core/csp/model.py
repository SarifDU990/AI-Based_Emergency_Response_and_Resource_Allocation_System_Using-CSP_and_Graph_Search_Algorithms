"""Mathematical CSP model entities: variables, domains, unary/binary/global constraints."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from core.models import EmergencyRequest, Hospital, RescueTeam, Vehicle
from utils.validators import require_non_empty, require_non_negative


class VariableKind(str, Enum):
    """Distinguishes whether a CSP variable assigns a vehicle, team, or hospital."""

    VEHICLE = "vehicle"
    TEAM = "team"
    HOSPITAL = "hospital"


@dataclass
class CSPVariable:
    """Typed CSP decision variable for an emergency resource or hospital slot."""

    var_id: str
    emergency_id: str
    kind: VariableKind
    slot_index: int
    domain: list[str]
    initial_domain: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        self.var_id = require_non_empty(self.var_id, "var_id")
        self.emergency_id = require_non_empty(self.emergency_id, "emergency_id")
        require_non_negative(self.slot_index, "slot_index")
        if not self.initial_domain:
            self.initial_domain = tuple(self.domain)


@dataclass(frozen=True)
class UnaryConstraint:
    """Unary hard constraint over a single CSP variable."""

    constraint_id: str
    var_id: str
    description: str
    predicate: Callable[[str], bool]


@dataclass(frozen=True)
class BinaryConstraint:
    """Binary hard constraint linking two CSP variables."""

    constraint_id: str
    var_a: str
    var_b: str
    description: str
    predicate: Callable[[str, str], bool]

    def involves(self, var_id: str) -> bool:
        return var_id == self.var_a or var_id == self.var_b

    def other_var(self, var_id: str) -> str:
        return self.var_b if var_id == self.var_a else self.var_a

    def check(self, var_first: str, val_first: str, val_second: str) -> bool:
        """Evaluate predicate regardless of argument order."""
        if var_first == self.var_a:
            return self.predicate(val_first, val_second)
        return self.predicate(val_second, val_first)


@dataclass(frozen=True)
class GlobalConstraint:
    """N-ary global hard constraint (e.g., hospital bed/ICU capacity, aggregate capacity)."""

    constraint_id: str
    scope: tuple[str, ...]
    kind: str
    description: str
    evaluator: Callable[[dict[str, str]], tuple[bool, str | None]]


@dataclass(frozen=True)
class InfeasibilityReport:
    """Structured explanation when domain generation detects resource deficits."""

    is_preliminary_feasible: bool
    empty_domain_vars: tuple[str, ...]
    reasons_by_var: dict[str, tuple[str, ...]]
    resource_shortages: dict[str, int]
    hospital_shortages: dict[str, int]


@dataclass
class CSPProblem:
    """Complete formal CSP instance separating hard feasibility from soft optimization."""

    emergencies: dict[str, EmergencyRequest]
    vehicles: dict[str, Vehicle]
    rescue_teams: dict[str, RescueTeam]
    hospitals: dict[str, Hospital]
    variables: dict[str, CSPVariable]
    unary_constraints: list[UnaryConstraint] = field(default_factory=list)
    binary_constraints: list[BinaryConstraint] = field(default_factory=list)
    global_constraints: list[GlobalConstraint] = field(default_factory=list)
    infeasibility_report: InfeasibilityReport = field(
        default_factory=lambda: InfeasibilityReport(
            is_preliminary_feasible=True,
            empty_domain_vars=(),
            reasons_by_var={},
            resource_shortages={},
            hospital_shortages={},
        )
    )

    def variables_for_emergency(self, emergency_id: str) -> list[CSPVariable]:
        return [v for v in self.variables.values() if v.emergency_id == emergency_id]

    def binary_neighbors(self, var_id: str) -> set[str]:
        neighbors: set[str] = set()
        for c in self.binary_constraints:
            if c.involves(var_id):
                neighbors.add(c.other_var(var_id))
        return neighbors

    def constraints_between(self, var_a: str, var_b: str) -> list[BinaryConstraint]:
        return [
            c
            for c in self.binary_constraints
            if (c.var_a == var_a and c.var_b == var_b)
            or (c.var_a == var_b and c.var_b == var_a)
        ]

    def has_empty_domain(self) -> bool:
        return any(len(v.domain) == 0 for v in self.variables.values())
