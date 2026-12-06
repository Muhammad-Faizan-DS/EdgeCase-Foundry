"""Conversions between test cases and pandas DataFrames."""

from __future__ import annotations

import pandas as pd

from .models import RISK_ORDER, TestCase

COLUMNS = [
    "id", "title", "category", "risk_level", "risk_score", "likelihood", "impact", "scenario",
    "preconditions", "test_steps", "input_data", "expected_result", "suggested_improvement",
    "risk_rationale", "status", "include", "notes",
]

RISK_LABELS = [r.value for r in RISK_ORDER]


def to_dataframe(cases: list[TestCase]) -> pd.DataFrame:
    rows = []
    for c in cases:
        d = c.model_dump(mode="json")
        d["preconditions"] = "\n".join(c.preconditions)
        d["test_steps"] = "\n".join(f"{i}. {s}" for i, s in enumerate(c.test_steps, 1))
        rows.append(d)
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["risk_level"] = pd.Categorical(df["risk_level"], categories=RISK_LABELS, ordered=True)
    return df


def to_csv(cases: list[TestCase]) -> bytes:
    df = to_dataframe(cases).drop(columns=["include"])
    df.columns = [c.replace("_", " ").title() for c in df.columns]
    return df.to_csv(index=False).encode("utf-8-sig")  # BOM so Excel opens UTF-8 correctly
