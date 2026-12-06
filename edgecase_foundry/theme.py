"""Shared colour tokens for charts, the UI and the PDF.

Risk levels are an ordered *status* scale, so they use the fixed status palette
(good / warning / serious / critical), always paired with a text label.
"""

INK = "#191919"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SERIES_PRIMARY = "#257de0"  # single-series magnitude (blue, categorical slot 1)

RISK_COLORS = {
    "Critical": "#dc3c3d",
    "High": "#f18a59",
    "Medium": "#fbb315",
    "Low": "#0aac23",
}
RISK_TEXT_ON_FILL = {"Critical": "#ffffff", "High": "#ffffff", "Medium": "#0b0b0b", "Low": "#ffffff"}
RISK_ICONS = {"Critical": "⛔", "High": "▲", "Medium": "◆", "Low": "●"}
