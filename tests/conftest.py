"""Shared pytest fixtures for foundation and integration tests."""

from pathlib import Path
import sys

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import AppSettings, load_settings


@pytest.fixture
def project_root() -> Path:
    """Return absolute path to the project root."""
    return PROJECT_ROOT


@pytest.fixture
def default_settings(tmp_path: Path) -> AppSettings:
    """Return isolated AppSettings with temporary log/data root."""
    return load_settings(project_root=PROJECT_ROOT, env_file=tmp_path / ".env.missing")
