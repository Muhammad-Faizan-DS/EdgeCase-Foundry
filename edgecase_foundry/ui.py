"""Presentation layer: global CSS and small HTML components for the Streamlit app.

Every piece of text that can come from a model or a user goes through ``esc`` before it is
placed in HTML, because model output is untrusted.
"""

from __future__ import annotations

import base64
import html
import re

from .models import RISK_ORDER, TestCase

# --------------------------------------------------------------------------- #
# Design tokens (contrast-checked: all text pairs >= 4.5:1)
# --------------------------------------------------------------------------- #

PRIMARY = "#2563eb"
INK = "#0f172a"
MUTED = "#5b6472"
BORDER = "#e4e7ec"
SUBTLE = "#f6f8fb"

RISK_STYLE = {  # dot = chart/status colour, fg/bg = accessible text pill
    "Critical": {"dot": "#dc3c3d", "fg": "#b42318", "bg": "#fef3f2", "border": "#fecdca"},
    "High": {"dot": "#f18a59", "fg": "#c4320a", "bg": "#fff4ed", "border": "#fddcab"},
    "Medium": {"dot": "#fbb315", "fg": "#b54708", "bg": "#fffaeb", "border": "#fedf89"},
    "Low": {"dot": "#0aac23", "fg": "#067647", "bg": "#ecfdf3", "border": "#abefc6"},
}

# One shape per level so risk is never conveyed by colour alone.
_SHAPES = {
    "Critical": '<polygon points="5,1 11,1 15,5 15,11 11,15 5,15 1,11 1,5"/>'
                '<rect x="7" y="3.6" width="2" height="5.6" rx=".6" fill="#fff"/>'
                '<rect x="7" y="10.6" width="2" height="2" rx=".6" fill="#fff"/>',
    "High": '<polygon points="8,1.5 15,14.5 1,14.5"/>',
    "Medium": '<polygon points="8,1 15,8 8,15 1,8"/>',
    "Low": '<circle cx="8" cy="8" r="6.5"/>',
}


def svg_img(svg: str, size: int, alt: str = "", cls: str = "") -> str:
    """Render an SVG as <img> (st.html sanitises inline <svg> away; data-URI images survive)."""
    if "xmlns=" not in svg:
        svg = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
    data = base64.b64encode(svg.encode()).decode()
    role = f'alt="{esc(alt)}"' if alt else 'alt="" aria-hidden="true"'
    klass = f' class="{cls}"' if cls else ""
    return f'<img{klass} src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" {role}>'


def esc(text: object) -> str:
    return html.escape(str(text or ""), quote=True)


def risk_icon(level: str, size: int = 12) -> str:
    color = RISK_STYLE[level]["dot"]
    svg = f'<svg width="{size}" height="{size}" viewBox="0 0 16 16" fill="{color}">{_SHAPES[level]}</svg>'
    return svg_img(svg, size, cls="ecf-shape")


def risk_pill(level: str, score: int | None = None) -> str:
    s = RISK_STYLE[level]
    extra = f'<span class="ecf-pill-score">{score}</span>' if score is not None else ""
    return (f'<span class="ecf-pill" style="color:{s["fg"]};background:{s["bg"]};border-color:{s["border"]}">'
            f'{risk_icon(level)}{level}{extra}</span>')


def chip(text: str, tone: str = "neutral") -> str:
    return f'<span class="ecf-chip ecf-chip-{tone}">{esc(text)}</span>'


# --------------------------------------------------------------------------- #
# Global CSS
# --------------------------------------------------------------------------- #

