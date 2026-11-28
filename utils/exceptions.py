"""Domain-specific exception hierarchy for clean error handling across layers."""


class EmergencySystemError(Exception):
    """Base exception for all errors in the Dhaka Emergency Response System."""


class ConfigurationError(EmergencySystemError):
    """Raised when configuration values or environment overrides are invalid."""


class ValidationError(EmergencySystemError):
    """Raised when a domain entity or constraint input fails validation."""


class GraphSearchError(EmergencySystemError):
    """Raised on invalid graph queries (missing node, negative weight, etc.)."""


class ConsistencyError(EmergencySystemError):
    """Raised when CSP consistency propagation encounters an invalid formulation."""


class InfeasibleAllocationError(EmergencySystemError):
    """Raised when hard constraints make a valid allocation impossible."""

    def __init__(self, message: str, diagnostics: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.diagnostics: dict[str, object] = diagnostics or {}


class AllocationError(EmergencySystemError):
    """Raised on resource or hospital allocation failures."""


class SimulationError(EmergencySystemError):
    """Raised when simulation state transitions encounter invalid events."""
