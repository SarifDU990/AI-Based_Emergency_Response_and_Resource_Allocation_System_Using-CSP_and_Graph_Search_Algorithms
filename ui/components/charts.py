"""Theme-aware Plotly chart components backed strictly by live backend metrics."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_theme_layout(fig: go.Figure, theme_mode: str, title: str, *, height: int = 330) -> go.Figure:
    is_dark = theme_mode == "dark"
    font_color = "#e2e8f0" if is_dark else "#0f172a"
    grid_color = "rgba(148, 163, 184, 0.15)" if is_dark else "rgba(15, 23, 42, 0.08)"
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=font_color)),
        template="plotly_dark" if is_dark else "plotly_white",
        font=dict(color=font_color, family="Inter, Segoe UI, sans-serif", size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=24, r=18, t=46, b=36),
        height=height,
        legend=dict(orientation="h", yanchor="bottom", y=-0.26, xanchor="center", x=0.5),
    )
    fig.update_xaxes(gridcolor=grid_color, tickangle=-15)
    fig.update_yaxes(gridcolor=grid_color)
    return fig


def bar_chart(
    df: pd.DataFrame,
    x: str,
    y: str,
    title: str,
    *,
    theme_mode: str = "dark",
    color: str | None = None,
    color_discrete_map: dict[str, str] | None = None,
    barmode: str = "group",
    height: int = 330,
) -> go.Figure:
    fig = px.bar(
        df,
        x=x,
        y=y,
        color=color,
        color_discrete_map=color_discrete_map or {},
        text_auto=".3s" if df[y].dtype.kind in ("f", "i") else True,
        barmode=barmode,
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    return _apply_theme_layout(fig, theme_mode, title, height=height)


def line_chart(
    df: pd.DataFrame,
    x: str,
    y_cols: list[str],
    title: str,
    *,
    theme_mode: str = "dark",
    color_discrete_map: dict[str, str] | None = None,
    height: int = 330,
) -> go.Figure:
    fig = px.line(
        df,
        x=x,
        y=y_cols,
        markers=True,
        color_discrete_map=color_discrete_map or {},
    )
    return _apply_theme_layout(fig, theme_mode, title, height=height)


def donut_chart(
    df: pd.DataFrame,
    names: str,
    values: str,
    title: str,
    *,
    theme_mode: str = "dark",
    color_discrete_map: dict[str, str] | None = None,
    height: int = 330,
) -> go.Figure:
    fig = px.pie(
        df,
        names=names,
        values=values,
        hole=0.52,
        color=names,
        color_discrete_map=color_discrete_map or {},
    )
    fig.update_traces(textinfo="percent+value")
    return _apply_theme_layout(fig, theme_mode, title, height=height)
