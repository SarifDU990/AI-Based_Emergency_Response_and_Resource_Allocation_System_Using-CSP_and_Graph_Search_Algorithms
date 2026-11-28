"""Unit tests for SeedManager, logging, and boundary validators."""

from pathlib import Path
import random

import pytest

from utils.exceptions import ValidationError
from utils.logging_config import get_logger, setup_logging
from utils.seed_manager import SeedManager
from utils.validators import require_non_empty, require_positive


def test_seed_manager_reproducibility_and_isolation() -> None:
    sm_a = SeedManager(base_seed=123)
    sm_b = SeedManager(base_seed=123)

    # Global RNG should not be relied upon or perturbed
    random.seed(999)
    before_global = random.random()

    rng_a = sm_a.get_python_rng("requests")
    rng_b = sm_b.get_python_rng("requests")
    assert [rng_a.randint(1, 1000) for _ in range(5)] == [
        rng_b.randint(1, 1000) for _ in range(5)
    ]

    np_a = sm_a.get_numpy_rng("graph")
    np_b = sm_b.get_numpy_rng("graph")
    assert (np_a.integers(0, 100, size=5) == np_b.integers(0, 100, size=5)).all()

    random.seed(999)
    assert random.random() == before_global


def test_seed_manager_invalid_inputs() -> None:
    with pytest.raises(ValidationError):
        SeedManager(base_seed=-1)

    sm = SeedManager(42)
    with pytest.raises(ValidationError):
        sm.derive_seed("   ")


def test_logging_setup_writes_file(tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "test.log"
    root_logger = setup_logging(level="DEBUG", log_file=log_file)
    child = get_logger("unit_test")
    child.info("Foundation test log entry")

    for handler in root_logger.handlers:
        handler.flush()
        handler.close()
    root_logger.handlers.clear()

    assert log_file.exists()
    assert "Foundation test log entry" in log_file.read_text(encoding="utf-8")


def test_validators() -> None:
    assert require_non_empty("  Dhaka  ", "city") == "Dhaka"
    assert require_positive(5, "count") == 5

    with pytest.raises(ValidationError):
        require_non_empty("   ", "city")
    with pytest.raises(ValidationError):
        require_positive(0, "count")
