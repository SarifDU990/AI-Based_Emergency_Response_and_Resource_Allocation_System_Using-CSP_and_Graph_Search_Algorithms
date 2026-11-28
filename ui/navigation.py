"""Page registry for the 10 planned Streamlit dashboard pages."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PageSpec:
    """Declarative metadata for a dashboard navigation item."""

    key: str
    title: str
    icon: str
    description: str


DASHBOARD_PAGES: tuple[PageSpec, ...] = (
    PageSpec("overview", "Overview Dashboard", "📊", "KPI summary, readiness & assumptions"),
    PageSpec("live_map", "Live Emergency Map", "🗺️", "Interactive Dhaka graph, incidents & routes"),
    PageSpec("emergencies", "Emergency Management", "🚨", "Priority queue & request management"),
    PageSpec("resources", "Resource Management", "🚑", "Vehicles, rescue teams & hospital beds"),
    PageSpec("csp_solver", "CSP Solver", "🧩", "Consistency pruning, search & validation"),
    PageSpec("routing", "Route Optimization", "🧭", "BFS, UCS, Dijkstra & A* comparison"),
    PageSpec("simulation", "Simulation Control Center", "⏱️", "Dynamic events, blockages & failures"),
    PageSpec("comparison", "Algorithm Comparison", "📈", "Side-by-side solver & search metrics"),
    PageSpec("experiments", "Experiment Lab", "🧪", "Multi-seed batch benchmarks (100/150/250)"),
    PageSpec("reports", "Reports and Exports", "📄", "Audit trails & CSV/JSON/Markdown exports"),
)
