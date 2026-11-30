"""Comprehensive UI & functional audit tests across all 10 Streamlit pages."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.data import ScenarioGenerator
from core.graph import DhakaRoadGraph, astar
from ui.components import create_command_center_map
from ui.navigation import DASHBOARD_PAGES
from utils.seed_manager import SeedManager

APP_PATH = str(Path(__file__).resolve().parents[2] / "app.py")


def test_all_ten_pages_render_without_exception_and_theme_toggles() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()
    assert not at.exception

    # Theme toggle Dark -> Light -> Dark
    toggle = next(t for t in at.toggle if t.key == "theme_toggle_switch")
    toggle.set_value(False).run()
    assert not at.exception
    assert at.session_state["theme_mode"] == "light"

    toggle = next(t for t in at.toggle if t.key == "theme_toggle_switch")
    toggle.set_value(True).run()
    assert not at.exception
    assert at.session_state["theme_mode"] == "dark"

    # Visit all 10 pages
    for page in DASHBOARD_PAGES:
        label = f"{page.icon} {page.title}"
        at.sidebar.radio[0].set_value(label).run()
        assert not at.exception, f"Page {page.key} raised exception: {at.exception}"


def test_emergency_resource_map_filters_and_preset_loader() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30)
    at.run()

    # 1. Test Sidebar Scenario Preset Loader (switch to 150 requests)
    at.sidebar.selectbox[0].set_value(150).run()
    load_btn = next(b for b in at.sidebar.button if "Load Scenario" in b.label)
    load_btn.click().run()
    assert not at.exception
    assert len(at.session_state["dataset"].emergencies) == 150

    # 2. Live Emergency Map filters (Page 2)
    p2 = DASHBOARD_PAGES[1]
    at.sidebar.radio[0].set_value(f"{p2.icon} {p2.title}").run()
    assert not at.exception
    at.multiselect[0].set_value(["critical", "high"]).run()
    assert not at.exception

    # 3. Emergency Management: Search, Add, Cancel with confirmation (Page 3)
    p3 = DASHBOARD_PAGES[2]
    at.sidebar.radio[0].set_value(f"{p3.icon} {p3.title}").run()
    at.text_input[0].set_value("EMG_0001").run()
    assert not at.exception

    add_btn = next(b for b in at.button if "Add Emergency Request" in b.label)
    add_btn.click().run()
    assert not at.exception
    assert len(at.session_state["dataset"].emergencies) == 151

    # Cancel button -> confirmation -> Confirm Cancel
    cancel_btn = next(b for b in at.button if "Cancel Selected Emergency" in b.label)
    cancel_btn.click().run()
    assert not at.exception
    confirm_cancel = next(b for b in at.button if "Confirm Cancel" in b.label)
    confirm_cancel.click().run()
    assert not at.exception

    # 4. Resource Management: Vehicle filter, Breakdown & Restore (Page 4)
    p4 = DASHBOARD_PAGES[3]
    at.sidebar.radio[0].set_value(f"{p4.icon} {p4.title}").run()
    fail_btn = next(b for b in at.button if "Simulate Breakdown" in b.label)
    fail_btn.click().run()
    assert not at.exception
    assert at.session_state["dataset"].vehicles[0].status.value == "failed"

    avail_btn = next(b for b in at.button if "Mark Available" in b.label)
    avail_btn.click().run()
    assert not at.exception
    assert at.session_state["dataset"].vehicles[0].status.value == "available"


def test_interactive_solvers_routing_simulation_experiment_and_exports() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=45)
    at.run()

    # 1. CSP Solver Page (Page 5)
    p5 = DASHBOARD_PAGES[4]
    at.sidebar.radio[0].set_value(f"{p5.icon} {p5.title}").run()
    solve_btn = next(b for b in at.button if "Run CSP Solver" in b.label)
    solve_btn.click().run()
    assert not at.exception
    assert at.session_state["last_allocation_outcome"] is not None

    # 2. Route Optimization Page (Page 6)
    p6 = DASHBOARD_PAGES[5]
    at.sidebar.radio[0].set_value(f"{p6.icon} {p6.title}").run()
    cmp_btn = next(b for b in at.button if "Compare All 4" in b.label)
    cmp_btn.click().run()
    assert not at.exception
    assert len(at.session_state["last_route_comparisons"]) == 4

    # 3. Simulation Control Center (Page 7): Start, Pause, Resume, Step, Block, Reset
    p7 = DASHBOARD_PAGES[6]
    at.sidebar.radio[0].set_value(f"{p7.icon} {p7.title}").run()
    next(b for b in at.button if "Start" in b.label).click().run()
    assert not at.exception
    next(b for b in at.button if "Pause" in b.label).click().run()
    assert at.session_state["simulation_engine"].status.value == "paused"
    next(b for b in at.button if "Resume" in b.label).click().run()
    assert at.session_state["simulation_engine"].status.value == "running"
    next(b for b in at.button if "Step" in b.label).click().run()
    assert at.session_state["simulation_engine"].sim_time_min > 0.0
    next(b for b in at.button if "Block Selected Road" in b.label).click().run()
    assert len(at.session_state["simulation_engine"].graph.blocked_edges()) >= 1
    next(b for b in at.button if "Reset" in b.label).click().run()
    next(b for b in at.button if "Confirm Reset" in b.label).click().run()
    assert at.session_state["simulation_engine"].sim_time_min == 0.0

    # 4. Algorithm Comparison (Page 8)
    p8 = DASHBOARD_PAGES[7]
    at.sidebar.radio[0].set_value(f"{p8.icon} {p8.title}").run()
    next(b for b in at.button if "Run Standardized Algorithm Comparison" in b.label).click().run()
    assert not at.exception
    assert len(at.session_state["last_csp_comparison"]) == 6
    assert len(at.session_state["last_graph_comparison"]) == 4

    # 5. Experiment Lab (Page 9)
    p9 = DASHBOARD_PAGES[8]
    at.sidebar.radio[0].set_value(f"{p9.icon} {p9.title}").run()
    next(b for b in at.button if "Execute Reproducible Experiment" in b.label).click().run()
    assert not at.exception
    assert at.session_state["last_experiment_report"] is not None

    # 6. Reports & Exports (Page 10)
    p10 = DASHBOARD_PAGES[9]
    at.sidebar.radio[0].set_value(f"{p10.icon} {p10.title}").run()
    assert not at.exception


def test_command_center_map_markers_and_routes() -> None:
    ds = ScenarioGenerator(SeedManager(42)).generate_scenario(request_count=25)
    graph = DhakaRoadGraph.from_dataset(ds)
    graph.block_road(ds.edges[0].u, ds.edges[0].v, reason="Audit blockage")
    route = astar(graph, "N_UTTARA", "N_MOTIJHEEL", metric="time")

    fmap = create_command_center_map(
        graph,
        emergencies=ds.emergencies,
        vehicles=ds.vehicles,
        hospitals=ds.hospitals,
        stations=ds.stations,
        highlighted_routes=[route],
    )
    html = fmap.get_root().render()
    assert "EMG_0001" in html
    assert "VEH_AMB_001" in html
    assert "HOSP_DMCH" in html
    assert "BLOCKED:" in html

    from ui.components.maps import _path_polyline_coords

    open_route = astar(graph, "N_MOHAKHALI", "N_SHAHBAGH", metric="time")
    assert open_route.found
    road_pts = _path_polyline_coords(graph, open_route.path)
    assert len(road_pts) > len(open_route.path) * 5
