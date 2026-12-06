"""Derived metrics and plain-language insights for a test plan.

Everything here is computed from the validated test cases, never from the model directly.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .models import RISK_ORDER, Category, TestCase

REVIEWED = {"Reviewed", "Approved", "Rejected", "Executed - Pass", "Executed - Fail"}
EXECUTED = {"Executed - Pass", "Executed - Fail"}


def risk_index(cases: list[TestCase]) -> int:
    """0-100: average risk score as a share of the maximum (25)."""
    if not cases:
        return 0
    return round(100 * sum(c.risk_score for c in cases) / (25 * len(cases)))


def risk_index_label(index: int) -> str:
    if index >= 60:
        return "Severe"
    if index >= 40:
        return "Elevated"
    if index >= 20:
        return "Moderate"
    return "Low"


def review_progress(cases: list[TestCase]) -> dict[str, int]:
    total = len(cases)
    reviewed = sum(c.status in REVIEWED for c in cases)
    executed = sum(c.status in EXECUTED for c in cases)
    passed = sum(c.status == "Executed - Pass" for c in cases)
    return {
        "total": total, "reviewed": reviewed, "executed": executed, "passed": passed,
        "failed": executed - passed,
        "reviewed_pct": round(100 * reviewed / total) if total else 0,
        "executed_pct": round(100 * executed / total) if total else 0,
    }


def coverage_gaps(cases: list[TestCase], requested: list[Category] | None = None) -> list[Category]:
    """Requested categories with no test case at all."""
    present = {c.category for c in cases}
    return [cat for cat in (requested or list(Category)) if cat not in present]


@dataclass(frozen=True)
class Insight:
    tone: str  # "critical" | "warn" | "good" | "info"
    icon: str  # key in ui.ICONS
    title: str
    text: str


def insights(cases: list[TestCase], requested: list[Category] | None = None) -> list[Insight]:
    if not cases:
        return []
    out: list[Insight] = []
    levels = Counter(c.risk_level.value for c in cases)
    severe = levels["Critical"] + levels["High"]
    share = round(100 * severe / len(cases))

    top = min(cases, key=lambda c: (RISK_ORDER.index(c.risk_level), -c.risk_score))
    out.append(Insight("critical" if top.risk_level.value == "Critical" else "warn", "target", "Test this first",
                       f"{top.id} · {top.title} (score {top.risk_score}/25)."))

    if share >= 50:
        out.append(Insight("critical", "flame", f"{share}% rated High or Critical",
                           "Most scenarios could cause serious harm. Plan time for fixes, not only testing."))
    elif severe:
        out.append(Insight("warn", "flame", f"{severe} High or Critical case{'s' if severe != 1 else ''}",
                           f"{share}% of the plan. Run these before release."))
    else:
        out.append(Insight("good", "shield", "No High or Critical cases",
                           "Every scenario found is Medium or Low risk."))

    cats = Counter(c.category.value for c in cases)
    busiest, n = cats.most_common(1)[0]
    out.append(Insight("info", "layers", f"Hotspot: {busiest}",
                       f"{n} of {len(cases)} cases. This area has the most ways to fail."))

    gaps = coverage_gaps(cases, requested)
    if gaps:
        names = ", ".join(g.value for g in gaps[:3]) + (f" and {len(gaps) - 3} more" if len(gaps) > 3 else "")
        out.append(Insight("warn", "radar", f"{len(gaps)} categor{'ies' if len(gaps) != 1 else 'y'} not covered",
                           f"{names}. Generate more cases for these below."))
    else:
        out.append(Insight("good", "radar", "Every requested category covered",
                           f"{len(cats)} categories have at least one case."))

    p = review_progress(cases)
    if p["failed"]:
        out.append(Insight("critical", "bug", f"{p['failed']} case{'s' if p['failed'] != 1 else ''} failed",
                           "Executed cases marked as failing. Log defects and retest after the fix."))
    elif p["reviewed"] == 0:
        out.append(Insight("info", "check", "Not reviewed yet",
                           "Set a status on each case as you review it to track progress here."))
    else:
        out.append(Insight("good", "check", f"{p['reviewed_pct']}% reviewed",
                           f"{p['reviewed']} of {p['total']} cases reviewed, {p['executed']} executed."))
    return out
