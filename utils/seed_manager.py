"""Deterministic, isolated random seed management for reproducible AI experiments."""

import hashlib
import random

import numpy as np

from utils.exceptions import ValidationError


class SeedManager:
    """Provides isolated stdlib and NumPy RNG streams derived from a base seed.

    Avoids mutating Python's global `random` or `np.random` state so that
    experiments remain reproducible regardless of execution order.
    """

    def __init__(self, base_seed: int = 42) -> None:
        if base_seed < 0:
            raise ValidationError(f"base_seed must be non-negative, got {base_seed}.")
        self._base_seed = base_seed

    @property
    def base_seed(self) -> int:
        return self._base_seed

    def derive_seed(self, scope: str) -> int:
        """Deterministically derive a 32-bit seed from base_seed and a scope name."""
        if not scope.strip():
            raise ValidationError("scope must be a non-empty string.")
        digest = hashlib.sha256(f"{self._base_seed}:{scope}".encode("utf-8")).digest()
        return int.from_bytes(digest[:4], byteorder="big", signed=False)

    def get_python_rng(self, scope: str = "default") -> random.Random:
        """Return an isolated `random.Random` instance for the given scope."""
        return random.Random(self.derive_seed(scope))

    def get_numpy_rng(self, scope: str = "default") -> np.random.Generator:
        """Return an isolated `numpy.random.Generator` (PCG64) for the given scope."""
        return np.random.Generator(np.random.PCG64(self.derive_seed(scope)))
