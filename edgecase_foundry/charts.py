"""Plotly figures for the dashboard. Every function takes ``dark`` so charts follow the app theme.

Risk always uses the fixed status palette and is labelled in text (legend, axis or hover),
so meaning never depends on colour alone.
"""

from __future__ import annotations

from collections import Counter

import pandas as pd
import plotly.graph_objects as go

from . import risk as rubric
from .dataframe import RISK_LABELS
from .models import Category
from .theme import RISK_COLORS

_PALETTES = {
    False: dict(ink="#0f172a", ink2="#5b6472", grid="#eceff3", axis="#d0d5dd", surface="#ffffff",
                hover="#ffffff", empty="#f2f4f7", primary="#2563eb", sep="#ffffff"),
    True: dict(ink="#e6ebf5", ink2="#9aa6bd", grid="#223049", axis="#2e3d5c", surface="#111a2e",
               hover="#18233b", empty="#1a2540", primary="#5b8def", sep="#111a2e"),
}
STATUS_COLORS = {
    "New": "#98a2b3", "Reviewed": "#2e90fa", "Approved": "#7a5af8", "Rejected": "#667085",
    "Executed - Pass": "#12b76a", "Executed - Fail": "#f04438",
}
STATUS_ORDER = list(STATUS_COLORS)


def palette(dark: bool) -> dict:
    return _PALETTES[bool(dark)]


def _layout(fig: go.Figure, title: str, height: int, dark: bool, legend: bool = True) -> go.Figure:
    p = palette(dark)
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color=p["ink"]), x=0, xanchor="left") if title else None,
        font=dict(family="Inter, Segoe UI, Helvetica, Arial, sans-serif", color=p["ink"], size=13),
        height=height, margin=dict(l=10, r=20, t=50 if title else 10, b=10),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor=p["hover"], bordercolor=p["axis"], font=dict(color=p["ink"])),
        legend=dict(orientation="h", y=-0.12, yanchor="top", x=0, title=None, font=dict(color=p["ink2"])),
        showlegend=legend, bargap=0.35,
    )
    fig.update_xaxes(automargin=True, gridcolor=p["grid"], zeroline=False, linecolor=p["axis"], tickfont=dict(color=p["ink2"]),
                     title_font=dict(color=p["ink2"]))
    fig.update_yaxes(automargin=True, gridcolor="rgba(0,0,0,0)", zeroline=False, linecolor=p["axis"], tickfont=dict(color=p["ink2"]),
                     title_font=dict(color=p["ink2"]))
    return fig


# --------------------------------------------------------------------------- #
# Overview
# --------------------------------------------------------------------------- #


