"""Shared loading for round-3 quick tests (exploratory; see notebooks/02_r3_quicktests.ipynb)."""

from __future__ import annotations

import pandas as pd

from ustalpha.data.databento_local import load_panel_1m

COLS = [
    "mid_px",
    "high",
    "low",
    "close",
    "volume",
    "spread_bps",
    "bid_sz",
    "ask_sz",
    "is_outage_day",
    "minute_of_day_et",
    "mid_ret_1m",
    "fwd_mid_5m_bps",
    "fwd_mid_15m_bps",
    "fwd_mid_30m_bps",
    "exec_half_spread_1s_bps",
]
MICRO = ["ofi_norm_1m", "tfi_norm_1m", "obi_end_1m", "rv_var_1m", "avg_depth_1m"]


def load(symbols: list[str]) -> pd.DataFrame:
    """1-minute panel + micro features for ``symbols``, outage days removed, ET helper columns."""
    p = load_panel_1m(symbols, columns=COLS)
    m = load_panel_1m(symbols, columns=MICRO, panel="panel_1m_micro")
    p = p.merge(m[["symbol", "bar_end_utc", *MICRO]], on=["symbol", "bar_end_utc"], how="left")
    p = p[~p["is_outage_day"]].copy()
    et = p["bar_end_utc"].dt.tz_convert("America/New_York")
    p["et"] = et
    p["day"] = et.dt.date
    p["hhmm"] = et.dt.hour * 100 + et.dt.minute
    return p
