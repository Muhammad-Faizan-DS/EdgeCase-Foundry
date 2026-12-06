"""Formatted PDF report generation with ReportLab."""

from __future__ import annotations

import io
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import HorizontalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from . import risk
from .models import RISK_ORDER, GenerationReport, TestCase
from .theme import INK, INK_SECONDARY, RISK_COLORS, RISK_TEXT_ON_FILL

# Unicode font so names like "Zoë" or "محمد" don't render as boxes; falls back to Helvetica.
_FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts"), Path("C:/Windows/Fonts")]


def _register_fonts() -> tuple[str, str]:
    for d in _FONT_DIRS:
        regular, bold = d / "DejaVuSans.ttf", d / "DejaVuSans-Bold.ttf"
        if regular.exists() and bold.exists():
            try:
                pdfmetrics.registerFont(TTFont("ECF", str(regular)))
                pdfmetrics.registerFont(TTFont("ECF-Bold", str(bold)))
                return "ECF", "ECF-Bold"
            except Exception:  # pragma: no cover - font problems shouldn't kill export
                break
    return "Helvetica", "Helvetica-Bold"


FONT, FONT_BOLD = _register_fonts()


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    ink, ink2 = colors.HexColor(INK), colors.HexColor(INK_SECONDARY)
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName=FONT_BOLD, fontSize=22, leading=26, textColor=ink),
        "subtitle": ParagraphStyle("st", parent=base["Normal"], fontName=FONT, fontSize=11, textColor=ink2, alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName=FONT_BOLD, fontSize=15, spaceBefore=10, textColor=ink),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName=FONT_BOLD, fontSize=12, spaceBefore=4, spaceAfter=2, textColor=ink),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName=FONT, fontSize=9.5, leading=13, textColor=ink),
        "small": ParagraphStyle("s", parent=base["BodyText"], fontName=FONT, fontSize=8, leading=10, textColor=ink2),
        "label": ParagraphStyle("l", parent=base["BodyText"], fontName=FONT_BOLD, fontSize=9, leading=12, textColor=ink),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontName=FONT, fontSize=8.5, leading=11, textColor=ink),
    }


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _bullets(items: list[str], style: ParagraphStyle, numbered: bool = False) -> ListFlowable:
    return ListFlowable(
        [ListItem(_p(i, style), leftIndent=12) for i in items] or [ListItem(_p("—", style))],
        bulletType="1" if numbered else "bullet", start="1" if numbered else None,
        bulletFormat="%s." if numbered else None,
        leftIndent=12, bulletFontName=FONT, bulletFontSize=8,
    )


