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
    report = run(description, GenerationSettings(num_cases=1), ProviderConfig(provider="groq", api_key="test"))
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


def test_short_reply_triggers_one_top_up(description, monkeypatch):
    first = [
        llm_case(title="Case 0", scenario="Wi-Fi drops right after the reader accepts a tap"),
        llm_case(title="Reader clock drift", scenario="Device time runs ten minutes fast all semester"),
        llm_case(title="Cloned RFID card", scenario="Same card ID appears in two buildings at once"),
        llm_case(title="Tap at cutoff", scenario="Student taps exactly when the late window closes"),
    ]
    second = [llm_case(title="Extra A", scenario="Teacher edits a locked record after month end"),
              llm_case(title="Extra B", scenario="Email server rejects warning messages for students")]
    replies = iter([json.dumps(llm_payload(first)), json.dumps(llm_payload(second))])
    prompts_seen = []

    def fake_post(url, *, headers, payload):
        prompts_seen.append(payload["messages"][-1]["content"])
        return {"choices": [{"message": {"content": next(replies)}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    report = run(description, GenerationSettings(num_cases=6), ProviderConfig(provider="groq", api_key="k"))
    assert len(report.test_cases) == 6
    assert "Generate exactly 2" in prompts_seen[1] and "Case 0" in prompts_seen[1]
    assert any("requested 2 more" in w for w in report.warnings)


def test_top_up_failure_keeps_first_result(description, monkeypatch):
    calls = {"n": 0}

    def fake_post(url, *, headers, payload):
        calls["n"] += 1
        if calls["n"] > 1:
            raise ProviderError("rate limited")
        return {"choices": [{"message": {"content": json.dumps(llm_payload([llm_case()]))}}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    report = run(description, GenerationSettings(num_cases=5), ProviderConfig(provider="groq", api_key="k"))
    assert len(report.test_cases) == 1
    assert any("follow-up request failed" in w for w in report.warnings)


class _Resp:
    def __init__(self, data, status=200, text=""):
        self._data, self.status_code, self.text = data, status, text

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise providers.requests.HTTPError(str(self.status_code))


def test_list_models_filters_and_ranks(monkeypatch):
    data = {"data": [{"id": "whisper-large-v3"}, {"id": "zeta-model"}, {"id": "openai/gpt-oss-120b"},
                     {"id": "meta-llama/llama-guard-4-12b"}, {"id": "old-model", "active": False}]}
    monkeypatch.setattr(providers.requests, "get", lambda *a, **k: _Resp(data))
    assert providers.list_models(ProviderConfig(provider="groq", api_key="k")) == ["openai/gpt-oss-120b", "zeta-model"]


def test_list_models_fails_soft(monkeypatch):
    def boom(*a, **k):
        raise providers.requests.ConnectionError("down")

    monkeypatch.setattr(providers.requests, "get", boom)
    assert providers.list_models(ProviderConfig(provider="groq", api_key="k")) == []
    assert providers.list_models(ProviderConfig(provider="demo")) == []


def test_retired_model_message(monkeypatch):
    body = '{"error":{"message":"The model x does not exist","code":"model_not_found"}}'
    monkeypatch.setattr(providers.requests, "post", lambda *a, **k: _Resp({}, 404, body))
    with pytest.raises(ProviderError, match="retired"):
        providers._post("https://api.groq.com/x", headers={}, payload={})


def test_groq_json_validate_failed_goes_to_repair(description, monkeypatch):
    bad = {"error": {"code": "json_validate_failed", "failed_generation": '{"analysis": {"system_name": "x"'}}
    good = json.dumps(llm_payload([llm_case()]))
    responses = iter([_Resp(bad, 400, json.dumps(bad)), _Resp({"choices": [{"message": {"content": good}}]})])
    sent = []

    def fake_post(url, headers=None, json=None, timeout=None):
        sent.append(json)
        return next(responses)

    monkeypatch.setattr(providers.requests, "post", fake_post)
    report = run(description, GenerationSettings(num_cases=1), ProviderConfig(provider="groq", api_key="k"))
    assert len(report.test_cases) == 1
    assert sent[1]["messages"][-2] == {"role": "assistant", "content": '{"analysis": {"system_name": "x"'}


def test_gpt_oss_on_groq_gets_room_to_answer(description, monkeypatch):
    seen = []

    def fake_post(url, *, headers, payload):
        seen.append(payload)
        return {"choices": [{"message": {"content": json.dumps(llm_payload([llm_case()]))}, "finish_reason": "stop"}]}

    monkeypatch.setattr(providers, "_post", fake_post)
    one = GenerationSettings(num_cases=1)
    run(description, one, ProviderConfig(provider="groq", api_key="k", model="openai/gpt-oss-120b"))
    assert seen[-1]["reasoning_effort"] == "low" and seen[-1]["max_completion_tokens"] == 32768
    run(description, one, ProviderConfig(provider="groq", api_key="k", model="some-other-model"))
    assert "reasoning_effort" not in seen[-1]


def test_groq_out_of_tokens_is_clear(description, monkeypatch):
    body = {"error": {"code": "json_validate_failed",
                      "failed_generation": "max completion tokens reached before generating a valid document"}}
    monkeypatch.setattr(providers.requests, "post", lambda *a, **k: _Resp(body, 400, json.dumps(body)))
    with pytest.raises(ProviderError, match="fewer test cases"):
        run(description, GenerationSettings(num_cases=12), ProviderConfig(provider="groq", api_key="k"))
