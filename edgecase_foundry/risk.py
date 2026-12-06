"""Deterministic risk rubric.

The language model only estimates *likelihood* and *impact* (1-5 each).
The score and level are computed here so the classification is consistent
and explainable, regardless of which model produced the case.

    risk_score = likelihood x impact            (1 .. 25)

    Critical : score >= 15, or impact == 5 and likelihood >= 3
    High     : score >= 10, or impact == 5
    Medium   : score >= 5
    Low      : otherwise

Security and data-integrity cases with impact >= 4 are never rated below High,
because their consequences tend to be underestimated.
"""

from __future__ import annotations

from .models import Category, RiskLevel

RUBRIC_TABLE = [
    ("Critical", "Score ≥ 15, or impact 5 with likelihood ≥ 3", "Fix before release; test first."),
    ("High", "Score 10–14, or any impact-5 case", "Must be tested in this cycle."),
    ("Medium", "Score 5–9", "Test when time allows; monitor."),
    ("Low", "Score 1–4", "Document; test opportunistically."),
]

LIKELIHOOD_SCALE = {
    1: "Rare - needs an unusual combination of events",
    2: "Unlikely - happens occasionally",
    3: "Possible - will happen to some users",
    4: "Likely - happens regularly in normal use",
    5: "Almost certain - happens daily at scale",
}

IMPACT_SCALE = {
    1: "Cosmetic - minor annoyance, no data affected",
    2: "Minor - workaround exists, no data loss",
    3: "Moderate - feature fails, user must retry or get help",
    4: "Major - wrong data recorded, money/time lost, many users affected",
    5: "Severe - data loss, security breach, legal/financial harm or outage",
}

_SENSITIVE = {Category.SECURITY, Category.DATA_INTEGRITY}


def score(likelihood: int, impact: int) -> int:
    return int(likelihood) * int(impact)


def classify(likelihood: int, impact: int, category: Category | None = None) -> RiskLevel:
    s = score(likelihood, impact)
    if s >= 15 or (impact == 5 and likelihood >= 3):
        level = RiskLevel.CRITICAL
    elif s >= 10 or impact == 5:
        level = RiskLevel.HIGH
    elif s >= 5:
        level = RiskLevel.MEDIUM
    else:
        level = RiskLevel.LOW
    if category in _SENSITIVE and impact >= 4 and level in (RiskLevel.LOW, RiskLevel.MEDIUM):
        level = RiskLevel.HIGH
    return level