def _grid_style(header_bg: str = "#f2f2f2") -> list:
    return [
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#e7e7e7")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]


def _risk_chart(cases: list[TestCase]) -> Drawing:
    counts = Counter(c.risk_level for c in cases)
    levels = list(reversed(RISK_ORDER))  # chart draws bottom-up; Critical ends on top
    values = [counts.get(lv, 0) for lv in levels]
    d = Drawing(170 * mm, 42 * mm)
    chart = HorizontalBarChart()
    chart.x, chart.y, chart.width, chart.height = 22 * mm, 4 * mm, 130 * mm, 34 * mm
    chart.data = [values]
    chart.categoryAxis.categoryNames = [lv.value for lv in levels]
    chart.categoryAxis.labels.fontName = FONT
    chart.categoryAxis.labels.fontSize = 8
    chart.categoryAxis.strokeColor = colors.HexColor("#c2c2c2")
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(values + [1]) + 1
    chart.valueAxis.valueStep = 1 if max(values + [1]) <= 10 else 2
    chart.valueAxis.labels.fontName = FONT
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.strokeColor = colors.HexColor("#c2c2c2")
    chart.valueAxis.visibleGrid = True
    chart.valueAxis.gridStrokeColor = colors.HexColor("#e7e7e7")
    chart.barWidth = 6 * mm
    chart.bars.strokeColor = None
    for i, lv in enumerate(levels):
        chart.bars[(0, i)].fillColor = colors.HexColor(RISK_COLORS[lv.value])
    d.add(chart)
    # Direct value labels at bar ends (text ink, not series colour).
    vmax = chart.valueAxis.valueMax
    step = chart.height / len(levels)
    for i, v in enumerate(values):
        x = chart.x + chart.width * v / vmax + 2
        y = chart.y + step * i + step / 2 - 3
        d.add(String(x, y, str(v), fontName=FONT_BOLD, fontSize=8, fillColor=colors.HexColor(INK)))
    return d


def _case_block(tc: TestCase, st: dict) -> KeepTogether:
    fill = RISK_COLORS[tc.risk_level.value]
    badge = Table(
        [[f"{tc.risk_level.value.upper()}  ·  score {tc.risk_score}"]],
        style=[
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(fill)),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(RISK_TEXT_ON_FILL[tc.risk_level.value])),
            ("FONTNAME", (0, 0), (-1, -1), FONT_BOLD), ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ],
    )
    header = Table(
        [[_p(f"{tc.id}  {tc.title}", st["h2"]), badge]], colWidths=[130 * mm, 40 * mm],
        style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, 0), 0)],
    )
    meta = _p(f"Category: {tc.category.value}   ·   Likelihood {tc.likelihood}/5   ·   Impact {tc.impact}/5"
              f"   ·   Status: {tc.status}", st["small"])
    rows = [
        ("Scenario", _p(tc.scenario, st["cell"])),
        ("Preconditions", _bullets(tc.preconditions, st["cell"])),
        ("Test steps", _bullets(tc.test_steps, st["cell"], numbered=True)),
        ("Input / condition", _p(tc.input_data, st["cell"])),
        ("Expected result", _p(tc.expected_result, st["cell"])),
        ("Suggested improvement", _p(tc.suggested_improvement, st["cell"])),
        ("Risk rationale", _p(tc.risk_rationale, st["cell"])),
    ]
    if tc.notes:
        rows.append(("Reviewer notes", _p(tc.notes, st["cell"])))
    body = Table(
        [[_p(k, st["label"]), v] for k, v in rows], colWidths=[36 * mm, 134 * mm],
        style=[
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#e7e7e7")),
            ("LINEBEFORE", (0, 0), (0, -1), 2.5, colors.HexColor(fill)),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ],
    )
    return KeepTogether([header, meta, Spacer(1, 3), body, Spacer(1, 10)])


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(colors.HexColor(INK_SECONDARY))
    canvas.drawString(20 * mm, 10 * mm, "EdgeCase Foundry — AI-generated test plan. Review before use.")
    canvas.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(report: GenerationReport, cases: list[TestCase] | None = None) -> bytes:
    cases = report.test_cases if cases is None else cases
    st = _styles()
    a = report.analysis
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
        title=f"Edge-case test plan - {a.system_name}", author="EdgeCase Foundry",
    )
    counts = Counter(c.risk_level for c in cases)
    story: list = [
        _p("Edge-Case Test Plan", st["title"]),
        _p(a.system_name, st["subtitle"]),
        _p(f"Generated {report.created_at:%d %b %Y %H:%M} UTC · {report.settings.provider} / {report.settings.model}"
           f" · {len(cases)} test cases", st["subtitle"]),
        Spacer(1, 10),
        _p("1. System analysis", st["h1"]),
        _p(a.summary, st["body"]),
        Spacer(1, 4),
    ]
    analysis_rows = [
        ["Main functions", _bullets(a.main_functions, st["cell"])],
        ["Actors", _p(", ".join(a.actors), st["cell"])],
        ["Assumptions", _bullets(a.assumptions, st["cell"])],
        ["Likely failure points", _bullets(a.failure_points, st["cell"])],
    ]
    story.append(Table(analysis_rows, colWidths=[38 * mm, 132 * mm],
                       style=_grid_style()[1:] + [("FONTNAME", (0, 0), (0, -1), FONT_BOLD)]))

    story += [_p("2. Risk summary", st["h1"])]
    summary = [["Risk level", "Cases", "Meaning", "Action"]] + [
        [lv, str(counts.get(next(r for r in RISK_ORDER if r.value == lv), 0)), _p(rule, st["cell"]), _p(act, st["cell"])]
        for lv, rule, act in risk.RUBRIC_TABLE
    ]
    t = Table(summary, colWidths=[24 * mm, 14 * mm, 70 * mm, 62 * mm], style=_grid_style())
    for i, (lv, _, _) in enumerate(risk.RUBRIC_TABLE, start=1):
        t.setStyle([("LINEBEFORE", (0, i), (0, i), 4, colors.HexColor(RISK_COLORS[lv]))])
    story += [t, Spacer(1, 6), _risk_chart(cases), Spacer(1, 4)]

    cat_counts = Counter(c.category.value for c in cases)
    cat_rows = [["Category", "Cases", "Highest risk"]] + [
        [cat, str(n), min((c.risk_level for c in cases if c.category.value == cat), key=RISK_ORDER.index).value]
        for cat, n in cat_counts.most_common()
    ]
    story += [_p("Cases by category", st["h2"]), Table(cat_rows, colWidths=[80 * mm, 20 * mm, 40 * mm], style=_grid_style())]

    story += [_p("3. Test case index", st["h1"])]
    idx = [["ID", "Title", "Category", "Risk"]] + [
        [c.id, _p(c.title, st["cell"]), c.category.value, f"{c.risk_level.value} ({c.risk_score})"] for c in cases
    ]
    story.append(Table(idx, colWidths=[16 * mm, 84 * mm, 40 * mm, 30 * mm], style=_grid_style(), repeatRows=1))

    story += [PageBreak(), _p("4. Detailed test cases", st["h1"])]
    story += [_case_block(c, st) for c in cases]

    story += [_p("Appendix: risk scoring rubric", st["h1"]),
              _p("Risk score = likelihood × impact (1–25). Levels are assigned by fixed rules so results are "
                 "consistent across models. Security and data-integrity cases with impact ≥ 4 are rated at least High.",
                 st["body"])]
    scale_rows = [["Value", "Likelihood", "Impact"]] + [
        [str(k), _p(risk.LIKELIHOOD_SCALE[k], st["cell"]), _p(risk.IMPACT_SCALE[k], st["cell"])] for k in range(1, 6)
    ]
    story.append(Table(scale_rows, colWidths=[14 * mm, 78 * mm, 78 * mm], style=_grid_style()))
    if report.warnings:
        story += [_p("Generation notes", st["h2"]), _bullets(report.warnings, st["small"])]

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
