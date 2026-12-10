# ruff: noqa: N806
"""STATEWF-1 screen T: the frozen CLOCKWF-1 machine on market states instead of clocks (batch 48).

Binding text: card STATEWF-1 of ``research/signals/L0/batch_2026-12-10_b48_statewf.md``; the
rulings are in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked) for the calendar, the six Treasury roots and the red pack (marks, DV01 units, desk-v1 /
tick-v1 costs), the OPS-1 footprint, equal-risk sizing, the netted book ledger, the statistics and
the seal guard. New here: the 20 market states (one dropped for lack of data), their trailing
tercile cells, the H1 / H5 mark-to-mark positions and the cell's daily training P&L. Run from the
repo root::

    uv run --locked python research/signals/L0/claude/b48t/run_b48t.py

Default: test years 2013-2024, nothing dated 2025-01-01 or later is read; writes ``results.json``
and ``trials.jsonl``. ``--post-pass-read`` is the card's single frozen read (Claude only, after a
pass): it loads data through 2026-11-30, tests 2025-2026 and writes ``results_postpass.json``.
Outputs are aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type DayArray = npt.NDArray[np.datetime64]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b48t", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = _load_frozen()

CARD: Final = "STATEWF-1"
CANDIDATE: Final = "STATEWF-1/H1/b48t"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
INFO: Final = "2013-2018"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"

HORIZONS: Final = (1, 5)
TERCILES: Final = ("top", "bottom")
TERCILE_WINDOW: Final = 750  # trailing sessions, D included
TERCILE_MIN_VALID: Final = 700  # of those 750, with a known state value
T_MIN: Final = 2.5
MIN_ACTIVE: Final = 250
Z_REPORTS: Final = 52  # weekly z-scores: trailing 52 reports, the current one included
PRE_START: Final = date(2006, 1, 1)  # pre-futures sessions (VIX trading days) for macro states
PLACEBO_MIN_SHIFT: Final = 250
N_PLACEBO: Final = 200
SEED: Final = 20261210
PASS_CORR: Final = 0.3
NY: Final = "America/New_York"
INSTRUMENT_NAMES: Final = tuple(F.INSTRUMENTS)
NEVER: Final = np.iinfo(np.int64).max


@dataclass(frozen=True, slots=True, kw_only=True)
class StateDoc:
    """Source, transform and publication lag of one state (written to REPORT.md before results)."""

    name: str
    source: str
    transform: str
    known_at_d: str


STATES: Final = (
    StateDoc(
        name="zn_ret20",
        source="ZN 15:00 marks (harness treasury_marks via the frozen machine; rates_1m panel)",
        transform="sum of the 20 daily mark-to-mark long returns (bp per DV01 unit) to mark D",
        known_at_d="lag 0: the mark of D is the close of the bar ending 15:00",
    ),
    StateDoc(
        name="zn_rv20",
        source="ZN 15:00 marks",
        transform="sd of the 20 daily mark-to-mark returns to mark D",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="slope_2s10s_chg20",
        source="ZT and ZN 15:00 marks",
        transform="sum20(ZT return) - sum20(ZN return): the 20-session change of the futures-"
        "implied 10y minus 2y yield, bp (return per DV01 unit = minus the yield change)",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="zn_ret5",
        source="ZN 15:00 marks",
        transform="sum of the 5 daily returns to mark D",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="es_ret5",
        source="ES front contract (ref/v1/rolls_volume: the previous session's volume leader), "
        "close of the last 1-minute bar starting 14:00-14:59 New York (norm/v1/ohlcv-1m)",
        transform="sum of the 5 same-contract daily log returns to the D 15:00 price",
        known_at_d="lag 0 (bar closes at 15:00)",
    ),
    StateDoc(
        name="vix_level",
        source="FRED VIXCLS (data/macro/vix.csv)",
        transform="level",
        known_at_d="lag 1 session (the close of D prints at 16:15 New York, after the mark)",
    ),
    StateDoc(
        name="vix_chg5",
        source="FRED VIXCLS",
        transform="known value at D minus known value at D-5",
        known_at_d="lag 1 session",
    ),
    StateDoc(
        name="cl_ret5",
        source="CL front contract, 15:00 price as for ES",
        transform="sum of 5 same-contract daily log returns",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="6e_ret5",
        source="6E front contract, 15:00 price as for ES",
        transform="sum of 5 same-contract daily log returns",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="be10_chg20",
        source="FRED T10YIE (data/macro/tips_fred, column t10yie_pct)",
        transform="20-session change of the known value, bp",
        known_at_d="the file's available_at stamp (median about 1.8 days after the date, never "
        "less than the card's one day)",
    ),
    StateDoc(
        name="swap_spread_chg20",
        source="data/swaps/v1/swap_spread: 15:00 mark, primary benchmark (LIBOR to 2023-04-14, "
        "SOFR after), Treasury leg = GSW; mean spread_bp of the 2y, 3y and 5y tenors (no 4y "
        "on disk)",
        transform="20-session change of the known value; undefined when the two ends use "
        "different benchmarks",
        known_at_d="the file's available_at stamp (GSW leg: 14 days before 2021, about 1 day "
        "after)",
    ),
    StateDoc(
        name="rrp_chg20",
        source="FRED RRPONTSYD (data/macro/rrp.csv), USD bn",
        transform="20-session change of the known value",
        known_at_d="lag 1 session (conservative: the NY Fed posts results at 13:15 New York the "
        "same day; this file is FRED's next-day copy)",
    ),
    StateDoc(
        name="tga_chg20",
        source="Daily Treasury Statement operating cash (data/macro/dts_operating_cash.csv): "
        "TGA closing balance; 'Federal Reserve Account' closing balance before 2021-10-01",
        transform="20-session change of the known value",
        known_at_d="lag 2 sessions (the statement for D is posted about 16:00 New York on the "
        "next business day)",
    ),
    StateDoc(
        name="tff_lev_z",
        source="CFTC TFF futures-only, ZN (contract code 043602): leveraged funds long - short",
        transform=f"z-score over the trailing {Z_REPORTS} weekly reports",
        known_at_d="from the 15:00 mark of the Monday after the release date (available_at)",
    ),
    StateDoc(
        name="tff_am_z",
        source="CFTC TFF futures-only, ZN: asset managers long - short",
        transform=f"z-score over the trailing {Z_REPORTS} weekly reports",
        known_at_d="from the 15:00 mark of the Monday after the release date",
    ),
    StateDoc(
        name="epu_mean20",
        source="Daily news EPU index (data/epu/daily_news.csv)",
        transform="mean of the known value over the last 20 sessions",
        known_at_d="lag 1 session (the day's index is posted the next day)",
    ),
    StateDoc(
        name="zn_iv",
        source="data/features/v1/zn_option_iv constant_maturity, 30-day ATM implied volatility "
        "in yield bp per day (atm_iv_yield_bp_per_day)",
        transform="level",
        known_at_d="the file's available_at stamp (13:00 New York the next day: D-1's value at "
        "mark D)",
    ),
    StateDoc(
        name="zn_zf_rel5",
        source="ZN and ZF 15:00 marks",
        transform="sum5(ZN return) - sum5(ZF return), bp per DV01 unit",
        known_at_d="lag 0",
    ),
    StateDoc(
        name="pd_coupon_z",
        source="NY Fed primary dealer statistics (data/funding/nyfed_primary_dealer.parquet): "
        "net positions in Treasury coupons ex TIPS, sum of the maturity buckets "
        "(PDPUSGCS*NOP 2001-07..2013-03, PDPOSGSC-* from 2013-04; spliced)",
        transform=f"z-score over the trailing {Z_REPORTS} weekly reports",
        known_at_d="the file's available_at stamp (Thursday 16:15 New York after the Wednesday "
        "as-of date: known from the next session's mark)",
    ),
)
STATE_NAMES: Final = tuple(s.name for s in STATES)
DROPPED: Final = {
    "sofr_minus_iorb": "dropped: no IORB or IOER series on disk (data/raw/fred holds only "
    "TIPS and breakeven series; data/funding/nyfed_rates holds EFFR, SOFR and the target "
    "range, not the reserve rate). The card's 20 states become 19.",
}
LOADED_SOURCES: dict[str, str] = {}


# ------------------------------------------------------------------ configuration and seal


def make_config(test_years: Sequence[int] | None = None, *, post_pass: bool = False) -> Any:
    """Run configuration (the frozen machine's rule: any year after 2024 needs ``post_pass``)."""
    return F.make_config(test_years, post_pass=post_pass)


def guard(name: str, days: Any, end: date) -> None:
    """The frozen seal guard (raises ``F.SealError`` on any date after ``end``)."""
    F.guard(name, days, end)
    LOADED_SOURCES[name] = F.LOADED[name]


def check_seal(end: date) -> str:
    """Latest date loaded over every input; raise if it is after ``end``."""
    latest = max(F.LOADED.values())
    if latest > end.isoformat():
        msg = f"seal breached: {latest} > {end}"
        raise F.SealError(msg)
    return str(latest)


# ------------------------------------------------------------------ point-in-time helpers


def to_days(values: Any) -> DayArray:
    """Dates (``date``, strings or timestamps) as ``datetime64[D]``."""
    return np.asarray(pd.to_datetime(pd.Series(values)).to_numpy(), dtype="datetime64[D]")


def mark_ns(days: Sequence[date]) -> IntArray:
    """15:00 New York on each date, as UTC nanoseconds."""
    idx = pd.DatetimeIndex(pd.to_datetime(list(days))) + pd.Timedelta(hours=15)
    return idx.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8.astype(np.int64)


def utc_ns(values: Any) -> IntArray:
    """Timestamps (naive = UTC) as UTC nanoseconds."""
    ts = pd.DatetimeIndex(pd.to_datetime(pd.Series(values), utc=True))
    return ts.as_unit("ns").asi8.astype(np.int64)


def known_after_sessions(obs: DayArray, sessions: DayArray, marks: IntArray, lag: int) -> IntArray:
    """Time a value dated ``obs`` becomes known: the mark of the ``lag``-th session after it.

    ``lag`` >= 1 counts sessions strictly after the observation date (lag 1 = the next session).
    """
    if lag < 1:
        msg = "lag must be at least one session"
        raise ValueError(msg)
    pos = np.searchsorted(sessions, obs, side="right") + lag - 1
    out = np.full(len(obs), NEVER, dtype=np.int64)
    ok = pos < len(marks)
    out[ok] = marks[pos[ok]]
    return out


def monday_after(release_ns: IntArray) -> IntArray:
    """15:00 New York of the Monday strictly after each release's New York date (UTC ns)."""
    rel = pd.DatetimeIndex(pd.to_datetime(release_ns, utc=True)).tz_convert(NY)
    day = rel.normalize().tz_localize(None)
    ahead = 7 - day.day_of_week.to_numpy()  # Monday = 0 -> 7 days; Friday = 4 -> 3 days
    monday = day + pd.to_timedelta(ahead, unit="D")
    return mark_ns([d.date() for d in monday])


def asof(obs: DayArray, values: FloatArray, known: IntArray, marks: IntArray) -> FloatArray:
    """Value known at each mark: the latest-dated observation whose known time is <= the mark.

    Pure and causal: the value at a mark depends only on observations known by that mark.
    """
    ok = np.isfinite(values) & (known < NEVER)
    obs, values, known = obs[ok], values[ok], known[ok]
    out = np.full(len(marks), np.nan)
    if len(obs) == 0:
        return out
    order = np.argsort(obs, kind="stable")
    rank = np.empty(len(obs), dtype=np.int64)
    rank[order] = np.arange(len(obs))
    korder = np.argsort(known, kind="stable")
    best = np.maximum.accumulate(rank[korder])
    pos = np.searchsorted(known[korder], marks, side="right") - 1
    got = pos >= 0
    out[got] = values[order][best[pos[got]]]
    return out


def roll(x: FloatArray, k: int, how: str) -> FloatArray:
    """Trailing ``k``-session sum / mean / sd (all ``k`` values needed; D included)."""
    r = pd.Series(x).rolling(k, min_periods=k)
    match how:
        case "sum":
            out = r.sum()
        case "mean":
            out = r.mean()
        case "std":
            out = r.std(ddof=1)
        case _:
            msg = f"unknown rolling {how}"
            raise ValueError(msg)
    return out.to_numpy(dtype=float)


def change(x: FloatArray, k: int) -> FloatArray:
    """x[D] - x[D - k] (NaN for the first ``k`` sessions)."""
    out = np.full(len(x), np.nan)
    out[k:] = x[k:] - x[:-k]
    return out


def trailing_z(x: FloatArray, k: int) -> FloatArray:
    """z-score of each report against the trailing ``k`` reports (itself included)."""
    s = pd.Series(x)
    r = s.rolling(k, min_periods=k)
    return ((s - r.mean()) / r.std(ddof=1)).to_numpy(dtype=float)


def tercile_rank(
    x: FloatArray, window: int = TERCILE_WINDOW, min_valid: int = TERCILE_MIN_VALID
) -> FloatArray:
    """Mid-rank percentile of x[D] among the trailing ``window`` sessions (D included).

    Returns NaN unless x[D] is known and at least ``min_valid`` of the window are known. Top
    tercile = rank > 2/3, bottom = rank < 1/3 (ties share the mid rank, so a flat state is in
    neither). Uses x[D - window + 1 .. D] only.
    """
    n = len(x)
    pad = np.concatenate([np.full(window - 1, np.nan), x])
    w = sliding_window_view(pad, window)
    known = np.isfinite(w)
    nv = known.sum(axis=1)
    xi = x[:, None]
    less = (w < xi).sum(axis=1)
    eq = (w == xi).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        p = (less + 0.5 * eq) / nv
    ok = (nv >= min_valid) & np.isfinite(x)
    return np.where(ok, p, np.nan)[:n]


def tercile_masks(rank: FloatArray) -> dict[str, BoolArray]:
    """Top (rank > 2/3) and bottom (rank < 1/3) tercile masks."""
    with np.errstate(invalid="ignore"):
        return {"top": rank > 2.0 / 3.0, "bottom": rank < 1.0 / 3.0}


# ------------------------------------------------------------------ state sources


def _con() -> Any:
    return F._connect()


def _csv(path: Path, date_col: str, end: date, name: str, **kw: Any) -> pd.DataFrame:
    """Parse a CSV and cut it at ``end`` on load (before any use), then guard."""
    df = pd.read_csv(path, comment="#", **kw)
    df[date_col] = pd.to_datetime(df[date_col]).dt.date
    df = df.loc[df[date_col] <= end].reset_index(drop=True)
    guard(name, df[date_col], end)
    return df


def load_vix(end: date) -> pd.DataFrame:
    """FRED VIX close per date."""
    df = _csv(DATA_DIR / "macro" / "vix.csv", "date", end, "vix", na_values=["."])
    return df.dropna(subset=["vix"])


def pre_sessions(vix: pd.DataFrame, first: date) -> list[date]:
    """Sessions before the futures calendar: VIX trading days from ``PRE_START``."""
    return sorted(d for d in vix["date"] if PRE_START <= d < first)


def front_15h_returns(root: str, days: Sequence[date], end: date) -> FloatArray:
    """Same-contract log return of the front contract's 15:00 price into each master session.

    Price = close of the last 1-minute bar starting 14:00-14:59 New York of the session; the front
    of session d is ``rolls_volume``'s (previous session's volume leader). The return into d is
    log(p(d, f_d) / p(d', f_d)), d' = the previous master session; NaN if either price is missing.
    """
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    sql = """
        SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
        FROM read_parquet($path, hive_partitioning = true)
        WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
            AND hour(timezone('America/New_York', ts_event)) = 14
            AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
        GROUP BY session_date, instrument_id
    """
    rsql = """
        SELECT CAST(session_date AS DATE) AS session_date, CAST(front_id AS BIGINT) AS front_id
        FROM read_parquet($rolls) WHERE root = $root AND front_id IS NOT NULL
            AND CAST(session_date AS DATE) <= $end
    """
    with _con() as con:
        px = con.execute(sql, {"path": str(path), "y1": end.year, "end": end}).df()
        fr = con.execute(
            rsql,
            {
                "rolls": str(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"),
                "root": root,
                "end": end,
            },
        ).df()
    px["session_date"] = pd.to_datetime(px["session_date"]).dt.date
    fr["session_date"] = pd.to_datetime(fr["session_date"]).dt.date
    guard(f"ohlcv15:{root}", px["session_date"], end)
    guard(f"rolls:{root}", fr["session_date"], end)
    look = px.set_index(["session_date", "instrument_id"])["px"].astype(float)
    look = look[~look.index.duplicated()]
    front = dict(zip(fr["session_date"], fr["front_id"].astype(np.int64), strict=True))
    f = [front.get(d, -1) for d in days]
    now = look.reindex(pd.MultiIndex.from_arrays([list(days), f])).to_numpy(dtype=float)
    prev_days = [days[0], *days[:-1]]
    prev = look.reindex(pd.MultiIndex.from_arrays([prev_days, f])).to_numpy(dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(now / prev)
    r[0] = np.nan
    return r


def load_tips(end: date) -> pd.DataFrame:
    """T10YIE with its available_at stamp."""
    sql = """
        SELECT CAST(date AS DATE) AS d, t10yie_pct AS v, available_at
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= $y1 AND CAST(date AS DATE) <= $end
    """
    p = str(DATA_DIR / "macro" / "tips_fred" / "**" / "*.parquet")
    with _con() as con:
        df = con.execute(sql, {"p": p, "y1": end.year, "end": end}).df()
    guard("tips_fred", df["d"], end)
    return df


def load_swap_spread(end: date) -> pd.DataFrame:
    """Mean 2y/3y/5y swap spread to GSW at the 15:00 mark, primary benchmark, per date."""
    sql = """
        SELECT CAST(date AS DATE) AS d, benchmark, avg(spread_bp) AS v, count(*) AS k,
            max(available_at) AS available_at
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= $y1 AND CAST(date AS DATE) <= $end AND primary_benchmark
            AND mark = '15:00' AND treasury_source = 'gsw' AND tenor_years IN (2, 3, 5)
        GROUP BY ALL ORDER BY d
    """
    p = str(DATA_DIR / "swaps" / "v1" / "swap_spread" / "**" / "*.parquet")
    with _con() as con:
        df = con.execute(sql, {"p": p, "y1": end.year, "end": end}).df()
    guard("swap_spread", df["d"], end)
    return df.loc[df["k"] >= 2].reset_index(drop=True)


def load_tff(end: date) -> pd.DataFrame:
    """ZN futures-only TFF: leveraged-fund and asset-manager net positions per report."""
    sql = """
        SELECT CAST(report_date AS DATE) AS d, available_at,
            lev_money_long_contracts - lev_money_short_contracts AS lev,
            asset_mgr_long_contracts - asset_mgr_short_contracts AS am
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= $y1 AND CAST(report_date AS DATE) <= $end
            AND contract = 'ZN' AND contract_code = '043602' AND report_type = 'futures_only'
        ORDER BY d
    """
    p = str(DATA_DIR / "positioning" / "cftc_tff" / "**" / "*.parquet")
    with _con() as con:
        df = con.execute(sql, {"p": p, "y1": end.year, "end": end}).df()
    guard("cftc_tff", df["d"], end)
    if df["d"].duplicated().any():
        msg = "cftc_tff: duplicate ZN futures-only reports"
        raise ValueError(msg)
    return df


PD_OLD: Final = ("PDPUSGCS3LNOP", "PDPUSGCS36NOP", "PDPUSGCS611NOP", "PDPUSGCSM11NOP")
PD_NEW: Final = (
    "PDPOSGSC-L2",
    "PDPOSGSC-G2L3",
    "PDPOSGSC-G3L6",
    "PDPOSGSC-G6L7",
    "PDPOSGSC-G7L11",
    "PDPOSGSC-G11",
    "PDPOSGSC-G11L21",
    "PDPOSGSC-G21",
)
PD_SPLICE: Final = date(2013, 4, 1)


def load_primary_dealer(end: date) -> pd.DataFrame:
    """Net coupon positions (sum of buckets) per weekly as-of date, spliced at 2013-04."""
    sql = """
        SELECT CAST(asof_date AS DATE) AS d, keyid, value_usd_mn AS v, available_at
        FROM read_parquet($p) WHERE CAST(asof_date AS DATE) <= $end AND keyid IN $keys
    """
    p = str(DATA_DIR / "funding" / "nyfed_primary_dealer.parquet")
    with _con() as con:
        df = con.execute(sql, {"p": p, "end": end, "keys": [*PD_OLD, *PD_NEW]}).df()
    guard("nyfed_primary_dealer", df["d"], end)
    df["d"] = pd.to_datetime(df["d"]).dt.date
    era_old = df["keyid"].isin(PD_OLD)
    keep = (era_old & (df["d"] < PD_SPLICE)) | (~era_old & (df["d"] >= PD_SPLICE))
    df = df.loc[keep & df["v"].notna()]
    out = df.groupby("d").agg(v=("v", "sum"), available_at=("available_at", "max"), k=("v", "size"))
    return out.reset_index().sort_values("d").reset_index(drop=True)


def load_zn_iv(end: date) -> pd.DataFrame:
    """30-day constant-maturity ZN ATM implied vol, yield bp per day."""
    sql = """
        SELECT trade_date AS d, atm_iv_yield_bp_per_day AS v, available_at
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= $y1 AND trade_date <= $end AND target_days = 30
    """
    p = str(
        DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity" / "**" / "*.parquet"
    )
    with _con() as con:
        df = con.execute(sql, {"p": p, "y1": end.year, "end": end}).df()
    guard("zn_option_iv", df["d"], end)
    return df


def load_tga(end: date) -> pd.DataFrame:
    """TGA closing balance per record date (USD mn), across the 2021-10 format change."""
    df = _csv(
        DATA_DIR / "macro" / "dts_operating_cash.csv",
        "record_date",
        end,
        "dts_operating_cash",
        na_values=["null"],
        dtype={"account_type": str},
    )
    acct = df["account_type"].str.strip()
    new = df.loc[acct.eq("Treasury General Account (TGA) Closing Balance"), ["record_date"]]
    new = new.assign(v=df.loc[new.index, "open_today_bal"].astype(float), prio=0)
    mid = df.loc[acct.eq("Treasury General Account (TGA)"), ["record_date"]]
    mid = mid.assign(v=df.loc[mid.index, "close_today_bal"].astype(float), prio=1)
    old = df.loc[acct.eq("Federal Reserve Account"), ["record_date"]]
    old = old.assign(v=df.loc[old.index, "close_today_bal"].astype(float), prio=2)
    out = pd.concat([new, mid, old]).dropna(subset=["v"]).sort_values(["record_date", "prio"])
    out = out.drop_duplicates("record_date").rename(columns={"record_date": "d"})
    return out.reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class StateData:
    """State values on the extended calendar (pre-futures sessions, then the master sessions)."""

    series: dict[str, FloatArray]
    n_pre: int
    days: tuple[date, ...]


def build_states(cal: Any, bases: Mapping[str, Any], end: date) -> StateData:
    """All 19 states, each the value known at the 15:00 New York mark of each session."""
    vix = load_vix(end)
    pre = pre_sessions(vix, cal.days[0])
    days = (*pre, *cal.days)
    sess = to_days(days)
    marks = mark_ns(days)
    n_pre = len(pre)

    def pad(x: FloatArray) -> FloatArray:
        return np.concatenate([np.full(n_pre, np.nan), x])

    def lagged(obs_days: Any, vals: Any, lag: int) -> FloatArray:
        o = to_days(obs_days)
        return asof(
            o, np.asarray(vals, dtype=float), known_after_sessions(o, sess, marks, lag), marks
        )

    def stamped(obs_days: Any, vals: Any, avail: Any) -> FloatArray:
        return asof(to_days(obs_days), np.asarray(vals, dtype=float), utc_ns(avail), marks)

    r = {k: np.asarray(bases[k].r, dtype=float) for k in ("ZT", "ZF", "ZN")}
    out: dict[str, FloatArray] = {
        "zn_ret20": pad(roll(r["ZN"], 20, "sum")),
        "zn_rv20": pad(roll(r["ZN"], 20, "std")),
        "slope_2s10s_chg20": pad(roll(r["ZT"], 20, "sum") - roll(r["ZN"], 20, "sum")),
        "zn_ret5": pad(roll(r["ZN"], 5, "sum")),
    }
    fx = {root: front_15h_returns(root, cal.days, end) for root in ("ES", "CL", "6E")}
    out["es_ret5"] = pad(roll(fx["ES"], 5, "sum"))
    v = lagged(vix["date"], vix["vix"], 1)
    out["vix_level"] = v
    out["vix_chg5"] = change(v, 5)
    out["cl_ret5"] = pad(roll(fx["CL"], 5, "sum"))
    out["6e_ret5"] = pad(roll(fx["6E"], 5, "sum"))
    tips = load_tips(end)
    out["be10_chg20"] = change(stamped(tips["d"], tips["v"] * 100.0, tips["available_at"]), 20)
    sw = load_swap_spread(end)
    sw_v = stamped(sw["d"], sw["v"], sw["available_at"])
    sw_b = stamped(sw["d"], sw["benchmark"].eq("sofr").astype(float), sw["available_at"])
    same = np.full(len(sw_b), False)
    same[20:] = sw_b[20:] == sw_b[:-20]
    out["swap_spread_chg20"] = np.where(same, change(sw_v, 20), np.nan)
    rrp = _csv(DATA_DIR / "macro" / "rrp.csv", "date", end, "rrp", na_values=["."])
    out["rrp_chg20"] = change(lagged(rrp["date"], rrp["rrp"], 1), 20)
    tga = load_tga(end)
    out["tga_chg20"] = change(lagged(tga["d"], tga["v"], 2), 20)
    tff = load_tff(end)
    tff_known = monday_after(utc_ns(tff["available_at"]))
    for col, name in (("lev", "tff_lev_z"), ("am", "tff_am_z")):
        z = trailing_z(tff[col].to_numpy(dtype=float), Z_REPORTS)
        out[name] = asof(to_days(tff["d"]), z, tff_known, marks)
    epu = _csv(DATA_DIR / "epu" / "daily_news.csv", "date", end, "epu_daily")
    out["epu_mean20"] = roll(lagged(epu["date"], epu["epu_daily"], 1), 20, "mean")
    iv = load_zn_iv(end)
    out["zn_iv"] = stamped(iv["d"], iv["v"], iv["available_at"])
    out["zn_zf_rel5"] = pad(roll(r["ZN"], 5, "sum") - roll(r["ZF"], 5, "sum"))
    pdl = load_primary_dealer(end)
    pz = trailing_z(pdl["v"].to_numpy(dtype=float), Z_REPORTS)
    out["pd_coupon_z"] = asof(to_days(pdl["d"]), pz, utc_ns(pdl["available_at"]), marks)
    if tuple(out) != STATE_NAMES:
        msg = f"state order mismatch: {tuple(out)}"
        raise ValueError(msg)
    return StateData(series=out, n_pre=n_pre, days=days)


def masks_of(
    values: Mapping[str, FloatArray], n_pre: int
) -> tuple[dict[str, dict[str, BoolArray]], dict[str, int]]:
    """Tercile masks on the master sessions and each state's first session with a tercile."""
    masks: dict[str, dict[str, BoolArray]] = {}
    start: dict[str, int] = {}
    for s, x in values.items():
        rk = tercile_rank(x)[n_pre:]
        masks[s] = tercile_masks(rk)
        ok = np.flatnonzero(np.isfinite(rk))
        start[s] = int(ok[0]) if len(ok) else len(rk)
    return masks, start


def circular_shift(x: FloatArray, rng: np.random.Generator) -> tuple[FloatArray, int]:
    """Shift the known span of a state circularly by a random offset >= ``PLACEBO_MIN_SHIFT``."""
    ok = np.flatnonzero(np.isfinite(x))
    if len(ok) == 0:
        return x.copy(), 0
    a, b = int(ok[0]), int(ok[-1]) + 1
    span = b - a
    if span < 2 * PLACEBO_MIN_SHIFT + 1:
        msg = f"state span {span} too short for a shift of at least {PLACEBO_MIN_SHIFT}"
        raise ValueError(msg)
    k = int(rng.integers(PLACEBO_MIN_SHIFT, span - PLACEBO_MIN_SHIFT + 1))
    out = x.copy()
    out[a:b] = np.roll(x[a:b], k)
    return out, k


# ------------------------------------------------------------------ instruments and the machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Prepared:
    """Per-instrument daily arrays (12 x n) for training and per-horizon test cells."""

    R: FloatArray  # long P&L per unit from the previous mark to mark j (NaN -> 0)
    entry_ok: BoolArray  # every leg has a mark at j (an H position can be opened)
    A: FloatArray  # cost per unit traded at mark j through a roll (both sides)
    B: FloatArray  # cost per unit of net position change at mark j (no roll)
    cells: dict[tuple[int, str], Any]  # (H, instrument) -> frozen Cell over all sessions
    test_ok: dict[int, BoolArray]  # H -> (12, n): valid event and outside the OPS-1 footprint


def horizon_spans(n: int, h: int) -> Any:
    """Mark-to-mark spans entered at every session's mark and exited ``h`` marks later."""
    a = np.arange(n, dtype=np.int64)
    b = a + h
    return F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=a.copy(),
        slot=np.full(n, -1, dtype=np.int64),
        ok=b < n,
        entry_t=a * F.DAY + F.MARK_MIN,
        exit_t=b * F.DAY + F.MARK_MIN,
    )


def prepare(bases: Mapping[str, Any], n: int, footprints: Sequence[tuple[int, int]]) -> Prepared:
    """Training matrices and test cells of the 12 instruments."""
    k = len(INSTRUMENT_NAMES)
    R = np.zeros((k, n))
    entry_ok = np.ones((k, n), dtype=bool)
    A = np.zeros((k, n))
    B = np.zeros((k, n))
    for i, inst in enumerate(INSTRUMENT_NAMES):
        for leg, f in F.INSTRUMENTS[inst]:
            base = bases[leg]
            R[i] += f * np.nan_to_num(base.r)
            entry_ok[i] &= base.has_mark
            side = np.nan_to_num(base.side)
            with np.errstate(invalid="ignore", divide="ignore"):
                rho = np.where(side > 0, np.nan_to_num(base.roll_unit) / (2.0 * side), 0.0)
            A[i] += abs(f) * side * rho
            B[i] += abs(f) * side * (1.0 - rho)
    cells: dict[tuple[int, str], Any] = {}
    test_ok: dict[int, BoolArray] = {}
    for h in HORIZONS:
        sp = horizon_spans(n, h)
        per_base = {b: F.leg_stats(bases[b], sp) for b in F.BASES}
        ops = F.ops_excluded(sp, footprints) if footprints else np.zeros(n, dtype=bool)
        ok = np.zeros((k, n), dtype=bool)
        for i, inst in enumerate(INSTRUMENT_NAMES):
            gross, cost, valid = np.zeros(n), np.zeros(n), sp.ok.copy()
            for leg, f in F.INSTRUMENTS[inst]:
                g, c, v = per_base[leg]
                gross = gross + f * np.nan_to_num(g)
                cost = cost + abs(f) * np.nan_to_num(c)
                valid = valid & v
            cells[h, inst] = F.Cell(
                clock="",
                window=f"H{h}",
                instrument=inst,
                sp=sp,
                gross=gross,
                cost=cost,
                valid=valid,
            )
            ok[i] = valid & (~ops if inst != "PACK" else True)
        test_ok[h] = ok
    return Prepared(R=R, entry_ok=entry_ok, A=A, B=B, cells=cells, test_ok=test_ok)


def nw_t_rows(x: FloatArray) -> FloatArray:
    """Newey-West t of each row's mean, automatic lag floor(4 (L/100)^(2/9)) (= desk_cost.nw_t)."""
    n = x.shape[1]
    if n < 10:
        return np.full(x.shape[0], np.nan)
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    m = x.mean(axis=1)
    e = x - m[:, None]
    s = (e * e).sum(axis=1) / n
    for k in range(1, lag + 1):
        s = s + 2 * (1 - k / (lag + 1)) * (e[:, k:] * e[:, :-k]).sum(axis=1) / n
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(s > 0, m / np.sqrt(s / n), np.nan)


def positions(entries: FloatArray, h: int) -> FloatArray:
    """Open positions after each mark: entries at the last ``h`` marks, the current one included."""
    c = np.cumsum(entries, axis=-1)
    p = c.copy()
    p[..., h:] -= c[..., :-h]
    return p


def cell_daily(prep: Prepared, mask: BoolArray, h: int) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Daily gross, netted cost and holding flag of one unit long per qualifying session (12 x n).

    A position is opened at the mark of every session in ``mask`` (where every leg has a mark)
    and closed ``h`` marks later. P&L on session j = R[j] x positions held into mark j; cost at
    mark j = netted orders of the cell alone (a roll trades both contracts).
    """
    e = (mask[None, :] & prep.entry_ok).astype(float)
    p = positions(e, h)
    held = np.zeros_like(p)
    held[:, 1:] = p[:, :-1]
    gross = prep.R * held
    cost = prep.A * (held + p) + prep.B * np.abs(p - held)
    return gross, cost, held > 0


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """Best eligible cell of one state in one test year."""

    t: float
    tercile: str
    h: int
    inst: int
    sign: int
    sd: float
    n_active: int


def train_year(
    gross: FloatArray, cost: FloatArray, active: BoolArray, s0: int, y0: int
) -> tuple[FloatArray, FloatArray, FloatArray, BoolArray, IntArray]:
    """Training statistics of every instrument row on sessions [s0, y0).

    Returns sign, NW t (automatic lag) of the directional daily net, the sd of that net on
    holding sessions, eligibility and the holding-session count.
    """
    k = gross.shape[0]
    nan = np.full(k, np.nan)
    n_act = active[:, s0:y0].sum(axis=1).astype(np.int64)
    if y0 - s0 < 10:
        return nan, nan, nan, np.zeros(k, dtype=bool), n_act
    g, c, act = gross[:, s0:y0], cost[:, s0:y0], active[:, s0:y0]
    sign = np.where(g.sum(axis=1) >= 0, 1.0, -1.0)
    net = sign[:, None] * g - c
    half = net.shape[1] // 2
    agree = (net[:, :half].mean(axis=1) > 0) & (net[:, half:].mean(axis=1) > 0)
    t = nw_t_rows(net)
    cnt = act.sum(axis=1)
    s1 = (net * act).sum(axis=1)
    s2 = (net * net * act).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        var = (s2 - s1 * s1 / cnt) / (cnt - 1)
    sd = np.sqrt(np.where(var > 0, var, 0.0))
    elig = (n_act >= MIN_ACTIVE) & agree & np.isfinite(t) & (t >= T_MIN) & (sd > 0)
    return sign, t, sd, elig, n_act


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """Held cells per test year and the netted daily book."""

    held: dict[int, list[Any]]
    net: FloatArray
    gross: FloatArray
    cost: FloatArray


def select(
    masks: Mapping[str, Mapping[str, BoolArray]],
    start: Mapping[str, int],
    prep: Prepared,
    cal: Any,
    years: Sequence[int],
) -> dict[int, dict[str, Candidate]]:
    """Per test year and state, the eligible cell with the highest training t (earlier years)."""
    y_start = {y: int(np.searchsorted(cal.year, y)) for y in years}
    best: dict[int, dict[str, Candidate]] = {y: {} for y in years}
    for s in STATE_NAMES:
        if s not in masks:
            continue
        s0 = start[s]
        for terc in TERCILES:
            for h in HORIZONS:
                gross, cost, active = cell_daily(prep, masks[s][terc], h)
                for y in years:
                    sign, t, sd, elig, n_act = train_year(gross, cost, active, s0, y_start[y])
                    for i in np.flatnonzero(elig):
                        prev = best[y].get(s)
                        if prev is not None and prev.t >= t[i]:
                            continue
                        best[y][s] = Candidate(
                            t=float(t[i]),
                            tercile=terc,
                            h=h,
                            inst=int(i),
                            sign=int(sign[i]),
                            sd=float(sd[i]),
                            n_active=int(n_act[i]),
                        )
    return best


def held_year(
    chosen: Mapping[str, Candidate],
    masks: Mapping[str, Mapping[str, BoolArray]],
    prep: Prepared,
    cal: Any,
    year: int,
) -> list[Any]:
    """Frozen ``Held`` cells of one test year, sized by the frozen equal-risk rule."""
    in_year = cal.year == year
    out: list[Any] = []
    for s in STATE_NAMES:
        c = chosen.get(s)
        if c is None:
            continue
        inst = INSTRUMENT_NAMES[c.inst]
        test = masks[s][c.tercile] & prep.test_ok[c.h][c.inst] & in_year
        conc = max(int(positions(test.astype(float), c.h).max()) if test.any() else 0, 1)
        cell = replace(prep.cells[c.h, inst], clock=s, window=f"{c.tercile}/H{c.h}")
        out.append(
            F.Held(
                cell=cell,
                year=year,
                sign=c.sign,
                t=c.t,
                n_train=c.n_active,
                sd=c.sd,
                conc=conc,
                weight=math.nan,
                test=test,
            )
        )
    return F.size_year(out)


def run_machine(
    masks: Mapping[str, Mapping[str, BoolArray]],
    start: Mapping[str, int],
    prep: Prepared,
    *,
    bases: Mapping[str, Any],
    cal: Any,
    slots: Any,
    years: Sequence[int],
) -> Machine:
    """Walk-forward selection, sizing and the netted daily book (frozen ledger)."""
    best = select(masks, start, prep, cal, years)
    held = {y: held_year(best[y], masks, prep, cal, y) for y in years}
    every = [h for hs in held.values() for h in hs]
    gross, cost = F.ledger([bases[b] for b in F.BASES], F.book_legs(every), cal.n, slots)
    return Machine(held=held, net=gross - cost, gross=gross, cost=cost)


# ------------------------------------------------------------------ outputs


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def held_counts(held: Mapping[int, Sequence[Any]], years: Sequence[int]) -> dict[str, Any]:
    """Cells, states, terciles/horizons and instruments held most often over ``years``."""
    hs = [h for y in years for h in held[y]]
    return {
        "state_years": len(hs),
        "cells": dict(
            Counter(f"{h.cell.key}/{'+' if h.sign > 0 else '-'}" for h in hs).most_common(15)
        ),
        "states": dict(Counter(h.cell.clock for h in hs).most_common()),
        "tercile_horizon": dict(Counter(h.cell.window for h in hs).most_common()),
        "instruments": dict(Counter(h.cell.instrument for h in hs).most_common()),
        "direction_long": sum(h.sign > 0 for h in hs),
    }


def combined(a: FloatArray, b: FloatArray) -> FloatArray:
    """Equal-risk sum of two daily books (each divided by its own sd over the same sessions)."""
    return a / float(a.std(ddof=1)) + b / float(b.std(ddof=1))


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def years_table(mach: Machine, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per-year Sharpe, summed net and the cells held."""
    return {
        str(yr): {
            "sharpe": _round(F.sharpe(mach.net[cal.year == yr]), 3),
            "net_bp": _round(float(mach.net[cal.year == yr].sum()), 2),
            "n_cells": len(mach.held[yr]),
            "cells_held": [
                {
                    "cell": h.cell.key,
                    "sign": h.sign,
                    "train_t": _round(h.t, 3),
                    "train_active_sessions": h.n_train,
                    "relative_weight": _round(h.weight),
                    "test_entries": int(h.test.sum()),
                }
                for h in mach.held[yr]
            ],
        }
        for yr in years
    }


def state_coverage(
    sd: StateData, masks: Mapping[str, Any], start: Mapping[str, int], cal: Any
) -> dict[str, Any]:
    """First session with a tercile and the share of master sessions in each tercile."""
    out: dict[str, Any] = {}
    for s in STATE_NAMES:
        x = sd.series[s][sd.n_pre :]
        ok = np.flatnonzero(np.isfinite(sd.series[s]))
        first_value = sd.days[int(ok[0])].isoformat() if len(ok) else None
        st = start[s]
        out[s] = {
            "first_known_value": first_value,
            "first_tercile_session": cal.days[st].isoformat() if st < cal.n else None,
            "share_known_master": _round(float(np.isfinite(x).mean()), 3),
            "share_top": _round(float(masks[s]["top"].mean()), 3),
            "share_bottom": _round(float(masks[s]["bottom"].mean()), 3),
        }
    return out


def load_all(cfg: Any) -> tuple[Any, StateData]:
    """Frozen machine inputs and the states, all cut at ``cfg.data_end``."""
    inp = F.load_inputs(cfg)
    sd = build_states(inp.cal, inp.bases, cfg.data_end)
    check_seal(cfg.data_end)
    return inp, sd


def run(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: real book, CLOCKWF-1 comparison and the placebo (default run, sealed)."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = make_config(TEST_YEARS)
    inp, sd = load_all(cfg)
    cal, slots, bases = inp.cal, inp.slots, inp.bases
    prep = prepare(bases, cal.n, inp.footprints)
    masks, start = masks_of(sd.series, sd.n_pre)
    real = run_machine(masks, start, prep, bases=bases, cal=cal, slots=slots, years=TEST_YEARS)

    full_book = {"full": frozenset()}
    wf = {
        p: F.run_machine(
            inp.clocks,
            bases,
            cal,
            slots=slots,
            years=PERIODS[p],
            lag=F.PRIMARY_LAG,
            footprints=inp.footprints,
            books=full_book,
        ).net["full"]
        for p in PERIODS
    }

    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shifts: list[int] = []
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        fake: dict[str, FloatArray] = {}
        for s in STATE_NAMES:
            fake[s], off = circular_shift(sd.series[s], rng)
            shifts.append(off)
        fm, fs = masks_of(fake, sd.n_pre)
        m = run_machine(fm, fs, prep, bases=bases, cal=cal, slots=slots, years=TEST_YEARS)
        for p, ys in PERIODS.items():
            pl[p].append(F.sharpe(m.net[np.isin(cal.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    periods: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        st = F.period_stats(real.net, cal, ys)
        sel = np.isin(cal.year, ys)
        st["gross_mean_daily_bp"] = _round(float(real.gross[sel].mean()), 5)
        st["cost_share_of_gross"] = _round(
            float(real.cost[sel].sum() / abs(real.gross[sel].sum()))
            if real.gross[sel].sum()
            else 0.0
        )
        if n_placebo:
            v = np.array(pl[p])
            st["placebo"] = {
                "n": n_placebo,
                "percentile": _round(_pct(v, F.sharpe(real.net[sel])), 2),
                "p50": _round(float(np.percentile(v, 50))),
                "p95": _round(float(np.percentile(v, 95))),
                "p99": _round(float(np.percentile(v, 99))),
            }
        periods[p] = st

    comparison: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        sel = np.isin(cal.year, ys)
        x, y = real.net[sel], wf[p][sel]
        key = p.replace("-", "_")
        comparison[f"clockwf1_sharpe_{key}"] = _round(F.sharpe(y))
        comparison[f"clockwf1_nw_t_lag10_{key}"] = F.period_stats(wf[p], cal, ys)["nw_t_lag10"]
        comparison[f"daily_corr_{key}"] = _round(float(np.corrcoef(x, y)[0, 1]))
        both = combined(x, y) if x.std() > 0 else y / float(y.std(ddof=1))
        comparison[f"equal_risk_sum_sharpe_{key}"] = _round(F.sharpe(both))
        comparison[f"equal_risk_sum_nw_t_lag10_{key}"] = _round(F.newey_west_t(both, F.BOOK_NW_LAG))
    d = periods[DECISION]
    dk = DECISION.replace("-", "_")
    corr = comparison[f"daily_corr_{dk}"]
    gates = {
        "sharpe_ge_0.7": d["sharpe"] >= F.PASS_SHARPE,
        "nw_t_ge_2": d["nw_t_lag10"] >= F.PASS_T,
        "years_positive_ge_4": d["years_positive"] >= F.PASS_YEARS,
        "above_placebo_p95": bool(n_placebo) and d["placebo"]["percentile"] > F.PASS_PLACEBO_PCT,
        "corr_with_clockwf1_lt_0.3": corr < PASS_CORR,
        "equal_risk_sum_above_clockwf1": comparison[f"equal_risk_sum_sharpe_{dk}"]
        > comparison[f"clockwf1_sharpe_{dk}"],
    }
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "horizons": list(HORIZONS),
            "tercile_window": TERCILE_WINDOW,
            "tercile_min_known": TERCILE_MIN_VALID,
            "training_t_min": T_MIN,
            "training_nw_lag": "auto floor(4 (n/100)^(2/9))",
            "min_active_training_sessions": MIN_ACTIVE,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo": n_placebo,
            "placebo_seed": SEED,
            "placebo_min_shift": PLACEBO_MIN_SHIFT,
            "placebo_shift_min_drawn": min(shifts) if shifts else 0,
        },
        "seal": {
            "latest_date_loaded": dict(F.LOADED),
            "last_readable": SEAL_END.isoformat(),
        },
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "pre_futures_sessions": sd.n_pre,
            "states_used": len(STATE_NAMES),
            "cells_defined": len(STATE_NAMES)
            * len(TERCILES)
            * len(HORIZONS)
            * len(INSTRUMENT_NAMES),
            "ops1_operations": inp.n_ops,
        },
        "states": {
            s.name: {"source": s.source, "transform": s.transform, "known_at_d": s.known_at_d}
            for s in STATES
        },
        "dropped_states": DROPPED,
        "state_coverage": state_coverage(sd, masks, start, cal),
        "periods": periods,
        "years": years_table(real, cal, TEST_YEARS),
        "held_2013_2024": held_counts(real.held, TEST_YEARS),
        "held_2019_2024": held_counts(real.held, PERIODS[DECISION]),
        "comparison_clockwf1": comparison,
        "verdict": {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "pending reconciliation with screen U",
        },
    }
    (HERE / OUT_DEFAULT).write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


def run_postpass() -> dict[str, Any]:
    """The card's single frozen read: data to 2026-11-30, test years 2025-2026 (not run here)."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = make_config(None, post_pass=True)
    inp, sd = load_all(cfg)
    cal, slots, bases = inp.cal, inp.slots, inp.bases
    prep = prepare(bases, cal.n, inp.footprints)
    masks, start = masks_of(sd.series, sd.n_pre)
    years = cfg.test_years
    real = run_machine(masks, start, prep, bases=bases, cal=cal, slots=slots, years=years)
    st = F.period_stats(real.net, cal, years)
    results = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "code_sha256": code_hash(),
        "config": {"test_years": list(years), "data_end": cfg.data_end.isoformat()},
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "period": st,
        "years": years_table(real, cal, years),
        "gate_sharpe_gt_0": st["sharpe"] > 0,
    }
    (HERE / OUT_POSTPASS).write_text(json.dumps(results, indent=1) + "\n")
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 48 screen T (Claude), STATEWF-1; rulings in L0/claude/b48t/REPORT.md"
    comp = res["comparison_clockwf1"]
    for p, sample in SAMPLE_OF.items():
        st = res["periods"][p]
        key = p.replace("-", "_")
        metrics: list[tuple[str, float, str]] = [
            ("sharpe", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
            ("years_positive", st["years_positive"], "count"),
            ("corr_clockwf1_daily", comp[f"daily_corr_{key}"], "ratio"),
            ("equal_risk_sum_sharpe", comp[f"equal_risk_sum_sharpe_{key}"], "ratio"),
            ("clockwf1_sharpe", comp[f"clockwf1_sharpe_{key}"], "ratio"),
        ]
        if "placebo" in st:
            metrics.append(("placebo_percentile", st["placebo"]["percentile"], "pct"))
        if p == DECISION:
            metrics.append(("l0_pass", float(res["verdict"]["pass_this_build"]), "bool"))
        for metric, value, unit in metrics:
            v = float(value)
            if not math.isfinite(v):
                msg = f"non-finite trial value {metric}"
                raise ValueError(msg)
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": v,
                    "unit": unit,
                    "n_obs": int(st["sessions"]),
                    "cost_id": COST_ID,
                    "code": res["code_sha256"],
                    "status": "ok",
                    "note": note,
                }
            )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--placebo`` (default 200) and ``--post-pass-read`` (default off)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single frozen read (Claude, after a pass): data to 2026-11-30, "
        "test years 2025-2026",
    )
    return ap.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the default screen, or the post-pass read when its flag is given."""
    args = parse_args(argv)
    if args.post_pass_read:
        res = run_postpass()
        print(json.dumps({"period": res["period"], "gate": res["gate_sharpe_gt_0"]}, indent=1))
        return 0
    res = run(args.placebo)
    show = {
        "periods": res["periods"],
        "comparison_clockwf1": res["comparison_clockwf1"],
        "verdict": res["verdict"],
        "latest_date_loaded": max(F.LOADED.values()),
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
