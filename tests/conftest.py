import pytest

from edgecase_foundry.models import GenerationSettings

ATTENDANCE = (
    "A university attendance system that records attendance using student ID cards. Students scan "
    "their card at the classroom door and the reader sends the scan to a server over the internet. "
    "Scans after the 10-minute deadline are marked late. Teachers view reports."
)


@pytest.fixture
def description() -> str:
    return ATTENDANCE


@pytest.fixture
def settings() -> GenerationSettings:
    return GenerationSettings(num_cases=12)


def llm_case(**overrides) -> dict:
    case = {
        "title": "Card scanned twice", "scenario": "Student scans the same card twice within seconds",
        "category": "Duplicate Submission", "preconditions": ["Reader online"],
        "test_steps": ["Scan card", "Scan again within 2 seconds"], "input_data": "ID 123 twice",
        "expected_result": "Only one attendance record is stored", "suggested_improvement": "Unique constraint",
        "likelihood": 4, "impact": 3, "risk_rationale": "Common double taps",
    }
    case.update(overrides)
    return case


def llm_payload(cases: list[dict]) -> dict:
    return {
        "analysis": {
            "system_name": "Attendance", "summary": "Records attendance", "main_functions": ["scan"],
            "actors": ["Student"], "assumptions": ["Online"], "failure_points": ["Network"],
        },
        "test_cases": cases,
    }
