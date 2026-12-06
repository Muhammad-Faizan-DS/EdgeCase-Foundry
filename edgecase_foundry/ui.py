"""Presentation layer: theme CSS (light + dark), animations and small HTML components.

Every piece of text that can come from a model or a user goes through ``esc`` before it is
placed in HTML, because model output is untrusted.
"""

from __future__ import annotations

import base64
import html
import re

from .models import RISK_ORDER, TestCase

# --------------------------------------------------------------------------- #
# Design tokens (contrast-checked: every text pair >= 4.5:1 in both themes)
# --------------------------------------------------------------------------- #

PRIMARY = "#2563eb"

LIGHT = {
    "bg": "#ffffff", "surface": "#ffffff", "surface-2": "#f6f8fb", "surface-3": "#eef2f7",
    "border": "#e4e7ec", "border-strong": "#d0d5dd", "ink": "#0f172a", "ink-2": "#344054", "muted": "#5b6472",
    "primary": "#2563eb", "primary-ink": "#1d4ed8", "primary-soft": "#eff4ff", "primary-border": "#c7d7fe",
    "good-fg": "#067647", "good-bg": "#ecfdf3", "good-border": "#abefc6",
    "warn-fg": "#b54708", "warn-bg": "#fffaeb", "warn-border": "#fedf89",
    "bad-fg": "#b42318", "bad-bg": "#fef3f2", "bad-border": "#fecdca",
    "shadow": "0 1px 2px rgba(16,24,40,.05), 0 1px 3px rgba(16,24,40,.06)",
    "shadow-lg": "0 12px 28px -8px rgba(16,24,40,.16), 0 4px 8px -4px rgba(16,24,40,.06)",
    "header": "rgba(255,255,255,.82)", "track": "#eef2f7",
}
DARK = {
    "bg": "#0b1120", "surface": "#111a2e", "surface-2": "#16213a", "surface-3": "#1c2946",
    "border": "#24314d", "border-strong": "#33446a", "ink": "#e6ebf5", "ink-2": "#c3cbdb", "muted": "#9aa6bd",
    "primary": "#2f6ae0", "primary-ink": "#8fb5ff", "primary-soft": "#132245", "primary-border": "#2b4c8f",
    "good-fg": "#75e0a7", "good-bg": "#0d2619", "good-border": "#1b5235",
    "warn-fg": "#fdd06b", "warn-bg": "#2a210b", "warn-border": "#5a4510",
    "bad-fg": "#fda29b", "bad-bg": "#2a1416", "bad-border": "#55201f",
    "shadow": "0 1px 2px rgba(0,0,0,.35)",
    "shadow-lg": "0 14px 30px -10px rgba(0,0,0,.6), 0 4px 10px -4px rgba(0,0,0,.4)",
    "header": "rgba(11,17,32,.82)", "track": "#1c2946",
}

