# 🧪 EdgeCase Foundry

**Generative-AI edge-case and test-scenario generator.** Describe a software system in plain
English and EdgeCase Foundry produces structured test cases for the unusual situations ordinary
testing misses (invalid input, boundary values, network failure, duplicate submissions,
concurrency, time/date edges, security and more). Each case comes with a risk level, test steps,
an expected result and a suggested fix. You can review, filter, prioritise and export them.

> Generated cases are a **planning aid**. Review them before use. Checking how the software
> actually behaves still requires running it in a test environment.


## What's new in v1.1

- **Light / dark theme toggle** (top right; remembered in the URL as `?theme=dark`).
- **Three pages**: Workspace, History & trends, Risk guide.
- **Dashboard**: risk index gauge, risk-mix donut, risk matrix, likelihood × impact bubble chart,
  categories-by-risk bars, review-progress bar, category coverage radar and a category → risk sunburst.
- **Key insights**: what to test first, share of High/Critical cases, hotspot category, coverage gaps, review progress.
- **Close coverage gaps**: generate extra cases for chosen categories without losing existing cases or review notes.
- **Bulk actions**: set status or include/exclude for every filtered case at once.
- **More exports**: Gherkin `.feature` files and Markdown, plus a per-case Gherkin view and an export preview.
- Subtle animations (staggered card entrances, animated meters, hover lift) that switch off with *reduce motion*.

Screenshots are in `docs/screenshots/`.

## Features

| # | Feature | Where |
|---|---------|-------|
| 5.1 | **System description analyser**: system name, summary, main functions, actors, assumptions, likely failure points | Dashboard tab |
| 5.2 | **AI edge-case generator**: 5–20 cases across 12 categories, with optional extra context | `providers.py`, `prompts.py` |
| 5.3 | **Risk prioritisation**: the AI estimates likelihood and impact; a fixed rubric computes score and level (Low / Medium / High / Critical) | `risk.py` |
| 5.4 | **Test case builder**: scenario, preconditions, steps, input, expected result, suggested improvement, rationale | Test cases tab |
| 5.5 | **Interactive dashboard**: KPIs, risk distribution, likelihood × impact matrix, category-by-risk chart, filters, search, editable status/notes | Dashboard + Test cases tabs |
| 5.6 | **Report export**: CSV (Excel-safe UTF-8), formatted PDF test plan with charts, JSON | Export tab |
| + | **History**: every run is saved to SQLite and can be reopened, edited or deleted | Sidebar |
| + | **Output validation**: JSON repair/retry, schema validation, category normalisation, score clamping, near-duplicate removal, quality warnings | `validation.py` |

## Quick start

```bash
git clone https://github.com/Muhammad-Faizan-DS/EdgeCase-Foundry.git
cd EdgeCase-Foundry
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501 in **Demo mode**. Demo mode is an offline, template-based
generator that needs no API key, so you can try every feature straight away. To get cases written
for your exact system, pick an AI provider in the sidebar.

## Choosing an AI provider

| Provider | Cost | Setup | Notes |
|----------|------|-------|-------|
| **Google Gemini** | Free tier | Key from https://aistudio.google.com/apikey → `GEMINI_API_KEY` | Recommended free option (`gemini-2.5-flash`) |
| **Groq** | Free tier | Key from https://console.groq.com/keys → `GROQ_API_KEY` | Fast open-weight models (default `openai/gpt-oss-120b`) |
| **Ollama** | Free, local | Install [Ollama](https://ollama.com), `ollama pull llama3.1:8b` | Data never leaves your machine; schema-constrained JSON |
| **Anthropic Claude** | Paid API | `ANTHROPIC_API_KEY` | Native schema-enforced structured output; default `claude-opus-5-5` |
| **OpenAI-compatible** | Varies | Base URL + model + key | OpenRouter, LM Studio, vLLM, … |
| **Demo mode** | Free, offline | none | Keyword-matched templates; good for demos and tests |

You can paste a key into the sidebar (it stays in your browser session only). You can also set
it as an environment variable or in `.streamlit/secrets.toml`:

```toml
GEMINI_API_KEY = "..."
```

Set `EDGECASE_PROVIDER=gemini` (or another provider key) to change the default provider.

The model dropdown is fetched live from Gemini, Groq and Ollama, because providers retire models
regularly. If the list can't be fetched, the app falls back to a built-in default. **Custom…**
lets you type any model ID.

**Privacy:** cloud providers receive the system description you type. Use Ollama when the
description is confidential.

## How it works

```
description ─► prompt builder ─► LLM provider ─► JSON extraction / repair ─► Pydantic validation
                                                                                   │
   PDF / CSV / JSON ◄── dashboard ◄── SQLite history ◄── risk rubric ◄── de-duplication
