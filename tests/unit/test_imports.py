"""Verification tests for foundation package imports and thin app bootstrap."""

import importlib
from pathlib import Path

from app import bootstrap_application
from ui.navigation import DASHBOARD_PAGES


def test_all_core_packages_importable() -> None:
    packages = [
        "config",
        "core",
        "core.models",
        "core.data",
        "core.graph",
        "core.csp",
        "core.allocation",
        "core.simulation",
        "core.evaluation",
        "ui",
        "ui.navigation",
        "ui.pages",
        "ui.components",
        "utils",
    ]
    for pkg in packages:
        module = importlib.import_module(pkg)
        assert module is not None


def test_dashboard_navigation_matches_ten_planned_pages() -> None:
    assert len(DASHBOARD_PAGES) == 10
    keys = [page.key for page in DASHBOARD_PAGES]
    assert len(set(keys)) == 10


def test_app_bootstrap_initializes_settings_and_logging(project_root: Path) -> None:
    settings = bootstrap_application(project_root=project_root)
    assert settings.paths.project_root == project_root.resolve()
    assert settings.assumptions.total_vehicles == 30