def risk_gauge(index: int, label: str, dark: bool = False) -> go.Figure:
    """Overall risk index 0-100 with banded background."""
    p = palette(dark)
    bands = [(0, 20, RISK_COLORS["Low"]), (20, 40, RISK_COLORS["Medium"]),
             (40, 60, RISK_COLORS["High"]), (60, 100, RISK_COLORS["Critical"])]
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=index,
        number=dict(suffix="", font=dict(size=44, color=p["ink"])),
        title=dict(text=f"<span style='font-size:13px;color:{p['ink2']}'>Risk index · {label}</span>"),
        gauge=dict(
            axis=dict(range=[0, 100], tickwidth=1, tickcolor=p["axis"], tickfont=dict(color=p["ink2"], size=11),
                      tickvals=[0, 20, 40, 60, 100]),
            bar=dict(color="rgba(0,0,0,0)", thickness=0),
            bgcolor="rgba(0,0,0,0)", borderwidth=0,
            steps=[dict(range=[a, b], color=c, thickness=0.55) for a, b, c in bands],
            threshold=dict(line=dict(color=p["ink"], width=3), thickness=0.8, value=index),
        ),
    ))
    fig.update_layout(height=230, margin=dict(l=24, r=24, t=40, b=0), paper_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Inter, sans-serif", color=p["ink"]))
    return fig


def risk_donut(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    p = palette(dark)
    counts = df["risk_level"].value_counts().reindex(RISK_LABELS, fill_value=0)
    counts = counts[counts > 0]
    fig = go.Figure(go.Pie(
        labels=counts.index.tolist(), values=counts.values.tolist(), hole=0.62, sort=False, direction="clockwise",
        marker=dict(colors=[RISK_COLORS[r] for r in counts.index], line=dict(color=p["sep"], width=3)),
        textinfo="value", textfont=dict(size=13), insidetextorientation="horizontal",
        hovertemplate="<b>%{label}</b><br>%{value} case(s) · %{percent}<extra></extra>",
    ))
    fig.add_annotation(text=f"<b style='font-size:26px'>{int(counts.sum())}</b><br>"
                            f"<span style='font-size:12px;color:{p['ink2']}'>cases</span>",
                       showarrow=False, font=dict(color=p["ink"]))
    fig = _layout(fig, "Risk mix", 300, dark)
    fig.update_layout(legend=dict(orientation="h", y=-0.05, yanchor="top", x=0.5, xanchor="center"))
    return fig


def risk_distribution(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    p = palette(dark)
    counts = df["risk_level"].value_counts().reindex(RISK_LABELS, fill_value=0)
    fig = go.Figure(go.Bar(
        y=counts.index.tolist()[::-1], x=counts.values.tolist()[::-1], orientation="h",
        marker=dict(color=[RISK_COLORS[r] for r in counts.index[::-1]], line=dict(color=p["sep"], width=2),
                    cornerradius=4),
        text=counts.values.tolist()[::-1], textposition="outside", textfont=dict(color=p["ink"]),
        hovertemplate="<b>%{y}</b><br>%{x} test case(s)<extra></extra>", cliponaxis=False,
    ))
    fig.update_xaxes(title=None, dtick=1 if counts.max() <= 10 else None, rangemode="tozero")
    return _layout(fig, "Test cases by risk level", 280, dark, legend=False)


def category_by_risk(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    p = palette(dark)
    order = df.groupby("category").size().sort_values().index.tolist()
    fig = go.Figure()
    for level in reversed(RISK_LABELS):  # Low first so Critical sits at the bar end
        sub = df[df["risk_level"] == level].groupby("category").size().reindex(order, fill_value=0)
        if sub.sum() == 0:
            continue
        fig.add_bar(
            y=order, x=sub.values, name=level, orientation="h",
            marker=dict(color=RISK_COLORS[level], line=dict(color=p["sep"], width=2)),
            hovertemplate="<b>%{y}</b><br>" + level + ": %{x}<extra></extra>",
        )
    fig.update_layout(barmode="stack", legend=dict(traceorder="reversed"))
    fig.update_xaxes(title=None, dtick=1)
    return _layout(fig, "Categories, split by risk", max(280, 42 * len(order) + 90), dark)


def risk_matrix(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    p = palette(dark)
    grid = pd.crosstab(df["impact"], df["likelihood"]).reindex(index=range(1, 6), columns=range(1, 6), fill_value=0)
    text = [[str(v) if v else "" for v in row] for row in grid.values]
    scale = ([[0, "#121c33"], [0.001, "#1d3a73"], [0.5, "#2f64c9"], [1, "#6ea2ff"]] if dark else
             [[0, "#f5f9fe"], [0.001, "#cfe2f9"], [0.5, "#6fa8eb"], [1, "#1a5fb4"]])
    fig = go.Figure(go.Heatmap(
        z=grid.values, x=[str(c) for c in grid.columns], y=[str(i) for i in grid.index], colorscale=scale,
        text=text, texttemplate="%{text}", textfont=dict(size=14), xgap=3, ygap=3, showscale=False,
        hovertemplate="Likelihood %{x} · Impact %{y}<br>%{z} test case(s)<extra></extra>",
    ))
    fig.update_xaxes(title="Likelihood →", gridcolor="rgba(0,0,0,0)")
    fig.update_yaxes(title="Impact →")
    return _layout(fig, "Risk matrix (likelihood × impact)", 320, dark, legend=False)


def risk_bubbles(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    """Likelihood × impact scatter; bubble size = number of cases at that point, hover lists them."""
    p = palette(dark)
    fig = go.Figure()
    for level in reversed(RISK_LABELS):
        sub = df[df["risk_level"] == level]
        if sub.empty:
            continue
        groups = sub.groupby(["likelihood", "impact"])
        xs, ys, sizes, hover = [], [], [], []
        for (lk, im), g in groups:
            xs.append(lk)
            ys.append(im)
            sizes.append(len(g))
            hover.append("<br>".join(f"{r.id} · {r.title[:60]}" for r in g.itertuples()))
        fig.add_scatter(
            x=xs, y=ys, mode="markers", name=level, customdata=hover,
            marker=dict(size=[16 + 10 * s for s in sizes], color=RISK_COLORS[level], opacity=0.85,
                        line=dict(color=p["sep"], width=2)),
            hovertemplate=f"<b>{level}</b> · L%{{x}} × I%{{y}}<br>%{{customdata}}<extra></extra>",
        )
    fig.update_xaxes(title=None, range=[0.5, 5.5], dtick=1, gridcolor=p["grid"])
    fig.update_yaxes(title="Impact →", range=[0.5, 5.5], dtick=1, gridcolor=p["grid"])
    return _layout(fig, "Where each case sits (likelihood → / impact ↑)", 340, dark)


def category_radar(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    """Cases per category across all 12 categories, so gaps show up as dents."""
    p = palette(dark)
    cats = [c.value for c in Category]
    counts = df["category"].value_counts().reindex(cats, fill_value=0)
    short = [c.replace(" & ", " &<br>").replace("Unexpected User Action", "Unexpected<br>action")
             .replace("Duplicate Submission", "Duplicate") for c in cats]
    fig = go.Figure(go.Scatterpolar(
        r=counts.values.tolist() + [counts.values[0]], theta=short + [short[0]], fill="toself",
        line=dict(color=p["primary"], width=2), fillcolor="rgba(37,99,235,.18)" if not dark else "rgba(91,141,239,.25)",
        marker=dict(size=6, color=p["primary"]),
        customdata=cats + [cats[0]], hovertemplate="<b>%{customdata}</b><br>%{r} case(s)<extra></extra>",
    ))
    fig.update_layout(polar=dict(
        bgcolor="rgba(0,0,0,0)",
        radialaxis=dict(visible=True, gridcolor=p["grid"], linecolor=p["axis"], tickfont=dict(color=p["ink2"], size=10),
                        dtick=1 if counts.max() <= 6 else None, rangemode="tozero"),
        angularaxis=dict(gridcolor=p["grid"], linecolor=p["axis"], tickfont=dict(color=p["ink2"], size=11)),
    ))
    fig = _layout(fig, "Category coverage", 380, dark, legend=False)
    fig.update_layout(margin=dict(l=60, r=60, t=50, b=30))
    return fig


def sunburst(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    """Category -> risk level drill-down. Click a category to zoom in."""
    p = palette(dark)
    ids, labels, parents, values, colors = [], [], [], [], []
    cat_counts = df.groupby("category").size().sort_values(ascending=False)
    for cat, n in cat_counts.items():
        ids.append(cat)
        labels.append(cat)
        parents.append("")
        values.append(int(n))
        colors.append(p["empty"])
        for level in RISK_LABELS:
            k = int(((df["category"] == cat) & (df["risk_level"] == level)).sum())
            if k:
                ids.append(f"{cat}/{level}")
                labels.append(level)
                parents.append(cat)
                values.append(k)
                colors.append(RISK_COLORS[level])
    fig = go.Figure(go.Sunburst(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="total",
        marker=dict(colors=colors, line=dict(color=p["sep"], width=2)),
        insidetextorientation="radial", textfont=dict(color=p["ink"], size=12),
        hovertemplate="<b>%{label}</b><br>%{value} case(s)<extra></extra>",
    ))
    fig = _layout(fig, "Category → risk (click to zoom)", 380, dark, legend=False)
    fig.update_layout(margin=dict(l=0, r=0, t=50, b=0))
    return fig


def status_progress(df: pd.DataFrame, dark: bool = False) -> go.Figure:
    """One stacked bar showing review/execution status across the plan."""
    p = palette(dark)
    counts = Counter(df["status"])
    fig = go.Figure()
    for s in STATUS_ORDER:
        n = counts.get(s, 0)
        if not n:
            continue
        fig.add_bar(y=["Plan"], x=[n], name=s, orientation="h",
                    marker=dict(color=STATUS_COLORS[s], line=dict(color=p["sep"], width=2)),
                    hovertemplate=f"<b>{s}</b><br>%{{x}} case(s)<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.1)
    fig.update_yaxes(visible=False)
    fig.update_xaxes(dtick=1 if len(df) <= 12 else None, range=[0, len(df)])
    fig = _layout(fig, "Review progress", 190, dark)
    fig.update_layout(margin=dict(l=10, r=20, t=50, b=10), legend=dict(y=-0.45))
    return fig


# --------------------------------------------------------------------------- #
# History & guide
# --------------------------------------------------------------------------- #


def history_trend(rows: list[dict], dark: bool = False) -> go.Figure:
    p = palette(dark)
    x = [f"#{r['id']} {r['system_name'][:18]}" for r in rows]
    fig = go.Figure()
    for level in reversed(RISK_LABELS):
        fig.add_bar(x=x, y=[r[level] for r in rows], name=level,
                    marker=dict(color=RISK_COLORS[level], line=dict(color=p["sep"], width=1.5)),
                    hovertemplate="<b>%{x}</b><br>" + level + ": %{y}<extra></extra>")
    fig.update_layout(barmode="stack", legend=dict(traceorder="reversed"))
    fig.update_yaxes(gridcolor=p["grid"], title="Test cases")
    fig.update_xaxes(gridcolor="rgba(0,0,0,0)", tickangle=-20)
    return _layout(fig, "Risk mix per test plan", 360, dark)


def history_avg(rows: list[dict], dark: bool = False) -> go.Figure:
    p = palette(dark)
    x = [f"#{r['id']}" for r in rows]
    fig = go.Figure(go.Scatter(
        x=x, y=[r["avg_score"] for r in rows], mode="lines+markers", line=dict(color=p["primary"], width=2, shape="spline"),
        marker=dict(size=8, color=p["primary"], line=dict(color=p["sep"], width=2)),
        fill="tozeroy", fillcolor="rgba(37,99,235,.10)" if not dark else "rgba(91,141,239,.16)",
        customdata=[r["system_name"] for r in rows],
        hovertemplate="<b>%{customdata}</b><br>Average risk score %{y}/25<extra></extra>",
    ))
    fig.update_yaxes(range=[0, 25], gridcolor=p["grid"], title="Avg score")
    fig.update_xaxes(gridcolor="rgba(0,0,0,0)")
    return _layout(fig, "Average risk score per plan", 300, dark, legend=False)


def rubric_heatmap(dark: bool = False) -> go.Figure:
    """5×5 grid of the rubric: score in each cell, coloured by the level it maps to."""
    p = palette(dark)
    levels = [[rubric.classify(lk, im).value for lk in range(1, 6)] for im in range(1, 6)]
    code = {"Low": 0, "Medium": 1, "High": 2, "Critical": 3}
    z = [[code[v] for v in row] for row in levels]
    text = [[f"{lk * im}<br><span style='font-size:10px'>{levels[im - 1][lk - 1]}</span>" for lk in range(1, 6)]
            for im in range(1, 6)]
    scale = [[0, RISK_COLORS["Low"]], [0.25, RISK_COLORS["Low"]], [0.25, RISK_COLORS["Medium"]],
             [0.5, RISK_COLORS["Medium"]], [0.5, RISK_COLORS["High"]], [0.75, RISK_COLORS["High"]],
             [0.75, RISK_COLORS["Critical"]], [1, RISK_COLORS["Critical"]]]
    fig = go.Figure(go.Heatmap(
        z=z, x=[str(i) for i in range(1, 6)], y=[str(i) for i in range(1, 6)], zmin=-0.5, zmax=3.5,
        colorscale=scale, showscale=False, text=text, texttemplate="%{text}", xgap=3, ygap=3,
        textfont=dict(color="#0b0b0b", size=17), customdata=levels,
        hovertemplate="Likelihood %{x} × Impact %{y}<br><b>%{customdata}</b><extra></extra>",
    ))
    fig.update_xaxes(title="Likelihood →", gridcolor="rgba(0,0,0,0)")
    fig.update_yaxes(title="Impact →")
    return _layout(fig, "Risk rubric: score and level for every combination", 400, dark, legend=False)