CSS = f"""
<style>
:root {{
  --ecf-primary: {PRIMARY}; --ecf-ink: {INK}; --ecf-muted: {MUTED};
  --ecf-border: {BORDER}; --ecf-subtle: {SUBTLE};
  --ecf-radius: 14px; --ecf-shadow: 0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.06);
  --ecf-ease: cubic-bezier(.2,.8,.2,1);
}}

/* Layout: readable max width, comfortable gutters that shrink on phones */
.block-container {{ max-width: 1180px; padding-top: 4.25rem; padding-bottom: 4rem; }}
@media (max-width: 640px) {{
  .block-container {{ padding-left: 1rem; padding-right: 1rem; padding-top: 3.75rem; }}
}}
[data-testid="stHeader"] {{ background: rgba(255,255,255,.85); backdrop-filter: blur(6px); }}

/* Typography */
h1, h2, h3, h4 {{ letter-spacing: -0.015em; color: var(--ecf-ink); }}
p, li {{ line-height: 1.6; }}
.ecf-muted {{ color: var(--ecf-muted); }}
.ecf-eyebrow {{ font-size: .75rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase;
  color: var(--ecf-muted); margin: 0 0 .35rem; }}

/* Touch targets & focus */
.stButton button, .stDownloadButton button, [data-testid="stPopover"] button {{
  min-height: 44px; font-weight: 600; transition: transform .15s var(--ecf-ease), box-shadow .15s var(--ecf-ease);
}}
.stButton button:active, .stDownloadButton button:active {{ transform: scale(.98); }}
button:focus-visible, input:focus-visible, textarea:focus-visible, [role="tab"]:focus-visible {{
  outline: 3px solid rgba(37,99,235,.45) !important; outline-offset: 2px;
}}
.stTextArea textarea {{ font-size: 1rem; line-height: 1.55; }}

/* Tabs: larger, scrollable on phones */
.stTabs [data-baseweb="tab-list"] {{ gap: .25rem; overflow-x: auto; scrollbar-width: none; }}
.stTabs [data-baseweb="tab"] {{ min-height: 44px; padding: 0 .9rem; font-weight: 600; }}

/* Bordered containers become cards */
[data-testid="stVerticalBlockBorderWrapper"] {{ border-radius: var(--ecf-radius); }}

/* Hero */
.ecf-hero {{ display:flex; align-items:center; gap:1rem; margin-bottom: .5rem; }}
.ecf-logo {{ flex: 0 0 auto; width: 52px; height: 52px; border-radius: 14px; display:grid; place-items:center;
  background: linear-gradient(135deg, #2563eb 0%, #7c3aed 100%); box-shadow: 0 6px 16px rgba(37,99,235,.28); }}
.ecf-hero h1 {{ font-size: clamp(1.6rem, 3.2vw, 2.3rem); margin: 0; padding: 0; line-height: 1.15; }}
.ecf-hero p {{ margin: .2rem 0 0; color: var(--ecf-muted); font-size: clamp(.95rem, 1.6vw, 1.05rem); }}

/* Stepper */
.ecf-steps {{ display:flex; gap:.5rem; flex-wrap:wrap; margin: .9rem 0 1.2rem; padding:0; }}
.ecf-step {{ display:flex; align-items:center; gap:.5rem; padding:.45rem .8rem .45rem .5rem; border-radius:999px;
  border:1px solid var(--ecf-border); background:#fff; font-size:.875rem; font-weight:600; color:var(--ecf-muted); }}
.ecf-step b {{ display:grid; place-items:center; width:22px; height:22px; border-radius:50%; font-size:.75rem;
  background: var(--ecf-subtle); color: var(--ecf-muted); }}
.ecf-step.done {{ color:#067647; border-color:#abefc6; background:#f6fef9; }}
.ecf-step.done b {{ background:#12b76a; color:#fff; }}
.ecf-step.active {{ color:#1d4ed8; border-color:#b2ccff; background:#eff4ff; }}
.ecf-step.active b {{ background: var(--ecf-primary); color:#fff; }}

/* Pills & chips */
.ecf-pill {{ display:inline-flex; align-items:center; gap:.35rem; padding:.15rem .55rem; border-radius:999px;
  border:1px solid; font-size:.78rem; font-weight:600; white-space:nowrap; line-height:1.5; }}
.ecf-pill-score {{ font-variant-numeric: tabular-nums; opacity:.85; padding-left:.35rem;
  border-left:1px solid currentColor; margin-left:.1rem; }}
.ecf-shape {{ flex:0 0 auto; display:inline-block; vertical-align:-1px; }}
.ecf-chip {{ display:inline-flex; align-items:center; gap:.3rem; padding:.15rem .55rem; border-radius:6px;
  font-size:.78rem; font-weight:500; line-height:1.5; border:1px solid var(--ecf-border); background:#fff;
  color: var(--ecf-ink); white-space:nowrap; }}
.ecf-chip-good {{ color:#067647; background:#ecfdf3; border-color:#abefc6; }}
.ecf-chip-missing {{ color: var(--ecf-muted); background: var(--ecf-subtle); border-style: dashed; }}
.ecf-chip-blue {{ color:#1d4ed8; background:#eff4ff; border-color:#c7d7fe; }}
.ecf-chiprow {{ display:flex; flex-wrap:wrap; gap:.4rem; align-items:center; }}

/* KPI grid: auto-fit = 5 across on desktop, 2-3 on tablets, 2 on phones */
.ecf-kpis {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:.75rem; margin:.25rem 0 1rem; }}
@media (max-width: 480px) {{ .ecf-kpis {{ grid-template-columns: repeat(2, 1fr); }} }}
.ecf-kpi {{ position:relative; padding: .9rem 1rem .85rem; border:1px solid var(--ecf-border); border-radius: var(--ecf-radius);
  background:#fff; box-shadow: var(--ecf-shadow); overflow:hidden; }}
.ecf-kpi::before {{ content:""; position:absolute; inset:0 auto 0 0; width:4px; background: var(--kpi-accent, var(--ecf-primary)); }}
.ecf-kpi-label {{ display:flex; align-items:center; gap:.4rem; font-size:.8rem; font-weight:600; color: var(--ecf-muted); }}
.ecf-kpi-value {{ font-size: 1.9rem; font-weight:700; color: var(--ecf-ink); font-variant-numeric: tabular-nums; line-height:1.2; margin-top:.2rem; }}
.ecf-kpi-sub {{ font-size:.78rem; color: var(--ecf-muted); }}

/* Analysis cards */
.ecf-card {{ border:1px solid var(--ecf-border); border-radius: var(--ecf-radius); background:#fff; padding:1rem 1.1rem;
  box-shadow: var(--ecf-shadow); height:100%; }}
.ecf-card h4 {{ display:flex; align-items:center; gap:.45rem; font-size:.95rem; margin:0 0 .5rem; }}
.ecf-card ul {{ margin:0; padding-left:1.1rem; }}
.ecf-card li {{ margin:.15rem 0; font-size:.92rem; }}

/* Results header */
.ecf-result-head h2 {{ font-size: clamp(1.3rem, 2.6vw, 1.7rem); margin: 0 0 .35rem; }}

/* Test case cards */
.ecf-case-head {{ display:flex; gap:.75rem; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; }}
.ecf-case-title {{ font-weight:650; font-size:1.02rem; color: var(--ecf-ink); line-height:1.4; margin:0; }}
.ecf-case-id {{ font-family: "JetBrains Mono", ui-monospace, monospace; font-size:.78rem; color: var(--ecf-muted);
  margin-right:.4rem; }}
.ecf-case-meta {{ margin-top:.45rem; }}
.ecf-case-scenario {{ margin:.6rem 0 0; color:#344054; font-size:.94rem; }}
.ecf-block {{ border-radius:10px; padding:.7rem .85rem; font-size:.92rem; margin:.35rem 0; border:1px solid; }}
.ecf-block b {{ display:block; font-family: Inter, sans-serif; font-size:.72rem; letter-spacing:.05em; text-transform:uppercase; margin-bottom:.2rem; }}
.ecf-pass {{ background:#f6fef9; border-color:#abefc6; color:#054f31; }}
.ecf-fix {{ background:#eff4ff; border-color:#c7d7fe; color:#1e3a8a; }}
.ecf-input {{ background: var(--ecf-subtle); border-color: var(--ecf-border); color: var(--ecf-ink);
  font-family: "JetBrains Mono", ui-monospace, monospace; font-size:.85rem; word-break: break-word; }}
ol.ecf-steps-list {{ padding-left:1.25rem; margin:.2rem 0; }}
ol.ecf-steps-list li {{ margin:.25rem 0; }}

/* Feature cards (empty state) */
.ecf-features {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:.9rem; margin-top: .5rem; }}
.ecf-feature {{ border:1px solid var(--ecf-border); border-radius: var(--ecf-radius); padding:1.1rem; background:#fff; }}
.ecf-feature .ico {{ width:38px; height:38px; border-radius:10px; display:grid; place-items:center; background:#eff4ff; margin-bottom:.6rem; }}
.ecf-feature h4 {{ margin:0 0 .25rem; font-size:1rem; }}
.ecf-feature p {{ margin:0; color: var(--ecf-muted); font-size:.9rem; }}

/* Sidebar */
[data-testid="stSidebar"] .ecf-status {{ display:flex; align-items:center; gap:.5rem; font-size:.85rem; font-weight:600;
  padding:.5rem .7rem; border-radius:10px; border:1px solid; margin:.25rem 0 .5rem; }}
.ecf-status.ok {{ color:#067647; background:#ecfdf3; border-color:#abefc6; }}
.ecf-status.warn {{ color:#b54708; background:#fffaeb; border-color:#fedf89; }}
.ecf-status.info {{ color:#1d4ed8; background:#eff4ff; border-color:#c7d7fe; }}
.ecf-dot {{ width:8px; height:8px; border-radius:50%; background: currentColor; flex:0 0 auto; }}

.ecf-footer {{ margin-top:2.5rem; padding-top:1rem; border-top:1px solid var(--ecf-border); color: var(--ecf-muted); font-size:.85rem; }}

/* Phones */
@media (max-width: 640px) {{
  .ecf-logo {{ width: 44px; height: 44px; border-radius: 12px; }}
  .ecf-hero {{ gap: .75rem; align-items: flex-start; }}
  .ecf-steps {{ gap: .35rem; }}
  .ecf-step {{ font-size: .8rem; padding: .35rem .65rem .35rem .4rem; }}
  .ecf-kpi-value {{ font-size: 1.6rem; }}
  [class*="st-key-case_"] {{ padding: .7rem !important; }}
  [class*="st-key-case_"] [data-testid="stExpanderDetails"] {{ padding-left: .6rem; padding-right: .6rem; }}
}}
@media (max-width: 480px) {{ .ecf-kpi:first-child {{ grid-column: 1 / -1; }} }}

@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; animation: none !important; }} }}
</style>
"""

