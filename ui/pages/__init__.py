"""Registry mapping the 10 navigation keys to live page renderers."""

from typing import Callable

from ui.pages import (
    p01_overview,
    p02_live_map,
    p03_emergencies,
    p04_resources,
    p05_csp_solver,
    p06_route_optimization,
    p07_simulation,
    p08_comparison,
    p09_experiment_lab,
    p10_reports,
)

PAGE_RENDERERS: dict[str, Callable[[], None]] = {
    "overview": p01_overview.render,
    "live_map": p02_live_map.render,
    "emergencies": p03_emergencies.render,
    "resources": p04_resources.render,
    "csp_solver": p05_csp_solver.render,
    "routing": p06_route_optimization.render,
    "simulation": p07_simulation.render,
    "comparison": p08_comparison.render,
    "experiments": p09_experiment_lab.render,
    "reports": p10_reports.render,
}
