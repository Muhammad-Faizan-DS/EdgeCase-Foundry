"""EdgeCase Foundry - Streamlit web application.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from edgecase_foundry import __version__, analytics, charts, risk, ui
from edgecase_foundry.dataframe import RISK_LABELS, to_csv, to_dataframe
from edgecase_foundry.examples import EXAMPLES
from edgecase_foundry.exporters import gherkin_scenario, to_gherkin, to_markdown
from edgecase_foundry.models import RISK_ORDER, Category, GenerationReport, GenerationSettings
from edgecase_foundry.pdf_report import build_pdf
from edgecase_foundry.pipeline import MIN_DESCRIPTION_CHARS, extend_report, run
from edgecase_foundry.providers import PROVIDERS, ProviderConfig, ProviderError, list_models
from edgecase_foundry.storage import Storage

st.set_page_config(
    page_title="EdgeCase Foundry · AI edge-case test generator",
    page_icon=":material/science:",
    layout="wide",
    initial_sidebar_state="auto",
)

STATUSES = ["New", "Reviewed", "Approved", "Rejected", "Executed - Pass", "Executed - Fail"]
SORTS = {"Highest risk first": "risk", "Category": "category", "ID": "id", "Status": "status"}
PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}


# --------------------------------------------------------------------------- #
# State & helpers
# --------------------------------------------------------------------------- #


@st.cache_resource
def get_storage() -> Storage:
    return Storage()


@st.cache_data(ttl=3600, show_spinner=False)
def available_models(provider: str, api_key: str, base_url: str) -> list[str]:
    return list_models(ProviderConfig(provider=provider, api_key=api_key, base_url=base_url))


@st.cache_data(show_spinner=False, max_entries=8)
def pdf_bytes(report_json: str, case_ids: tuple[str, ...]) -> bytes:
    report = GenerationReport.model_validate_json(report_json)
    return build_pdf(report, [c for c in report.test_cases if c.id in case_ids])


def secret(name: str) -> str:
    """Read a key from the environment or .streamlit/secrets.toml without failing if absent."""
    if os.getenv(name):
        return os.environ[name]
    try:
        return str(st.secrets.get(name, ""))
    except Exception:
        return ""


def current_report() -> GenerationReport | None:
    return st.session_state.get("report")


def set_report(report: GenerationReport | None) -> None:
    st.session_state["report"] = report
    for key in [k for k in st.session_state if str(k).startswith(("rv_", "flt_", "gk_"))] + ["editor"]:
        st.session_state.pop(key, None)


def run_key(report: GenerationReport) -> str:
    return str(report.run_id or int(report.created_at.timestamp()))


def save_report() -> None:
    report = current_report()
    if report is not None:
        get_storage().save(report)


def plot(fig, key: str | None = None) -> None:
    st.plotly_chart(fig, width="stretch", config=PLOTLY_CONFIG, theme=None, key=key)


# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #


def initial_theme() -> str:
    q = st.query_params.get("theme")
    if q in ("light", "dark"):
        return q
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:
        return "light"


def on_theme_change() -> None:
    mode = st.session_state.get("theme_mode") or "light"
    st.session_state["theme_mode"] = mode
    st.query_params["theme"] = mode


def is_dark() -> bool:
    return st.session_state.get("theme_mode") == "dark"


def top_bar(show_steps: bool = True) -> None:
    if "theme_mode" not in st.session_state:
        st.session_state["theme_mode"] = initial_theme()
    left, right = st.columns([3, 1], vertical_alignment="center")
    with left:
        if show_steps:
            st.html(ui.stepper(stage()))
    with right:
        st.segmented_control(
            "Theme", ["light", "dark"], key="theme_mode", on_change=on_theme_change, width="stretch",
            format_func=lambda m: ":material/light_mode: Light" if m == "light" else ":material/dark_mode: Dark",
            label_visibility="collapsed", help="Switch between light and dark theme",
        )
    if not st.session_state.get("theme_mode"):  # segmented control can be de-selected
        st.session_state["theme_mode"] = "light"
    st.html(ui.css(is_dark()))


def stage() -> int:
    if current_report():
        return 3
    return 2 if len(st.session_state.get("description", "").strip()) >= MIN_DESCRIPTION_CHARS else 1


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #


def sidebar() -> tuple[ProviderConfig, GenerationSettings]:
    with st.sidebar:
        st.html(ui.brand())
        st.markdown("#### :material/memory: AI model")
        keys = list(PROVIDERS)
        default_provider = os.getenv("EDGECASE_PROVIDER") or secret("EDGECASE_PROVIDER") or "demo"
        provider = st.selectbox(
            "Provider", keys, index=keys.index(default_provider) if default_provider in keys else 0,
            format_func=lambda k: PROVIDERS[k].label, key="provider",
        )
        info = PROVIDERS[provider]

        model, base_url, api_key = "", "", ""
        if info.needs_key:
            env_key = secret(info.key_env)
            api_key = st.text_input(
                "API key", type="password",
                placeholder="Using key from app secrets" if env_key else f"Paste your {info.key_env}",
                help=f"{info.key_help}. A key you paste stays in this browser session only.",
            ) or env_key

        if provider in ("ollama", "openai_compatible"):
            base_url = st.text_input("Base URL", value=info.default_base_url)

        if provider == "openai_compatible":
            model = st.text_input("Model ID", placeholder="model id from your provider")
        elif provider != "demo":
            live = available_models(provider, api_key, base_url)
            options = (live or info.models) + ["Custom…"]
            choice = st.selectbox("Model", options, help="Listed live from the provider when possible.")
            model = st.text_input("Custom model ID") if choice == "Custom…" else choice

        if provider == "demo":
            st.html(ui.status_badge("info", "Demo mode · offline templates"))
            st.caption(info.note)
        elif info.needs_key and not api_key:
            st.html(ui.status_badge("warn", "API key required"))
            st.caption(info.key_help)
        else:
            st.html(ui.status_badge("ok", "Ready to generate"))
            if info.note:
                st.caption(info.note)

        st.markdown("#### :material/tune: Generation")
        num_cases = st.slider("Number of test cases", 5, 20, 12, key="num_cases",
                              help="Larger requests take longer and may hit free-tier limits.")
        with st.expander("Edge-case categories", icon=":material/category:"):
            categories = st.multiselect(
                "Include categories", list(Category), default=list(Category), key="categories",
                format_func=lambda c: c.value, label_visibility="collapsed",
            )
        temperature = 0.4
        if provider not in ("demo", "claude"):
            with st.expander("Advanced", icon=":material/settings:"):
                temperature = st.slider("Creativity (temperature)", 0.0, 1.0, 0.4, 0.1, key="temperature",
                                        help="Lower = more focused, higher = more varied scenarios.")

        history_panel()
        st.caption(f"EdgeCase Foundry v{__version__}")

    cfg = ProviderConfig(provider=provider, model=model, api_key=api_key, base_url=base_url)
    settings = GenerationSettings(num_cases=num_cases, categories=categories or list(Category), temperature=temperature)
    return cfg, settings


def history_panel() -> None:
    storage = get_storage()
    runs = storage.list_runs(6)
    st.markdown("#### :material/history: Recent test plans")
    if not runs:
        st.caption("Test plans you generate are saved here.")
        return
    current = current_report()
    for r in runs:
        is_current = current is not None and current.run_id == r["id"]
        date = pd.Timestamp(r["created_at"]).strftime("%d %b, %H:%M")
        left, right = st.columns([5, 1], vertical_alignment="center", gap="small")
        if left.button(
            f"**{r['system_name'][:34]}**  \n{r['num_cases']} cases · {date}", key=f"open_{r['id']}",
            type="secondary" if is_current else "tertiary", width="stretch",
            help="Currently open" if is_current else "Open this test plan",
        ):
            open_run(r["id"])
        with right.popover("", icon=":material/delete:", help="Delete this test plan"):
            st.markdown(f"Delete **{r['system_name'][:40]}**? This can't be undone.")
            if st.button("Delete", key=f"del_{r['id']}", type="primary", icon=":material/delete:"):
                storage.delete(r["id"])
                if is_current:
                    set_report(None)
                st.rerun()


def open_run(run_id: int) -> None:
    set_report(get_storage().load(run_id))
    st.session_state["flash"] = f"Opened test plan #{run_id}"
    st.switch_page(PAGES["workspace"])


# --------------------------------------------------------------------------- #
# Input
# --------------------------------------------------------------------------- #


def load_example() -> None:
    choice = st.session_state.get("example_pill")
    if choice:
        st.session_state["description"] = EXAMPLES[choice]


def input_section(cfg: ProviderConfig, settings: GenerationSettings) -> None:
    with st.container(border=True, key="input_card"):
        st.markdown('<p class="ecf-eyebrow">Step 1 · Describe</p>', unsafe_allow_html=True)
        st.markdown("##### Describe your software system")
        st.pills("Start from an example", list(EXAMPLES), key="example_pill", on_change=load_example)
        description = st.text_area(
            "System description", key="description", height=170, max_chars=8000,
            placeholder="What does the system do, who uses it, what do they enter, which devices or services "
                        "are involved, and what rules or limits apply?",
            help="Mention users, inputs, devices, limits, deadlines and external services for better results.",
        )
        coverage = ui.description_coverage(description)
        score = sum(coverage.values())
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        with c1:
            st.html(ui.coverage_chips(coverage))
        c2.markdown(f'<p class="ecf-muted" style="text-align:right;margin:0;font-size:.85rem">'
                    f'{len(description.strip())} chars</p>', unsafe_allow_html=True)
        st.progress(score / len(coverage), text=f"Description detail: {score} of {len(coverage)} topics covered")

        with st.expander("Extra context (optional)", icon=":material/add_notes:"):
            hint = st.text_input("Anything the AI should focus on",
                                 placeholder="e.g. focus on offline behaviour; must comply with GDPR")

        meta, action = st.columns([3, 2], vertical_alignment="center")
        model_label = "offline templates" if cfg.provider == "demo" else cfg.resolved_model() or "custom model"
        meta.caption(f":material/bolt: {PROVIDERS[cfg.provider].label.split(' (')[0]} · {model_label} · "
                     f"{settings.num_cases} cases · {len(settings.categories)} categories")
        clicked = action.button("Generate edge cases", type="primary", icon=":material/auto_awesome:",
                                width="stretch", key="generate")

        if clicked:
            generate(description, hint, cfg, settings)


def generate(description: str, hint: str, cfg: ProviderConfig, settings: GenerationSettings) -> None:
    if len(description.strip()) < MIN_DESCRIPTION_CHARS:
        st.error(f"Add a bit more detail first: at least {MIN_DESCRIPTION_CHARS} characters describing what the "
                 "system does and who uses it. Or pick an example above.", icon=":material/edit_note:")
        return
    settings = settings.model_copy(update={"domain_hint": hint})
    label = PROVIDERS[cfg.provider].label.split(" (")[0]
    with st.status(f"Generating with {label}…", expanded=True) as status:
        try:
            st.write(":material/psychology: Analysing the description and drafting scenarios…")
            report = run(description, settings, cfg)
            st.write(f":material/fact_check: Validated {len(report.test_cases)} test cases and scored risk.")
            get_storage().save(report)
        except ProviderError as exc:
            status.update(label="Generation failed", state="error", expanded=True)
            st.error(f"{exc}", icon=":material/error:")
            st.caption("Check the provider settings in the sidebar, or switch to Demo mode to try the app offline.")
            return
        except Exception as exc:  # unexpected - keep the app alive and show details
            status.update(label="Generation failed", state="error", expanded=True)
            st.exception(exc)
            return
        status.update(label=f"Generated {len(report.test_cases)} test cases", state="complete", expanded=False)
    set_report(report)
    st.session_state["flash"] = f"Generated {len(report.test_cases)} test cases"
    st.session_state["celebrate"] = True
    st.rerun()


# --------------------------------------------------------------------------- #
# Results
# --------------------------------------------------------------------------- #


def results_header(report: GenerationReport) -> None:
    a = report.analysis
    provider = PROVIDERS.get(report.settings.provider, PROVIDERS["demo"]).label.split(" (")[0]
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        st.markdown('<p class="ecf-eyebrow">Test plan</p>', unsafe_allow_html=True)
        st.html(
            f'<div class="ecf-result-head ecf-anim"><h2>{ui.esc(a.system_name)}</h2><div class="ecf-chiprow">'
            f'{ui.chip(f"{provider} · {report.settings.model}")}'
            f'{ui.chip(report.created_at.strftime("%d %b %Y, %H:%M UTC"))}'
            f'{ui.chip(f"Run #{report.run_id}") if report.run_id else ""}</div></div>'
        )
    with right:
        b1, b2 = st.columns(2)
        selected = [c for c in report.test_cases if c.include]
        b1.download_button("CSV", to_csv(selected), f"{file_stem(report)}_test_cases.csv", "text/csv",
                           icon=":material/table_view:", width="stretch", disabled=not selected,
                           help="Download the cases marked for export as CSV")
        if b2.button("New", icon=":material/add:", width="stretch", help="Start a new analysis"):
            set_report(None)
            st.session_state["description"] = ""
            st.session_state["example_pill"] = None
            st.rerun()
    if report.settings.provider == "demo":
        st.info("These cases come from the offline **demo generator**. Pick an AI provider in the sidebar for "
                "cases written for your exact system.", icon=":material/info:")


def overview_tab(report: GenerationReport, df: pd.DataFrame) -> None:
    dark = is_dark()
    a = report.analysis
    st.html(ui.section("Key insights", "At a glance"))
    st.html(ui.insight_cards(analytics.insights(report.test_cases, report.settings.categories)))

    st.html(ui.section("Risk at a glance", "Dashboard"))
    idx = analytics.risk_index(report.test_cases)
    g1, g2 = st.columns(2)
    with g1.container(border=True, key="chart_gauge"):
        plot(charts.risk_gauge(idx, analytics.risk_index_label(idx), dark), key="gauge")
        st.caption("Average risk score as a share of the maximum (25). 0–20 Low, 20–40 Moderate, "
                   "40–60 Elevated, 60+ Severe.")
    with g2.container(border=True, key="chart_donut"):
        plot(charts.risk_donut(df, dark), key="donut")
    c1, c2 = st.columns(2)
    with c1.container(border=True, key="chart_matrix"):
        plot(charts.risk_matrix(df, dark), key="matrix")
    with c2.container(border=True, key="chart_bubbles"):
        plot(charts.risk_bubbles(df, dark), key="bubbles")
    with st.container(border=True, key="chart_catrisk"):
        plot(charts.category_by_risk(df, dark), key="catrisk")
    with st.container(border=True, key="chart_status"):
        plot(charts.status_progress(df, dark), key="status")

    st.html(ui.section("System analysis", "What the AI understood"))
    st.markdown(f"<p style='max-width:75ch'>{ui.esc(a.summary)}</p>", unsafe_allow_html=True)
    st.html(ui.analysis_grid([
        ("Main functions", "functions", a.main_functions), ("Actors", "actors", a.actors),
        ("Assumptions", "assumptions", a.assumptions), ("Likely failure points", "failures", a.failure_points),
    ]))

    with st.expander("How is risk calculated?", icon=":material/calculate:"):
        st.markdown(
            "The AI estimates **likelihood** and **impact** on a 1–5 scale. EdgeCase Foundry then computes "
            "**risk score = likelihood × impact** and assigns the level with fixed rules, so results stay "
            "consistent whichever model is used. Security and data-integrity cases with impact ≥ 4 are never "
            "rated below High. See the **Risk guide** page for the full rubric."
        )
        st.dataframe(pd.DataFrame(risk.RUBRIC_TABLE, columns=["Level", "Rule", "Recommended action"]),
                     hide_index=True, width="stretch")
    if report.warnings:
        with st.expander(f"Validation notes ({len(report.warnings)})", icon=":material/rule:"):
            st.markdown("\n".join(f"- {w}" for w in report.warnings))


def coverage_tab(report: GenerationReport, df: pd.DataFrame, cfg: ProviderConfig) -> None:
    dark = is_dark()
    c1, c2 = st.columns(2)
    with c1.container(border=True, key="chart_radar"):
        plot(charts.category_radar(df, dark), key="radar")
    with c2.container(border=True, key="chart_sun"):
        plot(charts.sunburst(df, dark), key="sunburst")

    gaps = analytics.coverage_gaps(report.test_cases, list(Category))
    st.html(ui.section("Close coverage gaps", "Generate more"))
    with st.container(border=True, key="gap_card"):
        if gaps:
            st.markdown(f"**{len(gaps)}** of 12 categories have no test case yet. Pick the ones you care about "
                        "and the AI will add cases for them, keeping your existing cases and review notes.")
        else:
            st.markdown("Every category has at least one case. You can still add more cases for any category.")
        options = list(Category)
        picked = st.multiselect("Categories to add", options, default=gaps or None, format_func=lambda c: c.value,
                                key="gap_cats", placeholder="Choose categories")
        a, b = st.columns([2, 1], vertical_alignment="bottom")
        n = a.slider("How many new cases", 1, 10, min(max(len(picked), 3), 10), key="gap_n")
        if b.button("Generate more", type="primary", icon=":material/add_circle:", width="stretch",
                    disabled=not picked, key="gap_go"):
            label = PROVIDERS[cfg.provider].label.split(" (")[0]
            with st.spinner(f"Adding cases with {label}…"):
                try:
                    updated, added = extend_report(report, picked, n, cfg)
                except ProviderError as exc:
                    st.error(str(exc), icon=":material/error:")
                    return
            if not added:
                st.warning("No new, non-duplicate cases came back. Try other categories or another model.",
                           icon=":material/info:")
                return
            get_storage().save(updated)
            set_report(updated)
            st.session_state["flash"] = f"Added {added} new test case{'s' if added != 1 else ''}"
            st.rerun()
        if cfg.provider != report.settings.provider:
            st.caption(f"New cases will use the provider selected in the sidebar ({PROVIDERS[cfg.provider].label}).")


FILTER_KEYS = ("flt_cat", "flt_risk", "flt_status")


def filter_bar(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    search, filt, view = st.columns([6, 2, 3], vertical_alignment="center", gap="small")
    query = search.text_input("Search test cases", placeholder="Search cases…", icon=":material/search:",
                              key="flt_query", label_visibility="collapsed")
    active = sum(bool(st.session_state.get(k)) for k in FILTER_KEYS)
    with filt.popover(f"Filters{f' ({active})' if active else ''}", icon=":material/filter_list:", width="stretch"):
        cats = st.multiselect("Category", sorted(df["category"].unique()), key="flt_cat", placeholder="All categories")
        levels = st.multiselect("Risk level", RISK_LABELS, key="flt_risk", placeholder="All risk levels")
        statuses = st.multiselect("Status", STATUSES, key="flt_status", placeholder="All statuses")
        sort = st.selectbox("Sort by", list(SORTS), key="flt_sort")
        if active and st.button("Clear filters", icon=":material/close:", width="stretch", key="clear_flt_pop"):
            clear_filters()
    view.segmented_control("View", ["Cards", "Table"], default="Cards", key="flt_view",
                           label_visibility="collapsed", width="stretch")

    out = df
    if cats:
        out = out[out["category"].isin(cats)]
    if levels:
        out = out[out["risk_level"].isin(levels)]
    if statuses:
        out = out[out["status"].isin(statuses)]
    if query:
        blob = (out["title"] + " " + out["scenario"] + " " + out["expected_result"] + " " + out["input_data"]).str.lower()
        out = out[blob.str.contains(query.lower(), regex=False)]

    key = SORTS[sort]
    if key == "risk":
        out = out.assign(_r=out["risk_level"].map({lv.value: i for i, lv in enumerate(RISK_ORDER)}).astype(int))
        out = out.sort_values(["_r", "risk_score"], ascending=[True, False]).drop(columns="_r")
    else:
        out = out.sort_values(key)
    return out, query


def clear_filters() -> None:
    for k in ("flt_query", *FILTER_KEYS):
        st.session_state.pop(k, None)
    st.rerun()


def update_case(tc_id: str, field: str, state_key: str) -> None:
    report = current_report()
    if report is None:
        return
    for tc in report.test_cases:
        if tc.id == tc_id:
            setattr(tc, field, st.session_state[state_key])
            save_report()
            return


def bulk_update(report: GenerationReport, ids: list[str], **fields) -> None:
    rk = run_key(report)
    for tc in report.test_cases:
        if tc.id in ids:
            for k, v in fields.items():
                setattr(tc, k, v)
                st.session_state.pop(f"rv_{rk}_{tc.id}_{k}", None)
    st.session_state.pop("editor", None)
    save_report()


def bulk_bar(report: GenerationReport, ids: list[str]) -> None:
    info, actions = st.columns([3, 2], vertical_alignment="center")
    info.caption(f"Showing **{len(ids)}** of {len(report.test_cases)} test cases · sorted by "
                 f"{st.session_state.get('flt_sort', 'Highest risk first').lower()}")
    with actions.popover(f"Bulk actions ({len(ids)})", icon=":material/done_all:", width="stretch"):
        st.caption("Applies to every case currently shown.")
        status = st.selectbox("Set status", STATUSES, key="bulk_status")
        if st.button("Apply status", icon=":material/check:", width="stretch", key="bulk_apply"):
            bulk_update(report, ids, status=status)
            st.session_state["flash"] = f"Set {len(ids)} case(s) to {status}"
            st.rerun()
        x, y = st.columns(2)
        if x.button("Include all", width="stretch", key="bulk_inc"):
            bulk_update(report, ids, include=True)
            st.rerun()
        if y.button("Exclude all", width="stretch", key="bulk_exc"):
            bulk_update(report, ids, include=False)
            st.rerun()


def case_cards(report: GenerationReport, ids: list[str]) -> None:
    by_id = {c.id: c for c in report.test_cases}
    rk = run_key(report)
    for tc_id in ids:
        tc = by_id[tc_id]
        with st.container(border=True, key=f"case_{rk}_{tc.id}"):
            st.html(ui.case_header(tc))
            with st.expander("Steps, expected result & suggested fix", icon=":material/list_alt:"):
                st.html(ui.case_details(tc))
                if st.toggle("Show as Gherkin", key=f"gk_{rk}_{tc.id}"):
                    st.code(gherkin_scenario(tc), language="gherkin")
                st.markdown('<p class="ecf-eyebrow" style="margin-top:.8rem">Review</p>', unsafe_allow_html=True)
                s1, s2 = st.columns([2, 1], vertical_alignment="bottom")
                k_status, k_inc, k_notes = (f"rv_{rk}_{tc.id}_{f}" for f in ("status", "include", "notes"))
                s1.selectbox("Status", STATUSES, index=STATUSES.index(tc.status) if tc.status in STATUSES else 0,
                             key=k_status, on_change=update_case, args=(tc.id, "status", k_status))
                s2.toggle("Include in export", value=tc.include, key=k_inc,
                          on_change=update_case, args=(tc.id, "include", k_inc))
                st.text_area("Reviewer notes", value=tc.notes, key=k_notes, height=80,
                             placeholder="Observations, defect IDs, follow-ups…",
                             on_change=update_case, args=(tc.id, "notes", k_notes))


def case_table(report: GenerationReport, view: pd.DataFrame) -> None:
    edited = st.data_editor(
        view[["id", "include", "status", "risk_level", "risk_score", "category", "title", "expected_result", "notes"]],
        key="editor", hide_index=True, width="stretch",
        disabled=["id", "risk_level", "risk_score", "category", "title", "expected_result"],
        column_config={
            "id": st.column_config.TextColumn("ID", width="small", pinned=True),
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
    by_id = {c.id: c for c in report.test_cases}
    changed = False
    for _, row in edited.iterrows():
        tc = by_id.get(row["id"])
        new = {"status": row["status"], "include": bool(row["include"]), "notes": row["notes"] or ""}
        if tc and any(getattr(tc, k) != v for k, v in new.items()):
            for k, v in new.items():
                setattr(tc, k, v)
            changed = True
    if changed:
        save_report()
        st.rerun()


def test_cases_tab(report: GenerationReport, df: pd.DataFrame) -> None:
    view, _ = filter_bar(df)
    if view.empty:
        st.info("No test cases match your search or filters.", icon=":material/filter_alt_off:")
        if st.button("Clear search & filters", icon=":material/close:"):
            clear_filters()
        return
    bulk_bar(report, list(view["id"]))
    if st.session_state.get("flt_view") == "Table":
        case_table(report, view)
    else:
        case_cards(report, list(view["id"]))


def file_stem(report: GenerationReport) -> str:
    stem = "".join(ch if ch.isalnum() else "_" for ch in report.analysis.system_name.lower()).strip("_")
    return stem[:40] or "edgecase_foundry"


def export_card(col, title: str, icon: str, text: str, label: str, data, name: str, mime: str, primary=False) -> None:
    with col.container(border=True, height="stretch", key=f"exp_{name.rsplit('.', 1)[-1]}"):
        st.markdown(f"#### :material/{icon}: {title}")
        st.caption(text)
        st.download_button(label, data, name, mime, type="primary" if primary else "secondary",
                           icon=":material/download:", width="stretch")


def export_tab(report: GenerationReport) -> None:
    selected = [c for c in report.test_cases if c.include]
    st.markdown(f"**{len(selected)}** of {len(report.test_cases)} test cases are included. "
                "Turn off *Include in export* on a case (or use Bulk actions) to leave it out.")
    if not selected:
        st.warning("Nothing is selected for export.", icon=":material/block:")
        return
    stem = file_stem(report)
    ids = tuple(c.id for c in selected)
    export = report.model_copy(update={"test_cases": selected})
    r1 = st.columns(3)
    export_card(r1[0], "PDF report", "picture_as_pdf",
                "Formatted test plan with system analysis, risk summary, charts and every test case.",
                "Download PDF", pdf_bytes(report.model_dump_json(), ids), f"{stem}_test_plan.pdf",
                "application/pdf", primary=True)
    export_card(r1[1], "CSV", "table_view", "Opens in Excel or Google Sheets; import into Jira, TestRail or others.",
                "Download CSV", to_csv(selected), f"{stem}_test_cases.csv", "text/csv")
    export_card(r1[2], "Gherkin", "code", "A .feature file with Given / When / Then scenarios for BDD tools.",
                "Download .feature", to_gherkin(report, selected), f"{stem}.feature", "text/plain")
    r2 = st.columns(3)
    export_card(r2[0], "Markdown", "article", "Readable test plan for GitHub, Notion, Confluence or a wiki.",
                "Download Markdown", to_markdown(report, selected), f"{stem}_test_plan.md", "text/markdown")
    export_card(r2[1], "JSON", "data_object", "Complete structured data, including the system analysis and settings.",
                "Download JSON", export.model_dump_json(indent=2), f"{stem}_test_plan.json", "application/json")
    with r2[2].container(border=True, height="stretch", key="exp_preview"):
        st.markdown("#### :material/visibility: Preview")
        st.caption("See the Gherkin or Markdown before downloading.")
        with st.popover("Open preview", icon=":material/preview:", width="stretch"):
            fmt = st.segmented_control("Format", ["Gherkin", "Markdown"], default="Gherkin", key="preview_fmt")
            if fmt == "Markdown":
                st.code(to_markdown(report, selected[:3]), language="markdown")
            else:
                st.code(to_gherkin(report, selected[:3]), language="gherkin")
            st.caption("Showing the first 3 cases.")


def results_section(report: GenerationReport, cfg: ProviderConfig) -> None:
    results_header(report)
    idx = analytics.risk_index(report.test_cases)
    prog = analytics.review_progress(report.test_cases)
    st.html(ui.kpi_grid(report.test_cases, idx, f"{analytics.risk_index_label(idx)} · {prog['reviewed_pct']}% reviewed"))
    df = to_dataframe(report.test_cases)
    tabs = st.tabs([
        ":material/dashboard: Overview",
        f":material/checklist: Test cases ({len(report.test_cases)})",
        ":material/radar: Coverage",
        ":material/download: Export",
        ":material/description: Input",
    ])
    with tabs[0]:
        overview_tab(report, df)
    with tabs[1]:
        test_cases_tab(report, df)
    with tabs[2]:
        coverage_tab(report, df, cfg)
    with tabs[3]:
        export_tab(report)
    with tabs[4]:
        st.markdown("##### System description")
        st.markdown(f"<p style='max-width:75ch;white-space:pre-wrap'>{ui.esc(report.description)}</p>",
                    unsafe_allow_html=True)
        if report.settings.domain_hint:
            st.markdown(f"**Extra context:** {ui.esc(report.settings.domain_hint)}")


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #


def workspace_page() -> None:
    cfg, settings = st.session_state["_cfg"]
    report = current_report()
    if report:
        if st.session_state.pop("celebrate", False):
            st.balloons()
        results_section(report, cfg)
        with st.expander("Analyse another system", icon=":material/edit:"):
            input_section(cfg, settings)
    else:
        st.html(ui.hero())
        input_section(cfg, settings)
        st.html(ui.section("How it works", "Four steps"))
        st.html(ui.how_it_works())
        st.html(ui.section("What you get", "Features"))
        st.html(ui.empty_state())


def history_page() -> None:
    dark = is_dark()
    st.html(ui.hero("History & trends", "Every test plan you generate is saved. Compare risk across plans and "
                    "reopen any of them.", ("Saved automatically", "Risk trends", "Reopen any plan")))
    rows = get_storage().trend(24)
    if not rows:
        st.info("No test plans yet. Generate one on the Workspace page and it will appear here.",
                icon=":material/history:")
        if st.button("Go to Workspace", type="primary", icon=":material/arrow_forward:"):
            st.switch_page(PAGES["workspace"])
        return
    total_cases = sum(r["total"] for r in rows)
    crit = sum(r["Critical"] for r in rows)
    st.html(
        '<div class="ecf-kpis ecf-stagger">'
        f'<div class="ecf-kpi"><div class="ecf-kpi-label">Test plans</div><div class="ecf-kpi-value">{len(rows)}</div>'
        '<div class="ecf-kpi-sub">saved in history</div></div>'
        f'<div class="ecf-kpi"><div class="ecf-kpi-label">Test cases</div><div class="ecf-kpi-value">{total_cases}</div>'
        '<div class="ecf-kpi-sub">across all plans</div></div>'
        f'<div class="ecf-kpi" style="--kpi-accent:#dc3c3d"><div class="ecf-kpi-label">{ui.risk_icon("Critical")}Critical'
        f'</div><div class="ecf-kpi-value">{crit}</div><div class="ecf-kpi-sub">across all plans</div></div>'
        f'<div class="ecf-kpi" style="--kpi-accent:#7a5af8"><div class="ecf-kpi-label">Avg risk score</div>'
        f'<div class="ecf-kpi-value">{sum(r["avg_score"] for r in rows) / len(rows):.1f}</div>'
        '<div class="ecf-kpi-sub">out of 25</div></div></div>'
    )
    with st.container(border=True, key="chart_hist"):
        plot(charts.history_trend(rows, dark), key="hist_trend")
    if len(rows) > 1:
        with st.container(border=True, key="chart_histavg"):
            plot(charts.history_avg(rows, dark), key="hist_avg")

    st.html(ui.section("All test plans", "Newest first"))
    current = current_report()
    for r in reversed(rows):
        is_current = current is not None and current.run_id == r["id"]
        left, right = st.columns([5, 1], vertical_alignment="center")
        left.html(ui.run_row(r, is_current))
        if right.button("Open", key=f"hist_open_{r['id']}", icon=":material/open_in_new:", width="stretch",
                        disabled=is_current):
            open_run(r["id"])


def guide_page() -> None:
    dark = is_dark()
    st.html(ui.hero("Risk guide", "How EdgeCase Foundry scores and categorises every test case, so results stay "
                    "consistent whichever AI model you use.", ("Likelihood 1–5", "Impact 1–5", "Score 1–25",
                                                               "12 categories")))
    left, right = st.columns([3, 2])
    with left.container(border=True, key="chart_rubric"):
        plot(charts.rubric_heatmap(dark), key="rubric")
    with right:
        st.html(ui.section("Levels", "Rubric"))
        for level, rule, action in risk.RUBRIC_TABLE:
            st.html(f'<div class="ecf-card ecf-anim" style="margin-bottom:.6rem"><h4>{ui.risk_pill(level)}</h4>'
                    f'<p style="margin:0" class="ecf-muted"><b style="color:var(--ecf-ink)">{ui.esc(rule)}.</b> '
                    f'{ui.esc(action)}</p></div>')
        st.caption("Security & Access and Data Integrity cases with impact ≥ 4 are never rated below High.")
    a, b = st.columns(2)
    with a:
        st.html(ui.section("Likelihood scale", "How often"))
        st.html(ui.scale_table(risk.LIKELIHOOD_SCALE))
    with b:
        st.html(ui.section("Impact scale", "How bad"))
        st.html(ui.scale_table(risk.IMPACT_SCALE))
    st.html(ui.section("Edge-case categories", "What gets tested"))
    st.html(ui.category_tiles())


PAGES = {
    "workspace": st.Page(workspace_page, title="Workspace", icon=":material/science:", default=True),
    "history": st.Page(history_page, title="History & trends", icon=":material/insights:", url_path="history"),
    "guide": st.Page(guide_page, title="Risk guide", icon=":material/menu_book:", url_path="guide"),
}


def main() -> None:
    nav = st.navigation(list(PAGES.values()), position="top")
    top_bar(show_steps=nav.title == "Workspace")
    st.session_state["_cfg"] = sidebar()
    if msg := st.session_state.pop("flash", None):
        st.toast(msg, icon=":material/check_circle:")
    nav.run()
    st.html(
        '<footer class="ecf-footer">Generated test cases are a planning aid. Review them for correctness and '
        'relevance before use; verifying real behaviour requires running the software in a test environment.</footer>'
    )


main()