# --------------------------------------------------------------------------- #
# Components (return HTML strings)
# --------------------------------------------------------------------------- #

_LOGO = svg_img('<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" '
                'stroke-linecap="round" stroke-linejoin="round">'
                '<path d="M9 3h6"/><path d="M10 3v6.5L4.6 18.4A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.4-2.6L14 9.5V3"/>'
                '<path d="M7.5 15h9"/></svg>', 28)


def hero() -> str:
    return (
        '<header class="ecf-hero"><div class="ecf-logo">' + _LOGO + '</div><div>'
        '<h1>EdgeCase Foundry</h1>'
        '<p>Turn a plain-English description of your software into prioritised edge-case test cases.</p>'
        '</div></header>'
    )


def stepper(stage: int) -> str:
    """stage: 1 = describing, 2 = ready to generate, 3 = reviewing results."""
    labels = ["Describe", "Generate", "Review & export"]
    items = []
    for i, label in enumerate(labels, start=1):
        cls = "done" if i < stage else ("active" if i == stage else "")
        mark = "✓" if i < stage else str(i)
        current = ' aria-current="step"' if i == stage else ""
        items.append(f'<div role="listitem" class="ecf-step {cls}"{current}><b>{mark}</b>{label}</div>')
    return '<nav aria-label="Progress"><div role="list" class="ecf-steps">' + "".join(items) + "</div></nav>"


