"""Reusable UI cards, headers, badges, empty states, and theme injection."""

from html import escape
from pathlib import Path
from typing import Literal

import streamlit as st

ToneType = Literal["blue", "red", "orange", "yellow", "green", "slate"]


def inject_theme_css(project_root: Path, theme_mode: str) -> None:
    """Load base CSS + dark/light theme variables cleanly from separate files."""
    styles_dir = project_root / "ui" / "styles"
    base_css = (styles_dir / "base.css").read_text(encoding="utf-8")
    theme_file = "dark.css" if theme_mode == "dark" else "light.css"
    theme_css = (styles_dir / theme_file).read_text(encoding="utf-8")
    st.markdown(f"<style>{theme_css}\n{base_css}</style>", unsafe_allow_html=True)


def render_page_header(
    title: str,
    subtitle: str,
    *,
    badge_text: str = "SYNTHETIC MODEL",
    badge_tone: ToneType = "blue",
) -> None:
    """Render a consistent Command Center header banner."""
    st.markdown(
        f"""
        <div class="cc-header">
            <div>
                <h1 class="cc-header-title">{escape(title)}</h1>
                <p class="cc-header-sub">{escape(subtitle)}</p>
            </div>
            <div>
                <span class="cc-pill tone-{badge_tone}">{escape(badge_text)}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer(text: str) -> None:
    """Render clear synthetic-data disclaimer banner."""
    st.markdown(f'<div class="cc-disclaimer">{escape(text)}</div>', unsafe_allow_html=True)


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    *,
    tone: ToneType = "blue",
) -> None:
    """Render a styled metric card with semantic top border."""
    st.markdown(
        f"""
        <div class="cc-kpi-card tone-{tone}">
            <div class="cc-kpi-label">{escape(label)}</div>
            <div class="cc-kpi-value">{escape(value)}</div>
            <div class="cc-kpi-sub">{escape(subtext)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, message: str) -> None:
    """Render a styled empty state container."""
    st.markdown(
        f"""
        <div class="cc-empty">
            <h4 style="margin:0 0 0.4rem 0;">{escape(title)}</h4>
            <p style="margin:0;font-size:0.9rem;">{escape(message)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
