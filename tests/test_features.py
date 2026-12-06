from edgecase_foundry import analytics
from edgecase_foundry.exporters import gherkin_scenario, to_gherkin, to_markdown
from edgecase_foundry.models import Category
from edgecase_foundry.pipeline import extend_report, run
from edgecase_foundry.providers import ProviderConfig
from edgecase_foundry.storage import Storage

DEMO = ProviderConfig(provider="demo")


def test_risk_index_and_progress(description, settings):
    report = run(description, settings, DEMO)
    idx = analytics.risk_index(report.test_cases)
    assert 0 < idx <= 100
    assert analytics.risk_index([]) == 0
    assert analytics.risk_index_label(70) == "Severe" and analytics.risk_index_label(5) == "Low"
    report.test_cases[0].status = "Executed - Fail"
    report.test_cases[1].status = "Approved"
    p = analytics.review_progress(report.test_cases)
    assert p["reviewed"] == 2 and p["executed"] == 1 and p["failed"] == 1


def test_insights_cover_gaps_and_failures(description, settings):
    report = run(description, settings, DEMO)
    gaps = analytics.coverage_gaps(report.test_cases, list(Category))
    assert all(g not in {c.category for c in report.test_cases} for g in gaps)
    report.test_cases[0].status = "Executed - Fail"
    titles = [i.title for i in analytics.insights(report.test_cases, list(Category))]
    assert titles[0] == "Test this first"
    assert any("failed" in t for t in titles)


def test_gherkin_and_markdown(description, settings):
    report = run(description, settings, DEMO)
    tc = report.test_cases[0]
    scenario = gherkin_scenario(tc)
    assert f"Scenario: {tc.id}" in scenario and "\n    Given " in scenario
    assert "\n    When " in scenario and "\n    Then " in scenario
    feature = to_gherkin(report)
    assert feature.startswith("Feature: ") and feature.count("Scenario:") == len(report.test_cases)
    md = to_markdown(report, report.test_cases[:3])
    assert md.startswith("# ") and md.count("\n### ") == 3 and "| ID | Risk |" in md


def test_extend_report_keeps_existing_and_adds_new(description):
    from edgecase_foundry.models import GenerationSettings

    report = run(description, GenerationSettings(num_cases=6), DEMO)
    report.test_cases[0].status = "Approved"
    before = {c.id: c.title for c in report.test_cases}
    gaps = analytics.coverage_gaps(report.test_cases, list(Category))
    assert gaps
    updated, added = extend_report(report, gaps, 4, DEMO)
    assert added > 0
    assert {c.id: c.title for c in updated.test_cases[: len(before)]} == before
    assert updated.test_cases[0].status == "Approved"
    ids = [c.id for c in updated.test_cases]
    assert len(set(ids)) == len(ids)
    assert all(c.category in set(gaps) for c in updated.test_cases[len(before):])


def test_storage_trend(tmp_path, description, settings):
    store = Storage(tmp_path / "t.db")
    for _ in range(2):
        store.save(run(description, settings, DEMO))
    trend = store.trend()
    assert len(trend) == 2 and trend[0]["id"] < trend[1]["id"]
    assert trend[0]["total"] == trend[0]["Critical"] + trend[0]["High"] + trend[0]["Medium"] + trend[0]["Low"]
