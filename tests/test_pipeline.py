import json

import pytest

from edgecase_foundry import providers
from edgecase_foundry.dataframe import to_csv, to_dataframe
from edgecase_foundry.models import Category, GenerationSettings
from edgecase_foundry.pdf_report import build_pdf
from edgecase_foundry.pipeline import run
from edgecase_foundry.providers import ProviderConfig, ProviderError
from edgecase_foundry.storage import Storage

from .conftest import llm_case, llm_payload


def test_demo_end_to_end(description, settings):
    report = run(description, settings, ProviderConfig(provider="demo"))
    assert 10 <= len(report.test_cases) <= 12
    assert len({c.category for c in report.test_cases}) >= 6
    titles = " ".join(c.title.lower() for c in report.test_cases)
    assert "twice" in titles and "deadline" in titles
    assert report.analysis.system_name


def test_demo_respects_category_filter(description):
    s = GenerationSettings(num_cases=20, categories=[Category.NETWORK, Category.TIME_DATE])
    report = run(description, s, ProviderConfig(provider="demo"))
    assert {c.category for c in report.test_cases} <= {Category.NETWORK, Category.TIME_DATE}


def test_short_description_rejected(settings):
    with pytest.raises(ProviderError):
        run("an app", settings, ProviderConfig())


def test_missing_key_is_friendly_error(description, settings, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="API key"):
        run(description, settings, ProviderConfig(provider="gemini"))


def test_json_provider_repairs_bad_first_reply(description, settings, monkeypatch):
    replies = iter(["Sorry, here is some text without JSON", json.dumps(llm_payload([llm_case()]))])
    seen = []

    def fake_post(url, *, headers, payload):
        seen.append(payload)
        return {"choices": [{"message": {"content": next(replies)}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    report = run(description, settings, ProviderConfig(provider="groq", api_key="test"))
    assert len(report.test_cases) == 1
    assert len(seen) == 2 and seen[1]["messages"][-1]["role"] == "user"
    assert any("retry" in w for w in report.warnings)


def test_gemini_payload_shape(description, settings, monkeypatch):
    captured = {}

    def fake_post(url, *, headers, payload):
        captured.update(url=url, payload=payload)
        return {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_payload([llm_case()]))}]}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    run(description, settings, ProviderConfig(provider="gemini", api_key="k"))
    assert captured["url"].endswith("gemini-2.5-flash:generateContent")
    assert captured["payload"]["generationConfig"]["responseMimeType"] == "application/json"


def test_exports_and_storage(description, settings, tmp_path):
    report = run(description, settings, ProviderConfig())
    csv = to_csv(report.test_cases).decode("utf-8-sig")
    assert csv.splitlines()[0].startswith("Id,Title,Category,Risk Level")
    assert len(to_dataframe(report.test_cases)) == len(report.test_cases)
    pdf = build_pdf(report)
    assert pdf[:4] == b"%PDF" and len(pdf) > 5000

    store = Storage(tmp_path / "t.db")
    run_id = store.save(report)
    report.test_cases[0].status = "Approved"
    assert store.save(report) == run_id  # update in place
    loaded = store.load(run_id)
    assert loaded.test_cases[0].status == "Approved"
    assert store.list_runs()[0]["num_cases"] == len(report.test_cases)
    store.delete(run_id)
    assert store.load(run_id) is None


def test_pdf_handles_unicode_and_markup(description, settings):
    report = run(description, settings, ProviderConfig())
    report.test_cases[0].title = "Zoë <script> & محمد"
    assert build_pdf(report)[:4] == b"%PDF"
