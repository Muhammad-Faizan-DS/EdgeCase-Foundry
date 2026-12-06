"""Plotly figures for the dashboard."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from .dataframe import RISK_LABELS
from .theme import AXIS, GRID, INK, INK_SECONDARY, RISK_COLORS

_FONT = dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", color=INK, size=13)


def _layout(fig: go.Figure, title: str, height: int) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=INK), x=0, xanchor="left"),
        font=_FONT, height=height, margin=dict(l=10, r=20, t=50, b=10),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor="white", font=dict(color=INK)),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None, font=dict(color=INK_SECONDARY)),
        bargap=0.35,
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False, linecolor=AXIS, tickfont=dict(color=INK_SECONDARY))
    fig.update_yaxes(gridcolor="rgba(0,0,0,0)", linecolor=AXIS, tickfont=dict(color=INK_SECONDARY))
    return fig


def risk_distribution(df: pd.DataFrame) -> go.Figure:
    counts = df["risk_level"].value_counts().reindex(RISK_LABELS, fill_value=0)
    fig = go.Figure(
        go.Bar(
            y=counts.index.tolist()[::-1], x=counts.values.tolist()[::-1], orientation="h",
            marker=dict(color=[RISK_COLORS[r] for r in counts.index[::-1]], line=dict(color="white", width=2),
                        cornerradius=4),
            text=counts.values.tolist()[::-1], textposition="outside", textfont=dict(color=INK),
            hovertemplate="<b>%{y}</b><br>%{x} test case(s)<extra></extra>", cliponaxis=False,
        )
    )
    fig.update_xaxes(title=None, dtick=1 if counts.max() <= 10 else None, rangemode="tozero")
    return _layout(fig, "Test cases by risk level", 280)


def category_by_risk(df: pd.DataFrame) -> go.Figure:
    order = df.groupby("category").size().sort_values().index.tolist()
    fig = go.Figure()
    for level in reversed(RISK_LABELS):  # Low first so Critical sits at the bar end
        sub = df[df["risk_level"] == level].groupby("category").size().reindex(order, fill_value=0)
        if sub.sum() == 0:
            continue
        fig.add_bar(
            y=order, x=sub.values, name=level, orientation="h",
            marker=dict(color=RISK_COLORS[level], line=dict(color="white", width=2)),
            hovertemplate="<b>%{y}</b><br>" + level + ": %{x}<extra></extra>",
        )
    fig.update_layout(barmode="stack", legend=dict(traceorder="reversed"))
    fig.update_xaxes(title=None, dtick=1)
    return _layout(fig, "Categories, split by risk", max(280, 42 * len(order) + 90))


def risk_matrix(df: pd.DataFrame) -> go.Figure:
    grid = pd.crosstab(df["impact"], df["likelihood"]).reindex(index=range(1, 6), columns=range(1, 6), fill_value=0)
    text = [[str(v) if v else "" for v in row] for row in grid.values]
    fig = go.Figure(
        go.Heatmap(
            z=grid.values, x=[str(c) for c in grid.columns], y=[str(i) for i in grid.index],
            colorscale=[[0, "#f5f9fe"], [0.001, "#cfe2f9"], [0.5, "#6fa8eb"], [1, "#1a5fb4"]],
            text=text, texttemplate="%{text}", textfont=dict(size=14),
            xgap=2, ygap=2, showscale=False,
            hovertemplate="Likelihood %{x} · Impact %{y}<br>%{z} test case(s)<extra></extra>",
        )
    )
    fig.update_xaxes(title="Likelihood →", gridcolor="rgba(0,0,0,0)")
    fig.update_yaxes(title="Impact →")
    return _layout(fig, "Risk matrix (likelihood × impact)", 320)