```

1. **Prompting** (`prompts.py`): a QA-engineer system prompt with the likelihood and impact
   scales, the category list, and the requested number of cases.
2. **Generation** (`providers.py`): Claude uses SDK structured outputs. Gemini, Groq and
   OpenAI-compatible providers use JSON mode. Ollama uses a JSON-schema `format`. If the first
   reply is malformed, the model gets one *repair* turn that includes the parse error. If a model
   returns at least two cases fewer than requested, the app sends one follow-up request for the
   missing ones and lists the existing titles so they aren't repeated.
3. **Validation** (`validation.py`): JSON is extracted even from fenced or chatty replies. Each
   case is validated on its own, so one bad case is dropped and the rest are kept. Categories are
   mapped onto the 12 fixed ones, scores are clamped to 1–5, near-duplicates are removed
   (title and scenario similarity ≥ 0.82), and vague cases get a warning.
4. **Risk scoring** (`risk.py`): see below.
5. **Presentation and export**: Streamlit, Plotly and ReportLab.

### Risk rubric

`risk score = likelihood × impact` (1–25)

| Level | Rule | Action |
|-------|------|--------|
| Critical | score ≥ 15, or impact 5 with likelihood ≥ 3 | Fix before release; test first |
| High | score 10–14, or any impact-5 case | Test this cycle |
| Medium | score 5–9 | Test when time allows |
| Low | score 1–4 | Document |

Security and data-integrity cases with impact ≥ 4 are never rated below **High**. The model only
supplies likelihood and impact. The level always comes from this rubric, so results stay
consistent no matter which model produced them.

## Project structure

```
app.py                       Streamlit UI (sidebar settings, input, dashboard, cases, export, history)
edgecase_foundry/
  models.py                  Pydantic schemas + category normalisation
  prompts.py                 System/user/repair prompts
  providers.py               Demo, Gemini, Groq, Ollama, Claude, OpenAI-compatible adapters
  demo_generator.py          Offline template-based generator
  validation.py              JSON extraction, validation, de-dup, enrichment
  risk.py                    Deterministic risk rubric
  pipeline.py                End-to-end orchestration
  charts.py / theme.py       Plotly figures and colour tokens
  dataframe.py               pandas conversion + CSV export
  pdf_report.py              ReportLab PDF test plan
  storage.py                 SQLite history
  examples.py                Sample system descriptions
tests/                       pytest suite (offline; HTTP is mocked)
docs/                        Design notes and evaluation plan
```

## Running tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests use no network or API keys. They cover the risk rubric, lenient parsing, the repair
retry, de-duplication, the provider payloads, CSV/PDF export (including Unicode) and SQLite
history.

## Scope and limitations

- Version 1 **plans** tests. It does not run them against the software under test. Automated
  execution is a possible future enhancement.
- LLM output can be wrong or generic. The app shows validation notes, and every case has a
  status (New, Reviewed, Approved, Rejected, Executed - Pass, Executed - Fail) and reviewer
  notes so a person stays in the loop.
- Free tiers have rate limits. A request for 20 cases can exceed small local models' context
  windows; ask for fewer cases if that happens.

## Roadmap

- Export to Gherkin (`Given/When/Then`) and pytest/Playwright test skeletons
- Import an OpenAPI spec or user stories as the system description
- Run several models and merge or compare their output
- Evaluation dashboard (relevance, clarity and usefulness ratings, see `docs/EVALUATION.md`)
