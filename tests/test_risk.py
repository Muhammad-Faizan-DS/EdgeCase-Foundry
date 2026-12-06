import pytest

from edgecase_foundry.models import Category, RiskLevel
from edgecase_foundry.risk import classify, score


@pytest.mark.parametrize(
    ("likelihood", "impact", "expected"),
    [
        (1, 1, RiskLevel.LOW), (2, 2, RiskLevel.LOW), (1, 4, RiskLevel.LOW),
        (5, 1, RiskLevel.MEDIUM), (3, 3, RiskLevel.MEDIUM),
        (5, 2, RiskLevel.HIGH), (3, 4, RiskLevel.HIGH), (1, 5, RiskLevel.HIGH), (2, 5, RiskLevel.HIGH),
        (3, 5, RiskLevel.CRITICAL), (5, 3, RiskLevel.CRITICAL), (4, 4, RiskLevel.CRITICAL), (5, 5, RiskLevel.CRITICAL),
    ],
)
def test_classify(likelihood, impact, expected):
    assert classify(likelihood, impact) == expected


def test_score():
    assert score(4, 5) == 20


def test_sensitive_categories_floor_at_high():
    assert classify(1, 4, Category.SECURITY) == RiskLevel.HIGH
    assert classify(2, 4, Category.DATA_INTEGRITY) == RiskLevel.HIGH
    assert classify(1, 4, Category.INVALID_INPUT) == RiskLevel.LOW


def test_every_combination_has_a_level():
    for lk in range(1, 6):
        for im in range(1, 6):
            assert isinstance(classify(lk, im), RiskLevel)
