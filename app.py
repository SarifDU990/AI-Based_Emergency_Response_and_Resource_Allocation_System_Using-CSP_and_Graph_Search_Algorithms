"""Thin Streamlit Command Center shell (delegates all logic to core & ui modules)."""

from pathlib import Path

from config.settings import AppSettings, load_settings
from ui.navigation import DASHBOARD_PAGES
from utils.logging_config import get_logger, setup_logging


def bootstrap_application(project_root: Path | None = None) -> AppSettings:
    """Initialize configuration and structured logging for the application."""
    settings = load_settings(project_root=project_root)
    setup_logging(
        level=settings.log_level,
        log_file=settings.paths.logs_dir / "app.log",
    )
    get_logger("app").info("Command Center initialized (env=%s)", settings.app_env)
    return settings


def main() -> None:
    """Render the Emergency Operations Command Center UI."""
    import streamlit as st

    from ui.components import inject_theme_css
    from ui.pages import PAGE_RENDERERS
    from ui.state import get_dataset, get_simulation, initialize_session_state, load_new_scenario

    settings = bootstrap_application()
    st.set_page_config(
        page_title=settings.app_name,
        page_icon="🚑",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    initialize_session_state(settings)
    inject_theme_css(settings.paths.project_root, st.session_state["theme_mode"])

    with st.sidebar:
        st.markdown("### 🚑 Dhaka Emergency AI")
        st.caption("Operations & Dispatch Command")

        dataset = get_dataset()
        sim = get_simulation()
        st.markdown(
            f"""
            <div class="cc-sidebar-card">
                <div><b>Scenario:</b> {len(dataset.emergencies)} reqs • Seed {st.session_state["scenario_seed"]}</div>
                <div><b>Fleet:</b> {len(dataset.vehicles)} units • <b>Sim:</b> {sim.status.value.upper()} ({sim.sim_time_min:.0f}m)</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        is_dark = st.toggle(
            "Dark Command Theme",
            value=(st.session_state["theme_mode"] == "dark"),
            key="theme_toggle_switch",
        )
        new_theme = "dark" if is_dark else "light"
        if new_theme != st.session_state["theme_mode"]:
            st.session_state["theme_mode"] = new_theme
            st.rerun()

        st.divider()
        page_labels = [f"{p.icon} {p.title}" for p in DASHBOARD_PAGES]
        selected_label = st.radio("Command Navigation", page_labels, label_visibility="collapsed")
        selected_page = next(p for p in DASHBOARD_PAGES if f"{p.icon} {p.title}" == selected_label)

        st.divider()
        with st.expander("Scenario Preset Loader", expanded=False):
            tiers = [100, 150, 250]
            curr_n = st.session_state.get("scenario_request_count", 100)
            curr_idx = tiers.index(curr_n) if curr_n in tiers else 0
            preset_n = st.selectbox("Request Tier", options=tiers, index=curr_idx)
            preset_seed = st.number_input("Seed", 0, 99999, int(st.session_state["scenario_seed"]))
            if st.button("Load Scenario", use_container_width=True):
                load_new_scenario(
                    request_count=int(preset_n),
                    ambulance_count=settings.assumptions.ambulance_count,
                    fire_brigade_count=settings.assumptions.fire_brigade_count,
                    rescue_vehicle_count=settings.assumptions.rescue_vehicle_count,
                    deadline_minutes=settings.assumptions.default_deadline_minutes,
                    seed=int(preset_seed),
                )
                st.rerun()

    renderer = PAGE_RENDERERS[selected_page.key]
    renderer()


if __name__ == "__main__":
    main()