def coverage_chips(found: dict[str, bool]) -> str:
    chips = []
    for label, ok in found.items():
        tone = "good" if ok else "missing"
        mark = "✓" if ok else "+"
        chips.append(f'<span class="ecf-chip ecf-chip-{tone}" title="{"Mentioned" if ok else "Consider describing"}">'
                     f'{mark} {esc(label)}</span>')
    return '<div class="ecf-chiprow">' + "".join(chips) + "</div>"


def kpi_grid(cases: list[TestCase]) -> str:
    total = len(cases) or 1
    counts = {lv.value: 0 for lv in RISK_ORDER}
    for c in cases:
        counts[c.risk_level.value] += 1
    cats = len({c.category for c in cases})
    cards = [
        f'<div class="ecf-kpi"><div class="ecf-kpi-label">Test cases</div>'
        f'<div class="ecf-kpi-value">{len(cases)}</div><div class="ecf-kpi-sub">across {cats} categories</div></div>'
    ]
    for level, n in counts.items():
        cards.append(
            f'<div class="ecf-kpi" style="--kpi-accent:{RISK_STYLE[level]["dot"]}">'
            f'<div class="ecf-kpi-label">{risk_icon(level)}{level}</div>'
            f'<div class="ecf-kpi-value">{n}</div><div class="ecf-kpi-sub">{round(100 * n / total)}% of cases</div></div>'
        )
    return '<div class="ecf-kpis" role="list">' + "".join(cards) + "</div>"


def analysis_card(title: str, icon_svg: str, items: list[str]) -> str:
    body = "".join(f"<li>{esc(i)}</li>" for i in items) or "<li>—</li>"
    return f'<div class="ecf-card"><h4>{icon_svg}{esc(title)}</h4><ul>{body}</ul></div>'


