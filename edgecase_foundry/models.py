"""Pydantic data models shared across the application.

Two layers of models exist:

* ``LLM*`` models describe exactly what the language model is asked to return.
  They are deliberately lenient (values are normalised and clamped) because
  model output is never perfectly reliable.
* ``TestCase`` / ``GenerationReport`` are the enriched, validated records used
  by the dashboard, exports and history. Risk score and level are computed by
  the deterministic rubric in :mod:`edgecase_foundry.risk`, never trusted from
  the model.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class Category(str, Enum):
    INVALID_INPUT = "Invalid Input"
    BOUNDARY = "Boundary Values"
    NETWORK = "Network Failure"
    DUPLICATE = "Duplicate Submission"
    CONCURRENCY = "Concurrency"
    UNEXPECTED_ACTION = "Unexpected User Action"
    SECURITY = "Security & Access"
    DATA_INTEGRITY = "Data Integrity"
    TIME_DATE = "Time & Date"
    PERFORMANCE = "Performance & Load"
    INTEGRATION = "External Dependency"
    HARDWARE = "Device & Environment"


class RiskLevel(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


RISK_ORDER = [RiskLevel.CRITICAL, RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]

# Aliases the model (or a human) might use for each category.
_CATEGORY_ALIASES: dict[str, Category] = {
    "invalid": Category.INVALID_INPUT,
    "input": Category.INVALID_INPUT,
    "validation": Category.INVALID_INPUT,
    "boundary": Category.BOUNDARY,
    "limit": Category.BOUNDARY,
    "edge value": Category.BOUNDARY,
    "network": Category.NETWORK,
    "connectivity": Category.NETWORK,
    "offline": Category.NETWORK,
    "timeout": Category.NETWORK,
    "duplicate": Category.DUPLICATE,
    "idempoten": Category.DUPLICATE,
    "concurren": Category.CONCURRENCY,
    "race": Category.CONCURRENCY,
    "simultaneous": Category.CONCURRENCY,
    "parallel": Category.CONCURRENCY,
    "user action": Category.UNEXPECTED_ACTION,
    "unexpected": Category.UNEXPECTED_ACTION,
    "usability": Category.UNEXPECTED_ACTION,
    "navigation": Category.UNEXPECTED_ACTION,
    "security": Category.SECURITY,
    "auth": Category.SECURITY,
    "permission": Category.SECURITY,
    "access": Category.SECURITY,
    "injection": Category.SECURITY,
    "integrity": Category.DATA_INTEGRITY,
    "data": Category.DATA_INTEGRITY,
    "consisten": Category.DATA_INTEGRITY,
    "time": Category.TIME_DATE,
    "date": Category.TIME_DATE,
    "deadline": Category.TIME_DATE,
    "timezone": Category.TIME_DATE,
    "performance": Category.PERFORMANCE,
    "load": Category.PERFORMANCE,
    "scal": Category.PERFORMANCE,
    "stress": Category.PERFORMANCE,
    "external": Category.INTEGRATION,
    "integration": Category.INTEGRATION,
    "third": Category.INTEGRATION,
    "dependency": Category.INTEGRATION,
    "api": Category.INTEGRATION,
    "device": Category.HARDWARE,
    "hardware": Category.HARDWARE,
    "environment": Category.HARDWARE,
    "browser": Category.HARDWARE,
    "power": Category.HARDWARE,
}


def normalize_category(value: Any) -> Category:
    """Map free-text category labels onto the fixed :class:`Category` set."""
    if isinstance(value, Category):
        return value
    text = str(value or "").strip()
    for cat in Category:
        if text.lower() == cat.value.lower() or text.lower() == cat.name.lower():
            return cat
    lowered = text.lower()
    for alias, cat in _CATEGORY_ALIASES.items():
        if alias in lowered:
            return cat
    return Category.UNEXPECTED_ACTION


def _clamp_1_5(value: Any) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return 3
    return max(1, min(5, number))


_LIST_PREFIX = re.compile(r"^\s*(?:[-*•]|\d+[.)]|step\s*\d+[:.)]?)\s*", re.IGNORECASE)


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = value.splitlines() if "\n" in value else re.split(r"(?:^|\s)(?=\d+[.)]\s)", value)
    else:
        items = [str(v) for v in value]
    cleaned = [_LIST_PREFIX.sub("", item).strip() for item in items]
    return [c for c in cleaned if c]


# --------------------------------------------------------------------------- #
# What the LLM returns
# --------------------------------------------------------------------------- #


class LLMSystemAnalysis(BaseModel):
    system_name: str = Field(description="Short name for the described system")
    summary: str = Field(description="One or two sentence summary of what the system does")
    main_functions: list[str] = Field(description="Core functions / user-facing features")
    actors: list[str] = Field(description="Users, devices or external systems that interact with it")
    assumptions: list[str] = Field(description="Implicit assumptions the description relies on")
    failure_points: list[str] = Field(description="Likely weak spots where things could go wrong")

    @field_validator("main_functions", "actors", "assumptions", "failure_points", mode="before")
    @classmethod
    def _lists(cls, v: Any) -> list[str]:
        return _as_str_list(v)


class LLMTestCase(BaseModel):
    title: str = Field(description="Short, specific name of the edge case")
    scenario: str = Field(description="Description of the unusual situation")
    category: Category = Field(description="Edge-case category")
    preconditions: list[str] = Field(description="State that must hold before the test starts")
    test_steps: list[str] = Field(
        description="3-6 ordered steps, one action each: set up the condition, trigger it, then verify the outcome"
    )
    input_data: str = Field(description="Specific inputs / conditions to use")
    expected_result: str = Field(
        description="What a CORRECT system does (the pass condition) - never describe the bug or failure"
    )
    suggested_improvement: str = Field(description="Design or code change that prevents the failure")
    likelihood: int = Field(description="1 (rare) to 5 (very likely) that this happens in real use")
    impact: int = Field(description="1 (cosmetic) to 5 (data loss, security breach or outage) if mishandled")
    risk_rationale: str = Field(description="One sentence justifying likelihood and impact")

    @field_validator("category", mode="before")
    @classmethod
    def _cat(cls, v: Any) -> Category:
        return normalize_category(v)

    @field_validator("likelihood", "impact", mode="before")
    @classmethod
    def _clamp(cls, v: Any) -> int:
        return _clamp_1_5(v)

    @field_validator("preconditions", "test_steps", mode="before")
    @classmethod
    def _lists(cls, v: Any) -> list[str]:
        return _as_str_list(v)

    @field_validator("input_data", mode="before")
    @classmethod
    def _input(cls, v: Any) -> str:
        if isinstance(v, (list, tuple)):
            return "; ".join(str(x) for x in v)
        if isinstance(v, dict):
            return "; ".join(f"{k}: {val}" for k, val in v.items())
        return str(v or "")


class LLMGeneration(BaseModel):
    analysis: LLMSystemAnalysis
    test_cases: list[LLMTestCase]


# --------------------------------------------------------------------------- #
# Enriched application records
# --------------------------------------------------------------------------- #


class TestCase(LLMTestCase):
    __test__ = False  # stop pytest collecting this class

    id: str
    risk_score: int
    risk_level: RiskLevel
    status: str = "New"
    include: bool = True
    notes: str = ""


class GenerationSettings(BaseModel):
    provider: str = "demo"
    model: str = ""
    num_cases: int = 12
    categories: list[Category] = Field(default_factory=lambda: list(Category))
    domain_hint: str = ""
    temperature: float = 0.4


class GenerationReport(BaseModel):
    description: str
    analysis: LLMSystemAnalysis
    test_cases: list[TestCase]
    settings: GenerationSettings
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    warnings: list[str] = Field(default_factory=list)
    run_id: int | None = None
