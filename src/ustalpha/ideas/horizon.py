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

import pandas as pd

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
# unit words, matched exactly after stripping a plural "s" (so "hold" is not "hour")
_UNIT_MIN = {"m": 1.0, "min": 1.0, "minute": 1.0, "h": 60.0, "hr": 60.0, "hour": 60.0,
             "d": 1440.0, "day": 1440.0, "session": 1440.0, "w": 7 * 1440.0, "wk": 7 * 1440.0,
             "week": 7 * 1440.0, "month": 30 * 1440.0, "quarter": 90 * 1440.0}  # fmt: skip
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
_TOOL_CATEGORIES = {"ml_method"}
_TOOL_SOURCES = {"repo", "skill"}


def holding_minutes(text: str) -> float | None:
    """Upper end of the first number range in ``text``, in minutes (bare numbers are minutes)."""
    t = _CLOCK.sub(" ", text.lower())  # "09:00-14:00 ET" is a time of day, not a holding period
    if "overnight" in t:
        return 16 * 60.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:(?:-|to|\u2013)\s*(\d+(?:\.\d+)?))?\s*([a-z]+)?", t)
    if m is None:
        return None
    hi = float(m.group(2) or m.group(1))
    unit = m.group(3) or "min"
    mult = _UNIT_MIN.get(unit) or _UNIT_MIN.get(unit.removesuffix("s"))
    return hi * mult if mult else hi  # unknown word after the number: minutes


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
    horizon_min: str,
    horizon_class: str,
    trade_type: str,
    category: str,
    source_type: str = "",
    *,
    retagged: bool = False,
) -> str:
    """Book code for one entry.

    ``retagged`` = the author re-tagged the entry as a trade with its own holding period
    (``horizon_overrides.csv``); that decision beats the original ``trade_type`` and source type.
    """
    h = horizon_min.lower()
    if not retagged:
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


def assign_books(cat: pd.DataFrame, overrides: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return ``cat`` with re-tags applied and a ``book`` column.

    ``overrides`` has columns ``id, horizon_class, horizon_min, by``: a non-empty ``horizon_class``
    re-files the entry as a trade with that holding period; an empty one confirms it as a
    conditioner (only ``horizon_min`` is updated, if given).
    """
    out = cat.copy()
    out["horizon_retagged_by"] = ""
    retagged = pd.Series(False, index=out.index)
    if overrides is not None and len(overrides):
        ov = overrides.drop_duplicates("id", keep="last").set_index("id")
        hit = out["id"].isin(ov.index)
        for col in ("horizon_class", "horizon_min"):
            new = out.loc[hit, "id"].map(ov[col]).fillna("")
            out.loc[hit, col] = new.where(new != "", out.loc[hit, col])
        out.loc[hit, "horizon_retagged_by"] = out.loc[hit, "id"].map(ov["by"])
        retagged = hit & out["id"].map(ov["horizon_class"]).fillna("").ne("")
    out["book"] = [
        classify(h, hc, tt, c, st, retagged=rt)
        for h, hc, tt, c, st, rt in zip(
            out["horizon_min"], out["horizon_class"], out["trade_type"], out["category"],
            out["source_type"], retagged, strict=True,
        )
    ]  # fmt: skip
    return out