RISK_DOT = {"Critical": "#dc3c3d", "High": "#f18a59", "Medium": "#fbb315", "Low": "#0aac23"}
RISK_PILL = {  # (fg, bg, border) per theme
    False: {"Critical": ("#b42318", "#fef3f2", "#fecdca"), "High": ("#c4320a", "#fff4ed", "#fddcab"),
            "Medium": ("#b54708", "#fffaeb", "#fedf89"), "Low": ("#067647", "#ecfdf3", "#abefc6")},
    True: {"Critical": ("#fda29b", "#2a1416", "#55201f"), "High": ("#feb273", "#2b1a0f", "#5a2f12"),
           "Medium": ("#fdd06b", "#2a210b", "#5a4510"), "Low": ("#75e0a7", "#0d2619", "#1b5235")},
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
    svg = f'<svg width="{size}" height="{size}" viewBox="0 0 16 16" fill="{RISK_DOT[level]}">{_SHAPES[level]}</svg>'
    return svg_img(svg, size, cls="ecf-shape")


def risk_pill(level: str, score: int | None = None) -> str:
    extra = f'<span class="ecf-pill-score">{score}</span>' if score is not None else ""
    return f'<span class="ecf-pill lv-{level.lower()}">{risk_icon(level)}{level}{extra}</span>'


def chip(text: str, tone: str = "neutral") -> str:
    return f'<span class="ecf-chip ecf-chip-{tone}">{esc(text)}</span>'


# --------------------------------------------------------------------------- #
# CSS
# --------------------------------------------------------------------------- #


def _vars(tokens: dict, dark: bool) -> str:
    out = [f"--ecf-{k}: {v};" for k, v in tokens.items()]
    for level, (fg, bg, bd) in RISK_PILL[dark].items():
        lv = level.lower()
        out += [f"--lv-{lv}-fg: {fg};", f"--lv-{lv}-bg: {bg};", f"--lv-{lv}-border: {bd};"]
    return " ".join(out)


_BASE_CSS = """
:root { --ecf-radius: 14px; --ecf-ease: cubic-bezier(.2,.8,.2,1); --ecf-spring: cubic-bezier(.34,1.4,.64,1); }

/* ---------- Motion ---------- */
@keyframes ecf-rise { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: none; } }
@keyframes ecf-pop { from { opacity: 0; transform: scale(.96); } to { opacity: 1; transform: none; } }
@keyframes ecf-fill { from { transform: scaleX(0); } to { transform: scaleX(1); } }
@keyframes ecf-float { 0%,100% { transform: translateY(0) rotate(0); } 50% { transform: translateY(-4px) rotate(-3deg); } }
@keyframes ecf-sheen { 0% { background-position: 0% 50%; } 50% { background-position: 100% 50%; } 100% { background-position: 0% 50%; } }
@keyframes ecf-pulse { 0%,100% { box-shadow: 0 0 0 0 rgba(220,60,61,.45); } 70% { box-shadow: 0 0 0 7px rgba(220,60,61,0); } }
@keyframes ecf-blob { 0%,100% { transform: translate(0,0) scale(1); } 50% { transform: translate(18px,-12px) scale(1.08); } }
.ecf-anim { animation: ecf-rise .45s var(--ecf-ease) both; }
.ecf-stagger > * { animation: ecf-rise .45s var(--ecf-ease) both; }
.ecf-stagger > *:nth-child(2) { animation-delay: .04s; } .ecf-stagger > *:nth-child(3) { animation-delay: .08s; }
.ecf-stagger > *:nth-child(4) { animation-delay: .12s; } .ecf-stagger > *:nth-child(5) { animation-delay: .16s; }
.ecf-stagger > *:nth-child(6) { animation-delay: .20s; } .ecf-stagger > *:nth-child(n+7) { animation-delay: .24s; }

/* ---------- App surfaces ---------- */
.stApp { background: var(--ecf-bg); color: var(--ecf-ink); }
.block-container { max-width: 1180px; padding-top: 4.5rem; padding-bottom: 4rem; }
@media (max-width: 640px) { .block-container { padding-left: 1rem; padding-right: 1rem; padding-top: 4rem; } }
[data-testid="stHeader"] { background: var(--ecf-header) !important; backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--ecf-border); }
[data-testid="stSidebar"] { background: var(--ecf-surface-2) !important; border-right: 1px solid var(--ecf-border); }

h1, h2, h3, h4, h5, h6 { letter-spacing: -0.015em; color: var(--ecf-ink) !important; }
p, li { line-height: 1.6; }
.ecf-muted { color: var(--ecf-muted); }
.ecf-eyebrow { font-size: .75rem; font-weight: 650; letter-spacing: .07em; text-transform: uppercase;
  color: var(--ecf-muted); margin: 0 0 .35rem; }
.ecf-section { display:flex; align-items:center; gap:.6rem; margin: 1.6rem 0 .6rem; }
.ecf-section h3 { margin:0 !important; padding:0 !important; font-size: 1.15rem; }
.ecf-section .bar { width: 4px; height: 20px; border-radius: 4px; background: linear-gradient(#2563eb, #7c3aed); }

/* ---------- Controls ---------- */
.stButton button, .stDownloadButton button, [data-testid="stPopover"] button {
  min-height: 44px; font-weight: 600; touch-action: manipulation;
  transition: transform .15s var(--ecf-ease), box-shadow .2s var(--ecf-ease), background-color .2s, border-color .2s; }
.stButton button:hover, .stDownloadButton button:hover { transform: translateY(-1px); }
.stButton button:active, .stDownloadButton button:active { transform: scale(.98); }
[data-testid="stBaseButton-primary"] { background: linear-gradient(135deg, #2563eb, #4f46e5) !important;
  border: 0 !important; color: #fff !important; box-shadow: 0 6px 16px -6px rgba(37,99,235,.6); }
[data-testid="stBaseButton-primary"]:hover { box-shadow: 0 10px 22px -8px rgba(37,99,235,.75); filter: brightness(1.05); }
button:focus-visible, input:focus-visible, textarea:focus-visible, [role="tab"]:focus-visible, a:focus-visible {
  outline: 3px solid rgba(79,140,255,.55) !important; outline-offset: 2px; }
.stTextArea textarea { font-size: 1rem; line-height: 1.55; }

.stTabs [data-baseweb="tab-list"] { gap: .25rem; overflow-x: auto; scrollbar-width: none; }
.stTabs [data-baseweb="tab"] { min-height: 44px; padding: 0 .9rem; font-weight: 600; }
.stTabs [data-baseweb="tab-panel"] { animation: ecf-rise .35s var(--ecf-ease) both; }

[data-testid="stVerticalBlockBorderWrapper"], .stVerticalBlock[class*="st-key-"] { border-radius: var(--ecf-radius); }
[class*="st-key-case_"] { transition: transform .2s var(--ecf-ease), box-shadow .2s var(--ecf-ease), border-color .2s;
  animation: ecf-rise .4s var(--ecf-ease) both; }
[class*="st-key-case_"]:hover { box-shadow: var(--ecf-shadow-lg); border-color: var(--ecf-border-strong) !important; }
[data-testid="stPlotlyChart"] { animation: ecf-pop .5s var(--ecf-ease) both; }
.st-key-chartcard, [class*="st-key-chart_"] { background: var(--ecf-surface); box-shadow: var(--ecf-shadow); }

/* ---------- Top bar ---------- */
.ecf-topbrand { display:flex; align-items:center; gap:.55rem; font-weight:700; color: var(--ecf-ink); }
.ecf-topbrand .mini { width:28px; height:28px; border-radius:8px; display:grid; place-items:center;
  background: linear-gradient(135deg,#2563eb,#7c3aed); }

/* ---------- Hero banner ---------- */
.ecf-banner { position:relative; overflow:hidden; border-radius: 20px; padding: 1.6rem 1.6rem 1.4rem;
  color:#fff; background: linear-gradient(120deg, #1e3a8a, #3730a3, #4c1d95, #1e3a8a); background-size: 300% 300%;
  animation: ecf-sheen 18s ease-in-out infinite; box-shadow: 0 20px 40px -18px rgba(55,48,163,.55); margin-bottom: 1rem; }
.ecf-banner::before, .ecf-banner::after { content:""; position:absolute; border-radius:50%; filter: blur(40px); opacity:.55; }
.ecf-banner::before { width:260px; height:260px; right:-60px; top:-90px; background:#06b6d4; animation: ecf-blob 12s ease-in-out infinite; }
.ecf-banner::after { width:220px; height:220px; left:30%; bottom:-140px; background:#a855f7; animation: ecf-blob 15s ease-in-out infinite reverse; }
.ecf-banner > * { position:relative; z-index:1; }
.ecf-hero { display:flex; align-items:center; gap:1rem; }
.ecf-logo { flex:0 0 auto; width:56px; height:56px; border-radius:16px; display:grid; place-items:center;
  background: rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.28); backdrop-filter: blur(6px);
  animation: ecf-float 6s ease-in-out infinite; }
.ecf-banner h1 { color:#fff !important; font-size: clamp(1.6rem, 3.4vw, 2.4rem); margin:0; padding:0; line-height:1.15; }
.ecf-banner p { margin:.25rem 0 0; color:#dbe4ff; font-size: clamp(.95rem, 1.6vw, 1.06rem); max-width: 60ch; }
.ecf-banner .ecf-badges { display:flex; flex-wrap:wrap; gap:.45rem; margin-top: 1rem; }
.ecf-banner .ecf-badge { display:inline-flex; align-items:center; gap:.35rem; padding:.25rem .65rem; border-radius:999px;
  font-size:.8rem; font-weight:600; color:#fff; background: rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.24); }

/* ---------- Stepper ---------- */
.ecf-steps { display:flex; gap:.5rem; flex-wrap:wrap; margin: .2rem 0 1.2rem; padding:0; }
.ecf-step { display:flex; align-items:center; gap:.5rem; padding:.45rem .85rem .45rem .5rem; border-radius:999px;
  border:1px solid var(--ecf-border); background: var(--ecf-surface); font-size:.875rem; font-weight:600; color: var(--ecf-muted);
  transition: all .3s var(--ecf-ease); }
.ecf-step b { display:grid; place-items:center; width:22px; height:22px; border-radius:50%; font-size:.75rem;
  background: var(--ecf-surface-3); color: var(--ecf-muted); }
.ecf-step.done { color: var(--ecf-good-fg); border-color: var(--ecf-good-border); background: var(--ecf-good-bg); }
.ecf-step.done b { background:#12b76a; color:#fff; }
.ecf-step.active { color: var(--ecf-primary-ink); border-color: var(--ecf-primary-border); background: var(--ecf-primary-soft); }
.ecf-step.active b { background: var(--ecf-primary); color:#fff; box-shadow: 0 0 0 4px var(--ecf-primary-soft); }

/* ---------- Pills & chips ---------- */
.ecf-pill { display:inline-flex; align-items:center; gap:.35rem; padding:.15rem .55rem; border-radius:999px;
  border:1px solid; font-size:.78rem; font-weight:650; white-space:nowrap; line-height:1.5; }
.ecf-pill.lv-critical { color: var(--lv-critical-fg); background: var(--lv-critical-bg); border-color: var(--lv-critical-border); }
.ecf-pill.lv-high { color: var(--lv-high-fg); background: var(--lv-high-bg); border-color: var(--lv-high-border); }
.ecf-pill.lv-medium { color: var(--lv-medium-fg); background: var(--lv-medium-bg); border-color: var(--lv-medium-border); }
.ecf-pill.lv-low { color: var(--lv-low-fg); background: var(--lv-low-bg); border-color: var(--lv-low-border); }
.ecf-pill-score { font-variant-numeric: tabular-nums; opacity:.85; padding-left:.35rem; border-left:1px solid currentColor; margin-left:.1rem; }
.ecf-shape { flex:0 0 auto; display:inline-block; vertical-align:-1px; }
.ecf-chip { display:inline-flex; align-items:center; gap:.3rem; padding:.15rem .55rem; border-radius:6px;
  font-size:.78rem; font-weight:500; line-height:1.5; border:1px solid var(--ecf-border); background: var(--ecf-surface);
  color: var(--ecf-ink-2); white-space:nowrap; }
.ecf-chip-good { color: var(--ecf-good-fg); background: var(--ecf-good-bg); border-color: var(--ecf-good-border); }
.ecf-chip-bad { color: var(--ecf-bad-fg); background: var(--ecf-bad-bg); border-color: var(--ecf-bad-border); }
.ecf-chip-missing { color: var(--ecf-muted); background: var(--ecf-surface-2); border-style: dashed; }
.ecf-chip-blue { color: var(--ecf-primary-ink); background: var(--ecf-primary-soft); border-color: var(--ecf-primary-border); }
.ecf-chiprow { display:flex; flex-wrap:wrap; gap:.4rem; align-items:center; }

/* ---------- KPI grid ---------- */
.ecf-kpis { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:.75rem; margin:.25rem 0 1rem; }
@media (max-width: 480px) { .ecf-kpis { grid-template-columns: repeat(2, 1fr); }
  .ecf-kpi:first-child, .ecf-kpi.wide-sm { grid-column: 1 / -1; } }
.ecf-kpi { position:relative; padding: .9rem 1rem .85rem; border:1px solid var(--ecf-border); border-radius: var(--ecf-radius);
  background: var(--ecf-surface); box-shadow: var(--ecf-shadow); overflow:hidden;
  transition: transform .2s var(--ecf-ease), box-shadow .2s var(--ecf-ease); }
.ecf-kpi:hover { transform: translateY(-2px); box-shadow: var(--ecf-shadow-lg); }
.ecf-kpi::after { content:""; position:absolute; right:-30px; top:-30px; width:90px; height:90px; border-radius:50%;
  background: var(--kpi-accent, var(--ecf-primary)); opacity:.08; }
.ecf-kpi-label { display:flex; align-items:center; gap:.4rem; font-size:.8rem; font-weight:600; color: var(--ecf-muted); }
.ecf-kpi-value { font-size: 1.9rem; font-weight:750; color: var(--ecf-ink); font-variant-numeric: tabular-nums; line-height:1.2; margin-top:.2rem; }
.ecf-kpi-sub { font-size:.78rem; color: var(--ecf-muted); }
.ecf-meter { height:6px; border-radius:999px; background: var(--ecf-track); overflow:hidden; margin-top:.55rem; }
.ecf-meter > span { display:block; height:100%; border-radius:999px; background: var(--kpi-accent, var(--ecf-primary));
  transform-origin: left; animation: ecf-fill .9s var(--ecf-ease) .15s both; }
.ecf-kpi.pulse .ecf-kpi-label .ecf-shape { border-radius:50%; animation: ecf-pulse 2.2s ease-out infinite; }

/* ---------- Cards ---------- */
.ecf-card { border:1px solid var(--ecf-border); border-radius: var(--ecf-radius); background: var(--ecf-surface); padding:1rem 1.1rem;
  box-shadow: var(--ecf-shadow); height:100%; transition: transform .2s var(--ecf-ease), box-shadow .2s var(--ecf-ease); }
.ecf-card:hover { transform: translateY(-2px); box-shadow: var(--ecf-shadow-lg); }
.ecf-card h4 { display:flex; align-items:center; gap:.45rem; font-size:.95rem; margin:0 0 .5rem; }
.ecf-card ul { margin:0; padding-left:1.1rem; color: var(--ecf-ink-2); }
.ecf-card li { margin:.15rem 0; font-size:.92rem; }
.ecf-grid2 { display:grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap:.85rem; }

/* Insight cards */
.ecf-insights { display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:.75rem; margin:.4rem 0 .6rem; }
.ecf-insight { position:relative; border:1px solid var(--ecf-border); border-radius: var(--ecf-radius); padding:.9rem 1rem;
  background: var(--ecf-surface); box-shadow: var(--ecf-shadow); transition: transform .2s var(--ecf-ease), box-shadow .2s; }
.ecf-insight:hover { transform: translateY(-2px); box-shadow: var(--ecf-shadow-lg); }
.ecf-insight .ico { width:34px; height:34px; border-radius:10px; display:grid; place-items:center; margin-bottom:.5rem; }
.ecf-insight h4 { margin:0 0 .2rem; font-size:.95rem; line-height:1.35; }
.ecf-insight p { margin:0; font-size:.86rem; color: var(--ecf-muted); line-height:1.5; }
.ecf-insight.t-critical .ico { background: var(--ecf-bad-bg); } .ecf-insight.t-warn .ico { background: var(--ecf-warn-bg); }
.ecf-insight.t-good .ico { background: var(--ecf-good-bg); } .ecf-insight.t-info .ico { background: var(--ecf-primary-soft); }
.ecf-insight.t-critical { border-top: 3px solid #f04438; } .ecf-insight.t-warn { border-top: 3px solid #f79009; }
.ecf-insight.t-good { border-top: 3px solid #12b76a; } .ecf-insight.t-info { border-top: 3px solid #2e90fa; }

/* Results header */
.ecf-result-head h2 { font-size: clamp(1.3rem, 2.6vw, 1.75rem); margin: 0 0 .35rem; }

/* Test case cards */
.ecf-case-head { display:flex; gap:.75rem; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; }
.ecf-case-title { font-weight:650; font-size:1.02rem; color: var(--ecf-ink); line-height:1.4; margin:0; }
.ecf-case-id { font-family: "JetBrains Mono", ui-monospace, monospace; font-size:.78rem; color: var(--ecf-muted); margin-right:.4rem; }
.ecf-case-meta { margin-top:.45rem; }
.ecf-case-scenario { margin:.6rem 0 0; color: var(--ecf-ink-2); font-size:.94rem; }
.ecf-scorebar { height:4px; border-radius:999px; background: var(--ecf-track); margin-top:.7rem; overflow:hidden; }
.ecf-scorebar > span { display:block; height:100%; border-radius:999px; transform-origin:left; animation: ecf-fill .8s var(--ecf-ease) both; }
.ecf-block { border-radius:10px; padding:.7rem .85rem; font-size:.92rem; margin:.35rem 0; border:1px solid; }
.ecf-block b { display:block; font-family: Inter, sans-serif; font-size:.72rem; letter-spacing:.05em; text-transform:uppercase; margin-bottom:.2rem; }
.ecf-pass { background: var(--ecf-good-bg); border-color: var(--ecf-good-border); color: var(--ecf-good-fg); }
.ecf-fix { background: var(--ecf-primary-soft); border-color: var(--ecf-primary-border); color: var(--ecf-primary-ink); }
.ecf-input { background: var(--ecf-surface-2); border-color: var(--ecf-border); color: var(--ecf-ink);
  font-family: "JetBrains Mono", ui-monospace, monospace; font-size:.85rem; word-break: break-word; }
ol.ecf-steps-list { padding-left:1.25rem; margin:.2rem 0; }
ol.ecf-steps-list li { margin:.25rem 0; }

/* Feature & how-it-works cards */
.ecf-features { display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:.9rem; margin-top:.5rem; }
.ecf-feature { border:1px solid var(--ecf-border); border-radius: var(--ecf-radius); padding:1.1rem; background: var(--ecf-surface);
  box-shadow: var(--ecf-shadow); transition: transform .2s var(--ecf-ease), box-shadow .2s var(--ecf-ease), border-color .2s; }
.ecf-feature:hover { transform: translateY(-3px); box-shadow: var(--ecf-shadow-lg); border-color: var(--ecf-primary-border); }
.ecf-feature .ico { width:40px; height:40px; border-radius:12px; display:grid; place-items:center; margin-bottom:.6rem;
  background: linear-gradient(135deg, var(--ecf-primary-soft), var(--ecf-surface-3)); border:1px solid var(--ecf-primary-border); }
.ecf-feature h4 { margin:0 0 .25rem; font-size:1rem; }
.ecf-feature p { margin:0; color: var(--ecf-muted); font-size:.9rem; }
.ecf-how { display:grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap:.9rem; counter-reset: how; }
.ecf-how > div { position:relative; padding:1rem 1rem 1rem 3.4rem; border-radius: var(--ecf-radius);
  border:1px dashed var(--ecf-border-strong); background: var(--ecf-surface-2); }
.ecf-how > div::before { counter-increment: how; content: counter(how); position:absolute; left:1rem; top:1rem;
  width:28px; height:28px; border-radius:50%; display:grid; place-items:center; font-weight:700; font-size:.85rem;
  color:#fff; background: linear-gradient(135deg,#2563eb,#7c3aed); }
.ecf-how h4 { margin:0 0 .2rem; font-size:.98rem; } .ecf-how p { margin:0; font-size:.88rem; color: var(--ecf-muted); }

/* Category tiles (risk guide) */
.ecf-cats { display:grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap:.7rem; }
.ecf-cat { border:1px solid var(--ecf-border); border-radius:12px; padding:.8rem .9rem; background: var(--ecf-surface);
  transition: transform .2s var(--ecf-ease), border-color .2s; }
.ecf-cat:hover { transform: translateY(-2px); border-color: var(--ecf-primary-border); }
.ecf-cat b { display:block; font-size:.93rem; color: var(--ecf-ink); } .ecf-cat span { font-size:.85rem; color: var(--ecf-muted); }

/* History list */
.ecf-runs { display:grid; gap:.6rem; }
.ecf-run { display:flex; align-items:center; justify-content:space-between; gap:.8rem; flex-wrap:wrap; padding:.8rem 1rem;
  border:1px solid var(--ecf-border); border-radius:12px; background: var(--ecf-surface); }
.ecf-run b { color: var(--ecf-ink); } .ecf-run small { color: var(--ecf-muted); }
.ecf-stackbar { display:flex; height:8px; width: min(260px, 100%); border-radius:999px; overflow:hidden; background: var(--ecf-track); }
.ecf-stackbar > span { display:block; height:100%; transform-origin:left; animation: ecf-fill .8s var(--ecf-ease) both; }

/* Scale tables */
.ecf-table { width:100%; border-collapse: separate; border-spacing:0; border:1px solid var(--ecf-border);
  border-radius:12px; overflow:hidden; background: var(--ecf-surface); font-size:.92rem; }
.ecf-table td { padding:.6rem .8rem; border-top:1px solid var(--ecf-border); vertical-align:top; color: var(--ecf-ink); }
.ecf-table tr:first-child td { border-top:0; } .ecf-table td:first-child { width:48px; }
.ecf-table tr:hover td { background: var(--ecf-surface-2); }
.ecf-num { display:grid; place-items:center; width:28px; height:28px; border-radius:8px; font-weight:700;
  background: var(--ecf-primary-soft); color: var(--ecf-primary-ink); }

/* Sidebar */
[data-testid="stSidebar"] .ecf-status { display:flex; align-items:center; gap:.5rem; font-size:.85rem; font-weight:600;
  padding:.5rem .7rem; border-radius:10px; border:1px solid; margin:.25rem 0 .5rem; }
.ecf-status.ok { color: var(--ecf-good-fg); background: var(--ecf-good-bg); border-color: var(--ecf-good-border); }
.ecf-status.warn { color: var(--ecf-warn-fg); background: var(--ecf-warn-bg); border-color: var(--ecf-warn-border); }
.ecf-status.info { color: var(--ecf-primary-ink); background: var(--ecf-primary-soft); border-color: var(--ecf-primary-border); }
.ecf-dot { width:8px; height:8px; border-radius:50%; background: currentColor; flex:0 0 auto; }
.ecf-status.ok .ecf-dot { animation: ecf-pulse-ok 2s ease-out infinite; }
@keyframes ecf-pulse-ok { 0%,100% { box-shadow: 0 0 0 0 rgba(18,183,106,.5); } 70% { box-shadow: 0 0 0 6px rgba(18,183,106,0); } }

.ecf-footer { margin-top:2.5rem; padding-top:1rem; border-top:1px solid var(--ecf-border); color: var(--ecf-muted); font-size:.85rem; }

/* Phones */
@media (max-width: 640px) {
  .ecf-banner { padding: 1.2rem 1.1rem 1.1rem; border-radius: 16px; }
  .ecf-logo { width:46px; height:46px; border-radius:13px; }
  .ecf-hero { gap:.75rem; align-items:flex-start; }
  .ecf-steps { gap:.35rem; } .ecf-step { font-size:.8rem; padding:.35rem .65rem .35rem .4rem; }
  .ecf-kpi-value { font-size:1.6rem; }
  [class*="st-key-case_"] { padding:.7rem !important; }
  [class*="st-key-case_"] [data-testid="stExpanderDetails"] { padding-left:.6rem; padding-right:.6rem; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { transition: none !important; animation: none !important; }
}
"""

# Streamlit widgets draw their own colours; in dark mode re-skin them with the same tokens.
_DARK_WIDGETS = """
.stApp, .stApp p, .stApp li, .stApp label, [data-testid="stMarkdownContainer"],
[data-testid="stWidgetLabel"] p, [data-testid="stCaptionContainer"], .stApp small { color: var(--ecf-ink); }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p, .stApp [data-testid="stWidgetLabel"] small,
[data-testid="stTooltipHoverTarget"] svg { color: var(--ecf-muted) !important; }
[data-testid="stHeader"] button, [data-testid="stHeader"] span, [data-testid="stToolbar"] button { color: var(--ecf-ink) !important; }
[data-testid="stSidebar"] *:not(.ecf-status):not(.ecf-dot) { border-color: var(--ecf-border); }
[data-testid="stSidebarCollapseButton"] button, [data-testid="stExpandSidebarButton"] { color: var(--ecf-ink) !important; }

/* Inputs, text areas, selects */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="textarea"], [data-baseweb="select"] > div,
.stTextArea textarea, .stTextInput input, .stNumberInput input,
.stSelectbox [role="group"], .stMultiSelect [role="group"], .stSelectbox [data-rac][role="group"] > div,
.stTextArea div:has(> textarea), .stTextInput div:has(> input), .stNumberInput div:has(> input),
[data-testid="stTextAreaRootElement"], [data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"] {
  background-color: var(--ecf-surface-2) !important; color: var(--ecf-ink) !important; border-color: var(--ecf-border-strong) !important; }
input::placeholder, textarea::placeholder { color: #7d89a3 !important; opacity: 1; }
[data-baseweb="select"] svg, [data-baseweb="input"] svg { color: var(--ecf-muted) !important; fill: currentColor; }
.stSelectbox [role="group"] *, .stMultiSelect [role="group"] * { color: var(--ecf-ink) !important; }
[data-baseweb="tag"] { background: var(--ecf-primary-soft) !important; color: var(--ecf-primary-ink) !important; }
[data-baseweb="tag"] span { color: var(--ecf-primary-ink) !important; }
[data-baseweb="popover"] > div, [data-baseweb="menu"], ul[role="listbox"], [data-testid="stPopoverBody"],
[data-baseweb="popover"] [role="listbox"] { background: var(--ecf-surface) !important; color: var(--ecf-ink) !important;
  border-color: var(--ecf-border) !important; }
li[role="option"] { color: var(--ecf-ink) !important; background: transparent; }
li[role="option"]:hover, li[role="option"][aria-selected="true"] { background: var(--ecf-surface-3) !important; }

/* Buttons */
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-tertiary"], [data-testid="stPopover"] button,
.stDownloadButton button:not([data-testid="stBaseButton-primary"]), [data-testid="stBaseButton-borderlessIcon"] {
  background: var(--ecf-surface-2) !important; color: var(--ecf-ink) !important; border-color: var(--ecf-border-strong) !important; }
[data-testid="stBaseButton-tertiary"] { background: transparent !important; border-color: transparent !important; }
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stPopover"] button:hover,
.stDownloadButton button:not([data-testid="stBaseButton-primary"]):hover { border-color: #5b8def !important; color: #fff !important; }
[data-testid="stBaseButton-tertiary"]:hover { background: var(--ecf-surface-3) !important; }
button[disabled] { opacity: .45; }

/* Pills & segmented control (react-aria buttons in recent Streamlit) */
button[data-variant="pills"], button[data-variant="segmented_control"],
[data-testid="stBaseButton-pills"], [data-testid="stBaseButton-segmented_control"] {
  background: var(--ecf-surface-2) !important; color: var(--ecf-ink-2) !important; border-color: var(--ecf-border-strong) !important; }
button[data-variant="pills"][data-selected="true"], button[data-variant="segmented_control"][data-selected="true"],
[data-testid="stBaseButton-pillsActive"], [data-testid="stBaseButton-segmented_controlActive"] {
  background: var(--ecf-primary-soft) !important; color: var(--ecf-primary-ink) !important; border-color: #3f6fd8 !important; }

/* Expanders, containers, tabs, popovers */
[data-testid="stExpander"] details { background: var(--ecf-surface) !important; border-color: var(--ecf-border) !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--ecf-ink) !important; }
[data-testid="stExpander"] summary { background: var(--ecf-surface) !important; }
[data-testid="stExpander"] summary:hover { background: var(--ecf-surface-2) !important; }
[data-testid="stProgressBarTrack"] { background: var(--ecf-track) !important; }
[data-testid="stElementToolbarButtonContainer"], [data-testid="stElementToolbar"] { background: var(--ecf-surface-2) !important; }
[data-testid="stVerticalBlockBorderWrapper"], .stVerticalBlock[class*="st-key-"][style*="border"] { border-color: var(--ecf-border) !important; }
.stTabs [data-baseweb="tab"] { color: var(--ecf-muted) !important; background: transparent !important; }
.stTabs [data-baseweb="tab"][aria-selected="true"] { color: var(--ecf-primary-ink) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: #5b8def !important; }
.stTabs [data-baseweb="tab-border"] { background: var(--ecf-border) !important; }

/* Sliders, toggles, checkboxes */
[data-testid="stSliderTickBarMin"], [data-testid="stSliderTickBarMax"], [data-testid="stSliderThumbValue"] { color: var(--ecf-ink-2) !important; }
[data-baseweb="checkbox"] span, label[data-baseweb="checkbox"] div { color: var(--ecf-ink); }

/* Alerts, toasts, tooltips, status, code */
[data-testid="stAlertContainer"] { background: var(--ecf-surface-2) !important; color: var(--ecf-ink) !important;
  border: 1px solid var(--ecf-border-strong); }
[data-testid="stAlertContentInfo"] *, [data-testid="stAlertContentWarning"] *, [data-testid="stAlertContentError"] *,
[data-testid="stAlertContentSuccess"] * { color: var(--ecf-ink) !important; }
[data-testid="stToast"] { background: var(--ecf-surface-3) !important; color: var(--ecf-ink) !important; }
[data-testid="stTooltipContent"], [data-baseweb="tooltip"] > div { background: var(--ecf-surface-3) !important; color: var(--ecf-ink) !important; }
.stApp code, [data-testid="stCode"] pre { background: var(--ecf-surface-2) !important; color: #c9d6ff !important; }
[data-testid="stCode"] pre * { color: inherit; }
.stDataFrame, [data-testid="stDataFrame"], [data-testid="stDataEditor"] { border-radius: 10px; overflow: hidden;
  border: 1px solid var(--ecf-border); }

/* Top navigation */
[data-testid="stTopNavLink"] span, [data-testid="stNavLink"] span { color: var(--ecf-ink-2) !important; }
[data-testid="stTopNavLink"][aria-current="page"] span { color: var(--ecf-ink) !important; }

::-webkit-scrollbar { width: 10px; height: 10px; } ::-webkit-scrollbar-thumb { background: #2a3858; border-radius: 10px; }
::-webkit-scrollbar-track { background: transparent; }
"""


def css(dark: bool = False) -> str:
    tokens = DARK if dark else LIGHT
    scheme = "dark" if dark else "light"
    root = f":root {{ color-scheme: {scheme}; {_vars(tokens, dark)} }}"
    return "<style>" + root + _BASE_CSS + (_DARK_WIDGETS if dark else "") + "</style>"


# Kept for backwards compatibility with earlier imports.
CSS = css(False)

# --------------------------------------------------------------------------- #
# Icons
# --------------------------------------------------------------------------- #

ICONS = {
    "functions": '<path d="M4 6h16M4 12h16M4 18h10"/>',
    "actors": '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
              '<path d="M23 21v-2a4 4 0 0 0-3-3.9"/><path d="M16 3.1a4 4 0 0 1 0 7.8"/>',
    "assumptions": '<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
    "failures": '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>'
                '<path d="M12 9v4"/><path d="M12 17h.01"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "flame": '<path d="M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1.1-2.1-.2-4 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 '
             '5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3.2.3 1.4 1.3 2.7 2.5 2.7z"/>',
    "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
    "layers": '<path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="m2 17 10 5 10-5"/><path d="m2 12 10 5 10-5"/>',
    "radar": '<path d="M19.1 4.9A10 10 0 1 0 22 12"/><path d="M16.2 7.8A6 6 0 1 0 18 12"/><circle cx="12" cy="12" r="2"/>'
             '<path d="m13.4 10.6 5.7-5.7"/>',
    "bug": '<rect x="8" y="6" width="8" height="14" rx="4"/><path d="m19 7-3 2"/><path d="m5 7 3 2"/><path d="m19 19-3-2"/>'
           '<path d="m5 19 3-2"/><path d="M20 13h-4"/><path d="M4 13h4"/><path d="m10 4 1 2"/><path d="m14 4-1 2"/>',
    "check": '<path d="M22 11.1V12a10 10 0 1 1-5.9-9.1"/><path d="M22 4 12 14l-3-3"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    "list": '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/>',
    "chart": '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
    "code": '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
}
_TONE_COLOR = {"critical": "#f04438", "warn": "#f79009", "good": "#12b76a", "info": "#2e90fa"}


def icon(name: str, color: str = PRIMARY, size: int = 18) -> str:
    return svg_img(f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2" '
                   f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>', size)


_LOGO_PATH = ('<path d="M9 3h6"/><path d="M10 3v6.5L4.6 18.4A1.7 1.7 0 0 0 6 21h12a1.7 1.7 0 0 0 1.4-2.6L14 9.5V3"/>'
              '<path d="M7.5 15h9"/>')


def _logo(size: int) -> str:
    return svg_img(f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" '
                   f'stroke-linecap="round" stroke-linejoin="round">{_LOGO_PATH}</svg>', size)


# --------------------------------------------------------------------------- #
# Components (return HTML strings)
# --------------------------------------------------------------------------- #


def section(title: str, eyebrow: str = "") -> str:
    eb = f'<p class="ecf-eyebrow" style="margin:0">{esc(eyebrow)}</p>' if eyebrow else ""
    return f'<div class="ecf-section ecf-anim"><span class="bar"></span><div>{eb}<h3>{esc(title)}</h3></div></div>'


def brand() -> str:
    return f'<div class="ecf-topbrand"><span class="mini">{_logo(16)}</span>EdgeCase Foundry</div>'


def hero(title: str = "EdgeCase Foundry",
         subtitle: str = "Turn a plain-English description of your software into prioritised, risk-scored "
                         "edge-case test cases in seconds.",
         badges: tuple[str, ...] = ("12 edge-case categories", "Likelihood × impact scoring",
                                    "CSV · PDF · Gherkin · Markdown", "Free & local LLMs")) -> str:
    b = "".join(f'<span class="ecf-badge">{esc(x)}</span>' for x in badges)
    return (
        '<section class="ecf-banner ecf-anim"><div class="ecf-hero"><div class="ecf-logo">' + _logo(30) + '</div><div>'
        f'<h1>{esc(title)}</h1><p>{esc(subtitle)}</p></div></div>'
        f'<div class="ecf-badges">{b}</div></section>'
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


def kpi_grid(cases: list[TestCase], index: int | None = None, index_label: str = "", reviewed_pct: int | None = None) -> str:
    total = len(cases) or 1
    counts = {lv.value: 0 for lv in RISK_ORDER}
    for c in cases:
        counts[c.risk_level.value] += 1
    cats = len({c.category for c in cases})
    cards = [
        f'<div class="ecf-kpi" role="listitem"><div class="ecf-kpi-label">Test cases</div>'
        f'<div class="ecf-kpi-value">{len(cases)}</div><div class="ecf-kpi-sub">across {cats} categories</div>'
        f'<div class="ecf-meter"><span style="width:{min(100, round(100 * cats / 12))}%"></span></div></div>'
    ]
    for level, n in counts.items():
        pct = round(100 * n / total)
        pulse = " pulse" if level == "Critical" and n else ""
        cards.append(
            f'<div class="ecf-kpi{pulse}" role="listitem" style="--kpi-accent:{RISK_DOT[level]}">'
            f'<div class="ecf-kpi-label">{risk_icon(level)}{level}</div>'
            f'<div class="ecf-kpi-value">{n}</div><div class="ecf-kpi-sub">{pct}% of cases</div>'
            f'<div class="ecf-meter"><span style="width:{pct}%"></span></div></div>'
        )
    if index is not None:
        accent = RISK_DOT["Critical" if index >= 60 else "High" if index >= 40 else "Medium" if index >= 20 else "Low"]
        cards.append(
            f'<div class="ecf-kpi wide-sm" role="listitem" style="--kpi-accent:{accent}"><div class="ecf-kpi-label">Risk index</div>'
            f'<div class="ecf-kpi-value">{index}<span style="font-size:1rem;color:var(--ecf-muted)">/100</span></div>'
            f'<div class="ecf-kpi-sub">{esc(index_label)}</div>'
            f'<div class="ecf-meter"><span style="width:{index}%"></span></div></div>'
        )
    if reviewed_pct is not None:
        cards.append(
            f'<div class="ecf-kpi" role="listitem" style="--kpi-accent:#7a5af8"><div class="ecf-kpi-label">Reviewed</div>'
            f'<div class="ecf-kpi-value">{reviewed_pct}%</div><div class="ecf-kpi-sub">status set on cases</div>'
            f'<div class="ecf-meter"><span style="width:{reviewed_pct}%"></span></div></div>'
        )
    return '<div class="ecf-kpis ecf-stagger" role="list">' + "".join(cards) + "</div>"


def insight_cards(items) -> str:
    cards = []
    for it in items:
        cards.append(
            f'<div class="ecf-insight t-{it.tone}"><div class="ico">{icon(it.icon, _TONE_COLOR[it.tone])}</div>'
            f'<h4>{esc(it.title)}</h4><p>{esc(it.text)}</p></div>'
        )
    return '<div class="ecf-insights ecf-stagger">' + "".join(cards) + "</div>"


def analysis_grid(cards: list[tuple[str, str, list[str]]]) -> str:
    html_cards = []
    for title, icon_name, items in cards:
        body = "".join(f"<li>{esc(i)}</li>" for i in items) or "<li>—</li>"
        html_cards.append(f'<div class="ecf-card"><h4>{icon(icon_name)}{esc(title)}</h4><ul>{body}</ul></div>')
    return '<div class="ecf-grid2 ecf-stagger">' + "".join(html_cards) + "</div>"


def analysis_card(title: str, icon_svg: str, items: list[str]) -> str:
    body = "".join(f"<li>{esc(i)}</li>" for i in items) or "<li>—</li>"
    return f'<div class="ecf-card"><h4>{icon_svg}{esc(title)}</h4><ul>{body}</ul></div>'


def case_header(tc: TestCase) -> str:
    level = tc.risk_level.value
    status_tone = {"Approved": "good", "Executed - Pass": "good", "Executed - Fail": "bad"}.get(
        tc.status, "blue" if tc.status != "New" else "neutral")
    pct = round(100 * tc.risk_score / 25)
    return (
        '<div class="ecf-case-head"><p class="ecf-case-title">'
        f'<span class="ecf-case-id">{esc(tc.id)}</span>{esc(tc.title)}</p>{risk_pill(level, tc.risk_score)}</div>'
        '<div class="ecf-chiprow ecf-case-meta">'
        f'{chip(tc.category.value)}{chip(f"Likelihood {tc.likelihood}/5")}{chip(f"Impact {tc.impact}/5")}'
        f'{chip(tc.status, status_tone)}{"" if tc.include else chip("Excluded from export", "missing")}</div>'
        f'<p class="ecf-case-scenario">{esc(tc.scenario)}</p>'
        f'<div class="ecf-scorebar" title="Risk score {tc.risk_score}/25"><span style="width:{pct}%;'
        f'background:{RISK_DOT[level]}"></span></div>'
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


def _feature(icon_name: str, title: str, text: str) -> str:
    return f'<div class="ecf-feature"><div class="ico">{icon(icon_name, size=20)}</div><h4>{title}</h4><p>{text}</p></div>'


def empty_state() -> str:
    return '<div class="ecf-features ecf-stagger">' + "".join([
        _feature("search", "Find hidden failure points",
                 "Network drops, double submissions, race conditions, deadlines, invalid input and more."),
        _feature("layers", "Prioritised by risk", "Every case gets a likelihood × impact score so you test what matters first."),
        _feature("list", "Ready-to-run test cases", "Preconditions, steps, input, expected result and a suggested fix."),
        _feature("chart", "Interactive dashboard", "Risk gauge, heatmaps, coverage radar, drill-down charts and insights."),
        _feature("radar", "Close coverage gaps", "See which categories have no cases and generate more with one click."),
        _feature("download", "Export anywhere", "PDF test plan, CSV for test tools, Gherkin feature files, Markdown or JSON."),
    ]) + "</div>"


def how_it_works() -> str:
    steps = [
        ("Describe the system", "A few sentences on what it does, who uses it, inputs, devices, limits and services."),
        ("AI drafts edge cases", "The model analyses the system and writes scenarios across 12 failure categories."),
        ("Validated and scored", "Output is checked, de-duplicated and scored with a fixed likelihood × impact rubric."),
        ("Review and export", "Filter, set a status, add notes, then export to PDF, CSV, Gherkin or Markdown."),
    ]
    return '<div class="ecf-how ecf-stagger">' + "".join(f"<div><h4>{t}</h4><p>{d}</p></div>" for t, d in steps) + "</div>"


CATEGORY_HELP = {
    "Invalid Input": "Wrong type, format, empty, too long, special characters.",
    "Boundary Values": "Exactly at, just below and just above every limit.",
    "Network Failure": "Offline, slow, timeouts, drops mid-request.",
    "Duplicate Submission": "Double taps, retries, back button, resubmits.",
    "Concurrency": "Two users or devices acting on the same thing at once.",
    "Unexpected User Action": "Closing the app, refreshing, skipping steps.",
    "Security & Access": "Wrong role, expired session, tampered IDs, injection.",
    "Data Integrity": "Partial writes, lost updates, inconsistent records.",
    "Time & Date": "Deadlines, time zones, DST, clock drift, leap days.",
    "Performance & Load": "Peaks, large files, many records, slow devices.",
    "External Dependency": "Payment, email, SMS or API provider fails or lags.",
    "Device & Environment": "Hardware faults, low battery, old browsers, small screens.",
}


def category_tiles() -> str:
    return '<div class="ecf-cats ecf-stagger">' + "".join(
        f'<div class="ecf-cat"><b>{esc(k)}</b><span>{esc(v)}</span></div>' for k, v in CATEGORY_HELP.items()
    ) + "</div>"


def run_row(r: dict, current: bool = False) -> str:
    total = max(1, r["total"])
    segs = "".join(f'<span style="width:{100 * r[lv] / total:.1f}%;background:{RISK_DOT[lv]}" title="{lv}: {r[lv]}"></span>'
                   for lv in ("Critical", "High", "Medium", "Low") if r[lv])
    tag = chip("Open now", "blue") if current else ""
    return (f'<div class="ecf-run"><div><b>#{r["id"]} · {esc(r["system_name"])}</b> {tag}<br>'
            f'<small>{r["total"]} cases · avg score {r["avg_score"]}/25 · {r["reviewed"]} reviewed</small></div>'
            f'<div class="ecf-stackbar" role="img" aria-label="Critical {r["Critical"]}, High {r["High"]}, '
            f'Medium {r["Medium"]}, Low {r["Low"]}">{segs}</div></div>')


def scale_table(scale: dict[int, str]) -> str:
    rows = []
    for value, text in scale.items():
        name, _, meaning = text.partition(" - ")
        rows.append(f'<tr><td><span class="ecf-num">{value}</span></td><td><b>{esc(name)}</b><br>'
                    f'<span class="ecf-muted">{esc(meaning)}</span></td></tr>')
    return '<table class="ecf-table ecf-anim"><tbody>' + "".join(rows) + "</tbody></table>"


def status_badge(kind: str, text: str) -> str:
    return f'<div class="ecf-status {kind}" role="status"><span class="ecf-dot"></span>{esc(text)}</div>'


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
