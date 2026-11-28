"""Thin Streamlit presentation entry point (zero business logic)."""

from pathlib import Path

from config.settings import AppSettings, load_settings
from ui.navigation import DASHBOARD_PAGES
from utils.logging_config import get_logger, setup_logging


def bootstrap_application(project_root: Path | None = None) -> AppSettings:
    """Initialize configuration and structured logging for the UI shell."""
    settings = load_settings(project_root=project_root)
    setup_logging(
        level=settings.log_level,
        log_file=settings.paths.logs_dir / "app.log",
    )
    get_logger("app").info("Application foundation initialized (env=%s)", settings.app_env)
    return settings


def main() -> None:
    """Render the Streamlit foundation shell and delegate to UI navigation."""
    import streamlit as st

    settings = bootstrap_application()
    st.set_page_config(
        page_title=settings.app_name,
        page_icon="🚑",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    css_path = settings.paths.project_root / "ui" / "styles" / "theme.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

    st.sidebar.title("Dhaka Emergency AI")
    page_titles = [f"{p.icon} {p.title}" for p in DASHBOARD_PAGES]
    selected_label = st.sidebar.radio("Navigation", page_titles)
    selected_page = next(p for p in DASHBOARD_PAGES if f"{p.icon} {p.title}" == selected_label)

    st.title(f"{selected_page.icon} {selected_page.title}")
    st.caption(selected_page.description)
    st.info(settings.assumptions.synthetic_data_disclaimer)
    st.warning(
        "Phase 1 Foundation Active: AI algorithms (CSP & Graph Search) and interactive "
        "module pages will be connected in subsequent phases."
    )


if __name__ == "__main__":
    main()
