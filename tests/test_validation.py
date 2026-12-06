import json

import pytest

from edgecase_foundry.models import Category, LLMGeneration, RiskLevel, normalize_category
from edgecase_foundry.validation import OutputParseError, extract_json, finalize, parse_generation

from .conftest import llm_case, llm_payload


def test_extract_json_from_fenced_chatter():
    text = "Sure! Here you go:\n```json\n" + json.dumps({"a": 1}) + "\n```\nHope that helps."
    assert extract_json(text) == {"a": 1}


def test_extract_json_tolerates_trailing_commas():
    assert extract_json('{"a": [1, 2,],}') == {"a": [1, 2]}


def test_extract_json_errors():
    with pytest.raises(OutputParseError):
        extract_json("no json here")
    with pytest.raises(OutputParseError):
        extract_json("")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Race condition", Category.CONCURRENCY), ("network failure", Category.NETWORK),
     ("BOUNDARY", Category.BOUNDARY), ("Security & Access", Category.SECURITY), ("???", Category.UNEXPECTED_ACTION)],
)
def test_normalize_category(raw, expected):
    assert normalize_category(raw) == expected


def test_lenient_field_coercion():
    payload = llm_payload([llm_case(likelihood="9", impact=0, test_steps="1. a\n2. b", input_data=["x", "y"])])
    gen, warnings = parse_generation(payload)
    case = gen.test_cases[0]
    assert (case.likelihood, case.impact) == (5, 1)
    assert case.test_steps == ["a", "b"]
    assert case.input_data == "x; y"
    assert warnings == []


def test_bad_case_dropped_with_warning():
    bad = llm_case()
    del bad["expected_result"]
    gen, warnings = parse_generation(llm_payload([llm_case(), bad]))
    assert len(gen.test_cases) == 1
    assert "expected_result" in warnings[0]


def test_no_usable_cases_is_error():
    with pytest.raises(OutputParseError):
        parse_generation(llm_payload([{"title": "only a title"}]))


def test_finalize_dedupes_scores_sorts_and_caps():
    cases = [
        llm_case(title="Low one", scenario="Rare cosmetic glitch in footer text", likelihood=1, impact=1,
                 category="Invalid Input"),
        llm_case(),
        llm_case(title="Card scanned twice!"),  # duplicate title
        llm_case(title="Server outage during scanning", scenario="Backend database goes down for an hour",
                 likelihood=3, impact=5, category="Network"),
    ]
    gen = LLMGeneration.model_validate(llm_payload(cases))
    final, warnings = finalize(gen, max_cases=2)
    assert [c.id for c in final] == ["TC-001", "TC-002"]
    assert final[0].risk_level == RiskLevel.CRITICAL and final[0].risk_score == 15
    assert any("near-duplicate" in w for w in warnings)
    assert any("kept the 2" in w for w in warnings)
