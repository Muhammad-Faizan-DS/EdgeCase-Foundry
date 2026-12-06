"""EdgeCase Foundry - Streamlit web application.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import os
from collections import Counter

import pandas as pd
import streamlit as st

from edgecase_foundry import __version__, charts, risk
from edgecase_foundry.dataframe import RISK_LABELS, to_csv, to_dataframe
from edgecase_foundry.examples import EXAMPLES
from edgecase_foundry.models import Category, GenerationReport, GenerationSettings
from edgecase_foundry.pdf_report import build_pdf
from edgecase_foundry.pipeline import run
from edgecase_foundry.providers import PROVIDERS, ProviderConfig, ProviderError, list_models
from edgecase_foundry.storage import Storage
from edgecase_foundry.theme import RISK_COLORS, RISK_ICONS

st.set_page_config(page_title="EdgeCase Foundry", page_icon="🧪", layout="wide")

STATUSES = ["New", "Reviewed", "Approved", "Rejected", "Executed - Pass", "Executed - Fail"]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


@st.cache_resource
def get_storage() -> Storage:
    return Storage()


@st.cache_data(ttl=3600, show_spinner=False)
def available_models(provider: str, api_key: str, base_url: str) -> list[str]:
    return list_models(ProviderConfig(provider=provider, api_key=api_key, base_url=base_url))


def secret(name: str) -> str:
    """Read a key from the environment or .streamlit/secrets.toml without failing if absent."""
    if os.getenv(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, ""))
    except Exception:
        return ""


def risk_badge(level: str) -> str:
    return f":{_badge_color(level)}-badge[{RISK_ICONS[level]} {level}]"


def _badge_color(level: str) -> str:
    return {"Critical": "red", "High": "orange", "Medium": "yellow", "Low": "green"}[level]


def current_report() -> GenerationReport | None:
    return st.session_state.get("report")


def set_report(report: GenerationReport | None) -> None:
    st.session_state["report"] = report
    st.session_state.pop("editor", None)
    st.session_state.pop("pdf", None)


# --------------------------------------------------------------------------- #
# Sidebar: model settings + history
# --------------------------------------------------------------------------- #


def sidebar() -> tuple[ProviderConfig, GenerationSettings]:
    with st.sidebar:
        st.markdown("### ⚙️ AI model")
        keys = list(PROVIDERS)
        default_provider = os.getenv("EDGECASE_PROVIDER", "demo")
        provider = st.selectbox(
            "Provider", keys, index=keys.index(default_provider) if default_provider in keys else 0,
            format_func=lambda k: PROVIDERS[k].label,
        )
        info = PROVIDERS[provider]
        if info.note:
            st.caption(info.note)

        model = ""
        if provider == "openai_compatible":
            model = st.text_input("Model name", placeholder="model id from your provider")

        api_key = ""
        if info.needs_key:
            env_key = secret(info.key_env)
            api_key = st.text_input(
                "API key", type="password", value="",
                placeholder="Loaded from environment" if env_key else info.key_env,
                help=f"{info.key_help}. The key is only kept in this browser session.",
            ) or env_key
            if not api_key:
                st.caption(f"🔑 {info.key_help}")

        base_url = ""
        if provider in ("ollama", "openai_compatible"):
            base_url = st.text_input("Base URL", value=info.default_base_url)

        if provider not in ("demo", "openai_compatible"):
            live = available_models(provider, api_key, base_url)
            options = (live or info.models) + ["Custom…"]
            choice = st.selectbox("Model", options, help="Fetched live from the provider when possible.")
            model = st.text_input("Custom model name") if choice == "Custom…" else choice

        st.markdown("### 🎯 Generation")
        num_cases = st.slider("Number of test cases", 5, 20, 12)
        categories = st.multiselect(
            "Edge-case categories", list(Category), default=list(Category), format_func=lambda c: c.value,
        )
        temperature = 0.4
        if provider not in ("demo", "claude"):
            temperature = st.slider("Creativity (temperature)", 0.0, 1.0, 0.4, 0.1)

        history_panel()
        st.caption(f"EdgeCase Foundry v{__version__}")

    cfg = ProviderConfig(provider=provider, model=model, api_key=api_key, base_url=base_url)
    settings = GenerationSettings(num_cases=num_cases, categories=categories or list(Category), temperature=temperature)
    return cfg, settings


def history_panel() -> None:
    storage = get_storage()
    runs = storage.list_runs(30)
    st.markdown("### 🗂️ History")
    if not runs:
        st.caption("Generated test plans are saved here automatically.")
        return
    labels = {r["id"]: f"#{r['id']} · {r['system_name'][:28]} · {r['num_cases']} cases" for r in runs}
    selected = st.selectbox("Saved test plans", list(labels), format_func=labels.get, label_visibility="collapsed")
    c1, c2 = st.columns(2)
    if c1.button("Open", width="stretch"):
        set_report(storage.load(selected))
        st.rerun()
    if c2.button("Delete", width="stretch"):
        storage.delete(selected)
        report = current_report()
        if report and report.run_id == selected:
            set_report(None)
        st.rerun()


# --------------------------------------------------------------------------- #
# Input
# --------------------------------------------------------------------------- #


def input_section(cfg: ProviderConfig, settings: GenerationSettings) -> None:
    st.markdown("#### 1 · Describe your software system")
    left, right = st.columns([3, 1])
    with right:
        example = st.selectbox("Load an example", ["—"] + list(EXAMPLES))
        if st.button("Use example", disabled=example == "—", width="stretch"):
            st.session_state["description"] = EXAMPLES[example]
            st.rerun()
        st.caption("Tip: mention users, inputs, devices, limits, deadlines and external services.")
    with left:
        description = st.text_area(
            "System description", key="description", height=170, label_visibility="collapsed",
            placeholder="e.g. A university attendance system where students scan ID cards at the classroom door…",
        )
        hint = st.text_input("Extra context (optional)", placeholder="e.g. focus on offline behaviour; must comply with GDPR")

    clicked = st.button("✨ Generate edge cases", type="primary", disabled=not description.strip())
    if clicked:
        settings = settings.model_copy(update={"domain_hint": hint})
        with st.status(f"Generating with {PROVIDERS[cfg.provider].label}…", expanded=True) as status:
            try:
                st.write("Analysing system description and generating scenarios…")
                report = run(description, settings, cfg)
                st.write(f"Validated {len(report.test_cases)} test cases and applied risk rubric.")
                get_storage().save(report)
                set_report(report)
                status.update(label=f"Generated {len(report.test_cases)} test cases", state="complete", expanded=False)
            except ProviderError as exc:
                status.update(label="Generation failed", state="error")
                st.error(str(exc))
            except Exception as exc:  # unexpected - show but keep app alive
                status.update(label="Generation failed", state="error")
                st.exception(exc)


# --------------------------------------------------------------------------- #
# Results
# --------------------------------------------------------------------------- #


def kpis(report: GenerationReport) -> None:
    counts = Counter(c.risk_level.value for c in report.test_cases)
    cols = st.columns(6)
    cols[0].metric("Test cases", len(report.test_cases))
    for col, level in zip(cols[1:5], RISK_LABELS):
        col.metric(f"{RISK_ICONS[level]} {level}", counts.get(level, 0))
    cols[5].metric("Categories", len({c.category for c in report.test_cases}))


def overview_tab(report: GenerationReport, df: pd.DataFrame) -> None:
    a = report.analysis
    st.markdown(f"### {a.system_name}")
    st.write(a.summary)
    c1, c2, c3, c4 = st.columns(4)
    for col, title, items in (
        (c1, "Main functions", a.main_functions),
        (c2, "Actors", a.actors),
        (c3, "Assumptions", a.assumptions),
        (c4, "Likely failure points", a.failure_points),
    ):
        with col.container(border=True):
            st.markdown(f"**{title}**")
            st.markdown("\n".join(f"- {i}" for i in items) or "—")

    st.divider()
    kpis(report)
    c1, c2 = st.columns(2)
    c1.plotly_chart(charts.risk_distribution(df), width="stretch")
    c2.plotly_chart(charts.risk_matrix(df), width="stretch")
    st.plotly_chart(charts.category_by_risk(df), width="stretch")

    with st.expander("How is risk calculated?"):
        st.markdown(
            "The AI estimates **likelihood** and **impact** (1–5). EdgeCase Foundry then computes "
            "**risk score = likelihood × impact** and assigns the level with fixed rules, so results are "
            "consistent regardless of the model used. Security and data-integrity cases with impact ≥ 4 "
            "are never rated below High."
        )
        st.table(pd.DataFrame(risk.RUBRIC_TABLE, columns=["Level", "Rule", "Recommended action"]))

    if report.warnings:
        with st.expander(f"Validation notes ({len(report.warnings)})"):
            for w in report.warnings:
                st.markdown(f"- {w}")


def filters(df: pd.DataFrame) -> pd.DataFrame:
    c1, c2, c3, c4 = st.columns([2, 2, 2, 3])
    cats = c1.multiselect("Category", sorted(df["category"].unique()))
    levels = c2.multiselect("Risk level", RISK_LABELS)
    statuses = c3.multiselect("Status", STATUSES)
    query = c4.text_input("Search", placeholder="Search title, scenario, expected result…")
    out = df
    if cats:
        out = out[out["category"].isin(cats)]
    if levels:
        out = out[out["risk_level"].isin(levels)]
    if statuses:
        out = out[out["status"].isin(statuses)]
    if query:
        q = query.lower()
        blob = (out["title"] + " " + out["scenario"] + " " + out["expected_result"] + " " + out["input_data"]).str.lower()
        out = out[blob.str.contains(q, regex=False)]
    return out


def apply_edits(report: GenerationReport, edited: pd.DataFrame) -> bool:
    by_id = {c.id: c for c in report.test_cases}
    changed = False
    for _, row in edited.iterrows():
        tc = by_id.get(row["id"])
        if tc is None:
            continue
        new = {"status": row["status"], "include": bool(row["include"]), "notes": row["notes"] or ""}
        if any(getattr(tc, k) != v for k, v in new.items()):
            for k, v in new.items():
                setattr(tc, k, v)
            changed = True
    return changed


def test_cases_tab(report: GenerationReport, df: pd.DataFrame) -> None:
    view = filters(df)
    st.caption(f"Showing {len(view)} of {len(df)} test cases · edit Status, Include and Notes directly in the table.")
    edited = st.data_editor(
        view[["id", "include", "status", "risk_level", "risk_score", "category", "title", "expected_result", "notes"]],
        key="editor", hide_index=True, width="stretch",
        disabled=["id", "risk_level", "risk_score", "category", "title", "expected_result"],
        column_config={
            "id": st.column_config.TextColumn("ID", width="small"),
            "include": st.column_config.CheckboxColumn("Export", help="Include in CSV/PDF export", width="small"),
            "status": st.column_config.SelectboxColumn("Status", options=STATUSES, required=True),
            "risk_level": st.column_config.TextColumn("Risk"),
            "risk_score": st.column_config.ProgressColumn("Score", min_value=0, max_value=25, format="%d"),
            "category": st.column_config.TextColumn("Category"),
            "title": st.column_config.TextColumn("Title", width="large"),
            "expected_result": st.column_config.TextColumn("Expected result", width="large"),
            "notes": st.column_config.TextColumn("Reviewer notes"),
        },
    )
    if apply_edits(report, edited):
        get_storage().save(report)
        st.rerun()

    st.markdown("#### Details")
    by_id = {c.id: c for c in report.test_cases}
    for tc_id in view["id"]:
        tc = by_id[tc_id]
        level = tc.risk_level.value
        with st.expander(f"{RISK_ICONS[level]} **{tc.id}** · {tc.title}  —  {level} ({tc.risk_score})"):
            st.markdown(
                f"{risk_badge(level)} &nbsp; :gray-badge[{tc.category.value}] &nbsp; "
                f":gray-badge[Likelihood {tc.likelihood}/5] &nbsp; :gray-badge[Impact {tc.impact}/5] &nbsp; "
                f":blue-badge[{tc.status}]"
            )
            st.markdown(f"**Scenario** — {tc.scenario}")
            c1, c2 = st.columns(2)
            with c1:
                st.markdown("**Preconditions**")
                st.markdown("\n".join(f"- {p}" for p in tc.preconditions) or "—")
                st.markdown("**Test steps**")
                st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(tc.test_steps, 1)) or "—")
            with c2:
                st.markdown(f"**Input / condition**  \n`{tc.input_data}`")
                st.success(f"**Expected result** — {tc.expected_result}")
                st.info(f"**Suggested improvement** — {tc.suggested_improvement}")
            st.caption(f"Risk rationale: {tc.risk_rationale}")


def export_tab(report: GenerationReport) -> None:
    selected = [c for c in report.test_cases if c.include]
    st.write(f"**{len(selected)}** of {len(report.test_cases)} test cases are marked for export "
             "(untick *Export* in the Test Cases tab to exclude cases).")
    if not selected:
        st.warning("Nothing selected for export.")
        return
    stem = "".join(ch if ch.isalnum() else "_" for ch in report.analysis.system_name.lower()).strip("_")[:40]
    c1, c2, c3 = st.columns(3)
    with c1.container(border=True):
        st.markdown("**📄 CSV** — for spreadsheets, Jira/TestRail import")
        st.download_button("Download CSV", to_csv(selected), f"{stem}_test_cases.csv", "text/csv",
                           width="stretch")
    with c2.container(border=True):
        st.markdown("**📕 PDF report** — formatted test plan with charts")
        if st.button("Build PDF", width="stretch"):
            st.session_state["pdf"] = build_pdf(report, selected)
        if st.session_state.get("pdf"):
            st.download_button("Download PDF", st.session_state["pdf"], f"{stem}_test_plan.pdf",
                               "application/pdf", width="stretch", type="primary")
    with c3.container(border=True):
        st.markdown("**🧾 JSON** — full structured data")
        export = report.model_copy(update={"test_cases": selected})
        st.download_button("Download JSON", export.model_dump_json(indent=2), f"{stem}_test_plan.json",
                           "application/json", width="stretch")


def results_section(report: GenerationReport) -> None:
    st.markdown("#### 2 · Review results")
    meta = f"{PROVIDERS.get(report.settings.provider, PROVIDERS['demo']).label} · {report.settings.model}"
    st.caption(f"Run #{report.run_id or '—'} · {report.created_at:%d %b %Y %H:%M} UTC · {meta}")
    if report.settings.provider == "demo":
        st.info("These cases come from the offline **demo generator** (templates). Connect an AI provider in the "
                "sidebar for cases tailored to your exact system.", icon="ℹ️")
    df = to_dataframe(report.test_cases)
    t1, t2, t3, t4 = st.tabs(["📊 Dashboard", "🧪 Test cases", "⬇️ Export", "📝 Description"])
    with t1:
        overview_tab(report, df)
    with t2:
        test_cases_tab(report, df)
    with t3:
        export_tab(report)
    with t4:
        st.text(report.description)


# --------------------------------------------------------------------------- #


def main() -> None:
    cfg, settings = sidebar()
    st.title("🧪 EdgeCase Foundry")
    st.markdown(
        "Describe a software system in plain English and get **AI-generated edge cases** with risk levels, "
        "test steps, expected results and suggested fixes."
    )
    input_section(cfg, settings)
    report = current_report()
    if report:
        st.divider()
        results_section(report)
    st.caption("⚠️ Generated test cases are a planning aid. Review them for correctness and relevance before use; "
               "verifying actual behaviour requires running the software in a test environment.")


main()
