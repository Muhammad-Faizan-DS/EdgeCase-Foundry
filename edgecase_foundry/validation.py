"""Turn raw model output into validated, de-duplicated, risk-scored test cases."""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher

from pydantic import ValidationError

from . import risk
from .models import RISK_ORDER, LLMGeneration, LLMTestCase, TestCase

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


class OutputParseError(ValueError):
    """Raised when model output cannot be turned into an :class:`LLMGeneration`."""


def extract_json(text: str) -> dict:
    """Pull the first JSON object out of a model reply (handles code fences / chatter)."""
    if not text or not text.strip():
        raise OutputParseError("The model returned an empty response.")
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for candidate in candidates:
        candidate = candidate.strip()
        start, end = candidate.find("{"), candidate.rfind("}")
        if start == -1 or end <= start:
            continue
        snippet = candidate[start : end + 1]
        for attempt in (snippet, re.sub(r",\s*([}\]])", r"\1", snippet)):  # trailing commas
            try:
                data = json.loads(attempt)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                return data
    raise OutputParseError("Could not find a valid JSON object in the model response.")


def parse_generation(data: dict | str) -> tuple[LLMGeneration, list[str]]:
    """Validate a JSON payload. Individually broken test cases are dropped, not fatal."""
    if isinstance(data, str):
        data = extract_json(data)
    warnings: list[str] = []
    raw_cases = data.get("test_cases") or data.get("testCases") or data.get("cases") or []
    if not isinstance(raw_cases, list):
        raise OutputParseError("'test_cases' must be a list.")
    good: list[dict] = []
    for i, raw in enumerate(raw_cases, start=1):
        try:
            good.append(LLMTestCase.model_validate(raw).model_dump())
        except ValidationError as exc:
            missing = sorted({str(e["loc"][0]) for e in exc.errors() if e.get("loc")})
            warnings.append(f"Dropped test case #{i}: missing/invalid fields {', '.join(missing)}.")
    try:
        gen = LLMGeneration.model_validate({"analysis": data.get("analysis", {}), "test_cases": good})
    except ValidationError as exc:
        raise OutputParseError(f"System analysis is malformed: {exc.errors()[0]['msg']}") from exc
    if not gen.test_cases:
        raise OutputParseError("The model response contained no usable test cases.")
    return gen, warnings


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower())


def is_duplicate(a: LLMTestCase, b: LLMTestCase, threshold: float = 0.82) -> bool:
    if _norm(a.title) == _norm(b.title):
        return True
    ratio = SequenceMatcher(None, _norm(a.title + " " + a.scenario), _norm(b.title + " " + b.scenario)).ratio()
    return ratio >= threshold


def deduplicate(cases: list[LLMTestCase]) -> tuple[list[LLMTestCase], int]:
    kept: list[LLMTestCase] = []
    for case in cases:
        if not any(is_duplicate(case, k) for k in kept):
            kept.append(case)
    return kept, len(cases) - len(kept)


def quality_issues(case: LLMTestCase) -> list[str]:
    issues = []
    if len(case.test_steps) < 2:
        issues.append("fewer than 2 test steps")
    if len(case.expected_result) < 15:
        issues.append("vague expected result")
    if len(case.scenario) < 15:
        issues.append("very short scenario")
    return issues


def enrich(cases: list[LLMTestCase]) -> list[TestCase]:
    """Attach IDs and rubric-based risk, then sort by risk (highest first)."""
    enriched = [
        TestCase(
            **c.model_dump(),
            id="",
            risk_score=risk.score(c.likelihood, c.impact),
            risk_level=risk.classify(c.likelihood, c.impact, c.category),
        )
        for c in cases
    ]
    enriched.sort(key=lambda t: (RISK_ORDER.index(t.risk_level), -t.risk_score, t.category.value))
    for i, tc in enumerate(enriched, start=1):
        tc.id = f"TC-{i:03d}"
    return enriched


def finalize(gen: LLMGeneration, max_cases: int) -> tuple[list[TestCase], list[str]]:
    warnings: list[str] = []
    cases, removed = deduplicate(gen.test_cases)
    if removed:
        warnings.append(f"Removed {removed} near-duplicate test case(s).")
    for c in cases:
        issues = quality_issues(c)
        if issues:
            warnings.append(f"'{c.title}': {', '.join(issues)} - review before use.")
    enriched = enrich(cases)
    if len(enriched) > max_cases:
        warnings.append(f"Model returned {len(enriched)} cases; kept the {max_cases} highest-risk.")
        enriched = enriched[:max_cases]
        for i, tc in enumerate(enriched, start=1):
            tc.id = f"TC-{i:03d}"
    return enriched, warnings
