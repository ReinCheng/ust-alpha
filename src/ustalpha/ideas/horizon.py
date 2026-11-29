"""Sort catalog entries into books by holding period, so each book can be researched on its own.

Books (holding period of the trade, not the data frequency):
    A_intraday_5_60m   5-60 minutes (the core 5-30 minute book)
    B_intraday_hours   1 hour to the end of the session
    C_overnight_1_2d   overnight to 2 sessions
    D_multiday_3_10d   3-10 sessions
    E_weeks_plus       2 weeks or longer
    F_conditioner      slow state that gates or sizes other trades (regime filters)
    G_method_tool      methods, libraries, data tools; not a trade by itself

Rounds 1-3 ran under an intraday-only contract, so slower trades were often labelled
"daily conditioner". ``research/ideas/horizon_overrides.csv`` (id, horizon_class, horizon_min,
by, note) re-tags them under the round-4 scope; the catalog build applies it before classifying.
"""

from __future__ import annotations

import re

BOOKS = {
    "A_intraday_5_60m": "Intraday 5-60 min (core 5-30 min book)",
    "B_intraday_hours": "Intraday, 1 hour to end of session",
    "C_overnight_1_2d": "Overnight to 2 days",
    "D_multiday_3_10d": "Multi-day, 3-10 days",
    "E_weeks_plus": "Weeks or longer",
    "F_conditioner": "Conditioners and regime filters (gate or size other trades)",
    "G_method_tool": "Methods, tools and data (not a trade by themselves)",
}
_CLASS_TO_BOOK = {
    "daily": "C_overnight_1_2d",
    "multiday": "D_multiday_3_10d",
    "weekly_plus": "E_weeks_plus",
}
_UNIT_MIN = {"min": 1.0, "hour": 60.0, "hr": 60.0, "day": 1440.0, "session": 1440.0,
             "week": 7 * 1440.0, "month": 30 * 1440.0, "quarter": 90 * 1440.0}  # fmt: skip
_TOOL_CATEGORIES = {"ml_method"}
_TOOL_SOURCES = {"repo", "skill"}


def holding_minutes(text: str) -> float | None:
    """Upper end of the first number range in ``text``, in minutes (bare numbers are minutes)."""
    t = text.lower()
    if "overnight" in t:
        return 16 * 60.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|\u2013)?\s*(\d+(?:\.\d+)?)?\s*([a-z]+)?", t)
    if m is None:
        return None
    hi = float(m.group(2) or m.group(1))
    unit = m.group(3) or "min"
    for k, mult in _UNIT_MIN.items():
        if unit.startswith(k):
            return hi * mult
    return hi  # unknown word after the number (e.g. "60 (auction ...)"): minutes


def book_for_minutes(minutes: float) -> str:
    """Book code for a holding period in minutes (A..E)."""
    if minutes <= 60:
        return "A_intraday_5_60m"
    if minutes < 16 * 60:
        return "B_intraday_hours"
    if minutes <= 2 * 1440:
        return "C_overnight_1_2d"
    if minutes <= 10 * 1440:
        return "D_multiday_3_10d"
    return "E_weeks_plus"


def classify(
    horizon_min: str, horizon_class: str, trade_type: str, category: str, source_type: str = ""
) -> str:
    """Book code for one entry; see module docstring for the rules' order."""
    h = horizon_min.lower()
    tool = category in _TOOL_CATEGORIES or source_type in _TOOL_SOURCES
    if tool or h.strip() in {"any", "n/a", ""}:
        return "G_method_tool"
    if trade_type == "conditioner" or "conditioner" in h:
        return "F_conditioner"
    minutes = holding_minutes(h)
    if horizon_class in _CLASS_TO_BOOK and (minutes is None or minutes > 60):
        return _CLASS_TO_BOOK[horizon_class]
    if minutes is None:
        return "A_intraday_5_60m" if horizon_class == "intraday" else "G_method_tool"
    return book_for_minutes(minutes)