def case_header(tc: TestCase) -> str:
    level = tc.risk_level.value
    status_tone = {"Approved": "good", "Executed - Pass": "good"}.get(tc.status, "blue" if tc.status != "New" else "neutral")
    return (
        '<div class="ecf-case-head"><p class="ecf-case-title">'
        f'<span class="ecf-case-id">{esc(tc.id)}</span>{esc(tc.title)}</p>{risk_pill(level, tc.risk_score)}</div>'
        '<div class="ecf-chiprow ecf-case-meta">'
        f'{chip(tc.category.value)}{chip(f"Likelihood {tc.likelihood}/5")}{chip(f"Impact {tc.impact}/5")}'
        f'{chip(tc.status, status_tone)}{"" if tc.include else chip("Excluded from export", "missing")}</div>'
        f'<p class="ecf-case-scenario">{esc(tc.scenario)}</p>'
    )


def case_details(tc: TestCase) -> str:
    pre = "".join(f"<li>{esc(p)}</li>" for p in tc.preconditions) or "<li>None stated</li>"
    steps = "".join(f"<li>{esc(s)}</li>" for s in tc.test_steps) or "<li>—</li>"
    return (
        f'<p class="ecf-eyebrow">Preconditions</p><ul>{pre}</ul>'
        f'<p class="ecf-eyebrow">Test steps</p><ol class="ecf-steps-list">{steps}</ol>'
        f'<div class="ecf-block ecf-input"><b>Input / condition</b>{esc(tc.input_data)}</div>'
        f'<div class="ecf-block ecf-pass"><b>Expected result (pass)</b>{esc(tc.expected_result)}</div>'
        f'<div class="ecf-block ecf-fix"><b>Suggested improvement</b>{esc(tc.suggested_improvement)}</div>'
        f'<p class="ecf-muted" style="font-size:.85rem;margin:.4rem 0 0">Why this risk: {esc(tc.risk_rationale)}</p>'
    )


def _feature(icon_path: str, title: str, text: str) -> str:
    svg = svg_img(f'<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="{PRIMARY}" stroke-width="2" '
                  f'stroke-linecap="round" stroke-linejoin="round">{icon_path}</svg>', 20)
    return f'<div class="ecf-feature"><div class="ico">{svg}</div><h4>{title}</h4><p>{text}</p></div>'


def empty_state() -> str:
    return '<div class="ecf-features">' + "".join([
        _feature('<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>', "Find hidden failure points",
                 "Network drops, double submissions, race conditions, deadlines, invalid input and more."),
        _feature('<path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
                 "Prioritised by risk", "Every case gets a likelihood × impact score so you test what matters first."),
        _feature('<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
                 "Ready-to-run test cases", "Preconditions, steps, input, expected result and a suggested fix."),
        _feature('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
                 "Export anywhere", "Download CSV for spreadsheets or test tools, or a formatted PDF test plan."),
    ]) + "</div>"


def status_badge(kind: str, text: str) -> str:
    return f'<div class="ecf-status {kind}" role="status"><span class="ecf-dot"></span>{esc(text)}</div>'


ICONS = {
    "functions": '<path d="M4 6h16M4 12h16M4 18h10"/>',
    "actors": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
              '<path d="M23 21v-2a4 4 0 0 0-3-3.9"/><path d="M16 3.1a4 4 0 0 1 0 7.8"/>',
    "assumptions": '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
    "failures": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>'
                '<path d="M12 9v4"/><path d="M12 17h.01"/>',
}


def icon(name: str, color: str = PRIMARY) -> str:
    return svg_img(f'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
                   f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>', 18)


# --------------------------------------------------------------------------- #
# Description coverage hints
# --------------------------------------------------------------------------- #

_HINTS = {
    "Users & roles": r"\b(users?|students?|teachers?|admins?|customers?|patients?|staff|employees?|doctors?|role)\b",
    "Inputs & data": r"\b(enter|input|form|field|upload|scan|submit|id|code|amount|name|email|phone)\b",
    "Connectivity": r"\b(online|offline|internet|wi-?fi|network|server|api|cloud|sync)\b",
    "Time rules": r"\b(deadline|minutes?|hours?|days?|schedule|time|date|late|expire|window|before|after)\b",
    "Limits": r"\b(limit|max|min|capacity|only|up to|at least|stock|quota|slots?|below|above|\d+\s?%)\b",
    "External services": r"\b(email|sms|gateway|payment|third[- ]party|notification|provider|integration)\b",
}


def description_coverage(text: str) -> dict[str, bool]:
    lowered = text.lower()
    return {label: bool(re.search(rx, lowered)) for label, rx in _HINTS.items()}
