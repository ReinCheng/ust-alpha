"""STATEWF-1 screen U (Claude, run ``claude-r1-20261210``): walk-forward machine on market states.

Binding text: card STATEWF-1 of ``research/signals/L0/batch_2026-12-10_b48_statewf.md``. The
instrument marks, desk-v1 / tick-v1 costs, OPS-1 footprint and the CLOCKWF-1 comparison book come
from the frozen CLOCKWF-1 machine (``../b42_recon/clockwf1_frozen.py``, pinned by sha256); the 20
states, their terciles, the cells, the selection and the book are built here. From the repo root::

    uv run --locked python research/signals/L0/claude/b48u/run_b48u.py

Default: test years 2013-2024, nothing dated 2025-01-01 or later is read (``guard`` raises on a
later row; CSV files are read line by line and stop at the first later row; parquet and
1-minute queries are cut inside the query). Writes ``results.json`` and ``trials.jsonl``
(aggregates only: no price level, no state level, no cost parameter). ``--post-pass-read`` is the
card's single read of 2025-01-01..2026-11-30; it is refused unless the default run recorded a pass
of gates 1 and 2, the lead confirms that both builds agree (``--confirm-builds-agree``) and no
post-pass output exists.
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
from numpy.lib.stride_tricks import sliding_window_view
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type LabelArray = npt.NDArray[np.int8]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = _load_module("clockwf1_frozen_for_b48u", FROZEN_PATH)

CARD: Final = "STATEWF-1"
CANDIDATE: Final = "STATEWF-1/H1/b48u"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
OUT_RESULTS: Final = "results.json"
OUT_TRIALS: Final = "trials.jsonl"
OUT_POSTPASS: Final = "postpass.json"
SEAL: Final = date(2025, 1, 1)  # first unreadable date of the default run
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
FIRST_TEST_YEAR: Final = 2013
DEFAULT_YEARS: Final = tuple(range(2013, 2025))
POSTPASS_YEARS: Final = (2025, 2026)
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
    "2025-2026": (2025, 2026),
}
DECISION: Final = "2019-2024"
DEVELOPMENT: Final = "2013-2018"
PRE_START: Final = date(
    2005, 1, 3
)  # tercile history of the macro states before the master calendar
WINDOW: Final = 750  # trailing sessions of the terciles
VARIANT_MIN_HISTORY: Final = 250  # information-only variant: terciles from 250 values on
T_MIN: Final = 2.5
MIN_ACTIVE: Final = 250
HORIZONS: Final = (1, 5)
SIDES: Final = ("top", "bottom")
N_PLACEBO: Final = 200
MIN_SHIFT: Final = 250
SEED: Final = 20261210
ANNUAL: Final = 252.0
Z_WEEKS: Final = 52
Z_MIN_WEEKS: Final = 26
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
PASS_CORR: Final = 0.3
NY: Final = ZoneInfo("America/New_York")
MARK_TIME: Final = time(15, 0)
DAY: Final = F.DAY
MARK_MIN: Final = F.MARK_MIN
BASES: Final = F.BASES
INSTRUMENTS: Final = tuple(F.INSTRUMENTS)
TREASURY: Final = frozenset(F.TREASURY)
PD_OLD: Final = ("PDPUSGCS3LNOP", "PDPUSGCS36NOP", "PDPUSGCS611NOP", "PDPUSGCSM11NOP")
PD_NEW: Final = ("PDPOSGSC-L2", "PDPOSGSC-G2L3", "PDPOSGSC-G3L6", "PDPOSGSC-G6L7", "PDPOSGSC-G7L11")
PD_LONG_2013: Final = ("PDPOSGSC-G11",)
PD_LONG_2022: Final = ("PDPOSGSC-G11L21", "PDPOSGSC-G21")
PD_NEW_FROM: Final = date(2013, 4, 3)


@dataclass(frozen=True, slots=True, kw_only=True)
class StateSpec:
    """One state of the card: its source and publication lag (as applied), or why it was dropped."""

    name: str
    source: str
    lag: str
    dropped: str = ""


STATES: Final = (
    StateSpec(
        name="zn_ret20",
        source="ZN 15:00 marks (frozen machine, rates_1m panel); sum of the last 20 daily returns, "
        "bp per USD 3k DV01 unit",
        lag="none: the mark of D closes at 15:00 New York",
    ),
    StateSpec(
        name="zn_rv20",
        source="ZN 15:00 marks; sd (ddof 1) of the last 20 daily returns",
        lag="none",
    ),
    StateSpec(
        name="slope_2s10s_chg20",
        source="ZT and ZN 15:00 marks; futures-implied 2s10s change = sum of the last 20 "
        "(ZT return - ZN return), bp per DV01 (= ZN yield change - ZT yield change)",
        lag="none",
    ),
    StateSpec(name="zn_ret5", source="ZN 15:00 marks; sum of the last 5 returns", lag="none"),
    StateSpec(
        name="es_ret5",
        source="ES front (ref/v1/rolls_volume) 15:00 price = close of the last 1-minute bar "
        "starting 14:00-14:59 New York (norm/v1/ohlcv-1m); sum of the last 5 same-contract log "
        "returns over ES sessions, bp (the contract held from the previous session; the new "
        "front when the held one has no price, as at an expiry)",
        lag="none: known at 15:00 of its session; the latest ES session <= D",
    ),
    StateSpec(
        name="vix_level",
        source="FRED VIXCLS (data/macro/vix.csv), CBOE close",
        lag="value dated t used from D > t (close published 16:15 New York on t)",
    ),
    StateSpec(
        name="vix_chg5",
        source="FRED VIXCLS; change over the last 5 observations",
        lag="as vix_level",
    ),
    StateSpec(name="cl_ret5", source="CL front 15:00 price, as es_ret5", lag="as es_ret5"),
    StateSpec(name="fx6e_ret5", source="6E front 15:00 price, as es_ret5", lag="as es_ret5"),
    StateSpec(
        name="be10_chg20",
        source="FRED T10YIE (data/macro/tips_fred, t10yie_pct); change over 20 observations, bp",
        lag="the file's available_at (16:15 New York the next business day): at 15:00 of D the "
        "latest value is usually dated D-2. Stricter than the card's 'lagged one day', which "
        "would use a value before its publication time",
    ),
    StateSpec(
        name="swapspread_chg20",
        source="data/swaps/v1/swap_spread: mark 15:00, treasury_source gsw, primary benchmark "
        "(LIBOR then SOFR); mean spread of the 2, 3 and 5-year tenors (all three required); "
        "change over 20 observations, never across a benchmark switch",
        lag="the file's available_at (the later of the swap mark and the GSW curve publication, "
        "about two weeks after the date)",
    ),
    StateSpec(
        name="sofr_minus_iorb",
        source="SOFR (data/macro/sofr.csv; EFFR before 2018-04) minus IORB/IOER",
        lag="-",
        dropped="no IORB or IOER series on disk (data/raw/fred holds only TIPS real yields and "
        "breakevens; data/macro has SOFR and EFFR but no IORB/IOER). State dropped: 19 states, "
        "912 cells",
    ),
    StateSpec(
        name="rrp_chg20",
        source="FRED RRPONTSYD (data/macro/rrp.csv), ON RRP volume; change over 20 observations "
        "(sparse test operations before 2013-09, daily after)",
        lag="value dated t used from D > t (operation results published about 13:15 on t)",
    ),
    StateSpec(
        name="tga_chg20",
        source="Daily Treasury Statement operating cash (data/macro/dts_operating_cash.csv): "
        "Federal Reserve Account close (to 2021-09-30), TGA close (2021-10-01..2022-04-15), TGA "
        "Closing Balance (from 2022-04-18); change over 20 record dates",
        lag="record date t used from 16:00 New York of the next federal business day after t",
    ),
    StateSpec(
        name="tff_levfund_z",
        source="CFTC TFF futures-only (data/positioning/cftc_tff), ZN, leveraged-money long - "
        "short; z = (net - mean of the previous 52 reports) / their sd (at least 26)",
        lag="usable from the Monday after the release date (available_at, normally Friday "
        "15:30 New York)",
    ),
    StateSpec(
        name="tff_assetmgr_z",
        source="CFTC TFF futures-only, ZN, asset-manager long - short; z as tff_levfund_z",
        lag="as tff_levfund_z",
    ),
    StateSpec(
        name="epu_mean20",
        source="Daily news EPU (data/epu/daily_news.csv); mean of the as-of value over the last "
        "20 sessions",
        lag="value dated t used from D >= t + 2 calendar days (published the next day; one "
        "extra day of margin)",
    ),
    StateSpec(
        name="zn_iv",
        source="ZN option ATM implied vol, 30-day constant maturity "
        "(data/features/v1/zn_option_iv/constant_maturity, atm_iv_ann); held 2010-06 on",
        lag="the file's available_at (the next day about 12:00-13:00 New York)",
    ),
    StateSpec(
        name="znzf_rel5",
        source="ZN and ZF 15:00 marks; sum of the last 5 (ZN return - ZF return), bp per DV01",
        lag="none",
    ),
    StateSpec(
        name="pd_coupon_z",
        source="NY Fed FR 2004 (data/funding/nyfed_primary_dealer.parquet), net outright "
        "positions in nominal coupons = sum of the maturity buckets (to 2013-03: PDPUSGCS*NOP; "
        "from 2013-04-03: PDPOSGSC L2..G11, G11 split into G11L21 + G21 from 2022); z over the "
        "previous 52 weeks (at least 26), restarted at the 2013-04 definition break",
        lag="the file's available_at (Thursday 16:15 New York, 8-9 days after the Wednesday)",
    ),
)
ACTIVE_STATES: Final = tuple(s for s in STATES if not s.dropped)
STATE_NAMES: Final = tuple(s.name for s in ACTIVE_STATES)

RULINGS: Final = (
    "1 States: the 20 of the card, each known at 15:00 New York of session D with its source's "
    "publication lag (STATES); a state with no data on disk is dropped (SOFR minus IORB/IOER: no "
    "IORB/IOER file). Values are joined as of 15:00 of D: the latest observation whose usable "
    "time is at or before that instant.",
    "2 Terciles: percentile rank of the state at D among its trailing 750 valid values known at D "
    "(D included; ties count half); top tercile = rank > 2/3, bottom = rank < 1/3. 750 values are "
    "required. Macro states use their own history before 2010-06 on a federal-business-day "
    "calendar from 2005-01-03; futures states start with their 1-minute data (2010-06), so their "
    "first tercile is in 2013. Information only: the same machine with terciles from 250 values.",
    "3 Cells: 19 states x {top, bottom} x {H1, H5} x 12 instruments = 912. An entry on qualifying "
    "session D needs every leg's 15:00 mark on D and D+h and no unknown return in between (TN from "
    "2016-01-11; the pack per its marks); Treasury-futures positions whose holding interval "
    "overlaps the OPS-1 buyback footprint (configs/holdouts.toml [ops1], operations from "
    "2024-05-01) are not taken (frozen ruling 9).",
    "4 P&L and cost: instrument marks, DV01 units and costs are the frozen machine's (desk-v1 per "
    "order at USD 3k DV01 for Treasury legs, tick-v1 for the GE/SR3 reds pack; rolls charged; "
    "never written). H1 holds one unit from the mark of D to the mark of D+1; H5 one unit per "
    "qualifying day from D to D+5, overlapping units add. A cell's daily P&L is that position's "
    "mark-to-market gross minus its own netted order cost (orders of one contract at one mark net; "
    "a roll is sell old + buy new).",
    "5 Training for test year Y: the cell's daily net on every session from the state's first "
    "tercile session to 31 December Y-1 (flat = 0); direction = sign of the training gross sum; "
    "net = direction x gross - cost; eligible when it has >= 250 qualifying entry sessions before "
    "Y, NW t of the daily net >= 2.5 with the automatic lag floor(4 (m/100)^(2/9)) "
    "(desk_cost.nw_t), and the net sum > 0 in both halves (split at the session of the k//2-th "
    "entry). At most one cell per state: the eligible cell with the highest training t.",
    "6 Size: equal risk, weight = r_Y / sd, sd = training sd of the cell's daily net on sessions "
    "it held a position; one scale per test year r_Y = min over held cells of sd / h (h = 1 or 5, "
    "the most units a cell can hold per unit of weight), so no cell ever holds more than one USD "
    "3k DV01 unit and every held cell has equal risk. The frozen machine used the test-year "
    "concurrency of calendar events; a state's future concurrency is unknown, so its bound h is "
    "used.",
    "7 Book: year-Y cells trade entries on sessions of year Y (H5 units entered in late December "
    "run into January); all positions net per base instrument and contract before cost; daily "
    "ledger on every master session (flat = 0); Sharpe = mean / sd x sqrt(252); NW t of the daily "
    "net at lag 10 (frozen ruling 8; the automatic-lag t is reported); a year is positive when its "
    "summed net > 0.",
    "8 Placebo: 200 runs (seed 20261210 + k); every state's series of valid values is rotated "
    "circularly by an independent offset drawn uniformly from [250, m - 250] (m = its number of "
    "valid values), terciles recomputed, same machine. Percentile = share of placebo Sharpes "
    "below the real one (ties half).",
    "9 CLOCKWF-1: the frozen machine (sha256 pinned) on its own inputs, test years 2019-2024, "
    "primary lag, full book. Correlation = Pearson of the two daily nets on the master sessions "
    "of 2019-2024; equal-risk sum = each daily net divided by its own 2019-2024 sd.",
    "10 Pass (card): 2019-2024 Sharpe >= 0.7, NW t >= 2.0, >= 4 of 6 years positive, above the "
    "placebo's 95th percentile; correlation with CLOCKWF-1 < 0.3 and the equal-risk sum's Sharpe "
    "above CLOCKWF-1 alone; both builds agree (judged by the lead).",
    "11 Seal: nothing dated 2025-01-01 or later is read by the default run. CSV files are read "
    "line by line and stop at the first later row (each file is checked to be in date order); "
    "parquet reads are filtered on the date (and year partition) inside the scan; 1-minute "
    "queries read year partitions <= 2024 with session_date <= 2024-12-31. guard() raises on "
    "any later row and every source's latest loaded date is written to results.json.",
    "12 Post-pass read (not run): --post-pass-read with --confirm-builds-agree loads through "
    "2026-11-30 and tests 2025 and 2026 (training = everything before each year), only after the "
    "default run recorded gates 1 and 2 passed, and only once (postpass.json must not exist).",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was requested without its preconditions."""


# ------------------------------------------------------------------ configuration and seal


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Test years, the last readable date and the output file of one run."""

    test_years: tuple[int, ...]
    data_end: date
    post_pass: bool
    out_name: str


def make_config(test_years: Sequence[int] | None, *, post_pass: bool) -> RunConfig:
    """Validate the request: any year after 2024 needs ``post_pass``.

    Raises:
        ValueError: a year after 2024 without the flag, a year outside 2013-2026, or no year.
    """
    years = tuple(sorted(set(test_years))) if test_years else None
    if years is None:
        years = POSTPASS_YEARS if post_pass else DEFAULT_YEARS
    if not years:
        msg = "no test year requested"
        raise ValueError(msg)
    if years[0] < FIRST_TEST_YEAR:
        msg = f"test years start in {FIRST_TEST_YEAR}; got {years[0]}"
        raise ValueError(msg)
    if years[-1] >= SEAL.year and not post_pass:
        msg = f"test year {years[-1]} is sealed; only the card's post-pass read may use it"
        raise ValueError(msg)
    if years[-1] > POSTPASS_END.year:
        msg = f"no data after {POSTPASS_END}; got test year {years[-1]}"
        raise ValueError(msg)
    return RunConfig(
        test_years=years,
        data_end=POSTPASS_END if post_pass else SEAL_END,
        post_pass=post_pass,
        out_name=OUT_POSTPASS if post_pass else OUT_RESULTS,
    )


def check_post_pass_allowed(results_path: Path, out_path: Path, *, builds_agree: bool) -> None:
    """Raise unless the post-pass read is allowed (refused by default).

    Allowed only when the default run's results record gates 1 and 2 passed and a sealed load,
    the lead has confirmed that both builds agree, and the single read has not been used.

    Raises:
        PostPassRefusedError: any precondition fails.
    """
    if not builds_agree:
        msg = "post-pass read refused: gate 3 (both builds agree) not confirmed"
        raise PostPassRefusedError(msg)
    if not results_path.is_file():
        msg = f"post-pass read refused: no default-run results ({results_path.name})"
        raise PostPassRefusedError(msg)
    res = json.loads(results_path.read_text())
    verdict = res.get("verdict", {})
    if not (verdict.get("gate1_pass") is True and verdict.get("gate2_pass") is True):
        msg = "post-pass read refused: the default run did not pass gates 1 and 2"
        raise PostPassRefusedError(msg)
    if str(res.get("seal", {}).get("max_latest", "9999")) >= SEAL.isoformat():
        msg = "post-pass read refused: the default run's seal record is not clean"
        raise PostPassRefusedError(msg)
    if out_path.exists():
        msg = f"post-pass read refused: the single read was already used ({out_path.name})"
        raise PostPassRefusedError(msg)


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


def _data_lines(path: Path) -> Iterator[str]:
    with path.open(newline="") as fh:
        for line in fh:
            if line.strip() and not line.startswith("#"):
                yield line


def read_csv_sealed(path: Path, end: date, date_col: str) -> pd.DataFrame:
    """Rows of a date-ordered CSV up to ``end``, as strings; stops at the first later row.

    Raises:
        ValueError: the file is not in date order before ``end`` or has no ``date_col``.
    """
    reader = csv.reader(_data_lines(path))
    header = next(reader)
    if date_col not in header:
        msg = f"{path.name}: no column {date_col}"
        raise ValueError(msg)
    k = header.index(date_col)
    cut = end.isoformat()
    rows: list[list[str]] = []
    last = ""
    for row in reader:
        d = row[k][:10]
        if d > cut:
            break
        if d < last:
            msg = f"{path.name}: not in date order at {d}"
            raise ValueError(msg)
        last = d
        rows.append(row)
    df = pd.DataFrame(rows, columns=header, dtype=str)
    df[date_col] = pd.to_datetime(df[date_col]).dt.date
    guard(f"csv:{path.name}", df[date_col], end)
    return df


def read_parquet_sealed(
    path: Path,
    *,
    date_col: str,
    end: date,
    columns: Sequence[str],
    where: ds.Expression | None = None,
) -> pd.DataFrame:
    """Parquet rows dated on or before ``end``, filtered inside the scan (and by year partition).

    Raises:
        TypeError: the date column is neither a timestamp nor a date.
    """
    dset = ds.dataset(path, format="parquet", partitioning="hive")
    typ = dset.schema.field(date_col).type
    nxt = end + timedelta(days=1)
    if pa.types.is_timestamp(typ):
        bound = pa.scalar(datetime.combine(nxt, time(0), tzinfo=UTC), type=typ)
    elif pa.types.is_date(typ):
        bound = pa.scalar(nxt, type=typ)
    else:
        msg = f"{path.name}: {date_col} has type {typ}"
        raise TypeError(msg)
    flt = ds.field(date_col) < bound
    if "year" in dset.schema.names:
        flt &= ds.field("year") <= end.year
    if where is not None:
        flt &= where
    df: pd.DataFrame = dset.to_table(
        columns=list(dict.fromkeys([date_col, *columns])), filter=flt
    ).to_pandas()
    guard(f"parquet:{path.name}", pd.to_datetime(df[date_col], utc=True).dt.date, end)
    return df


# ------------------------------------------------------------------ calendars and as-of joins


def ny_instant(days: Sequence[date], at: time) -> npt.NDArray[np.int64]:
    """UTC nanoseconds of New York wall-clock ``at`` on each date."""
    idx = pd.DatetimeIndex([datetime.combine(d, at) for d in days]).tz_localize(NY)
    return idx.tz_convert(UTC).as_unit("ns").asi8.astype(np.int64)


def to_ns(values: Any) -> npt.NDArray[np.int64]:
    """UTC nanoseconds of timestamps (any resolution)."""
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).as_unit("ns").asi8.astype(np.int64)


def fed_holidays(start: date, end: date) -> list[date]:
    """US federal holidays (observed) between two dates."""
    return [d.date() for d in USFederalHolidayCalendar().holidays(start, end)]


def next_fed_business_day(days: Sequence[date]) -> list[date]:
    """The first federal business day strictly after each date."""
    if not days:
        return []
    hol = set(fed_holidays(min(days), max(days) + timedelta(days=15)))
    out: list[date] = []
    for d in days:
        n = d + timedelta(days=1)
        while n.weekday() >= 5 or n in hol:
            n += timedelta(days=1)
        out.append(n)
    return out


def next_monday(days: Sequence[date]) -> list[date]:
    """The first Monday strictly after each date."""
    return [d + timedelta(days=(7 - d.weekday()) or 7) for d in days]


def extended_calendar(master: Sequence[date]) -> tuple[tuple[date, ...], int]:
    """Federal business days from ``PRE_START`` to the day before the master, then the master."""
    first = master[0]
    hol = set(fed_holidays(PRE_START, first))
    pre: list[date] = []
    d = PRE_START
    while d < first:
        if d.weekday() < 5 and d not in hol:
            pre.append(d)
        d += timedelta(days=1)
    return (*pre, *master), len(pre)


@dataclass(frozen=True, slots=True, kw_only=True)
class Obs:
    """Observations of one state: observation date, usable instant (UTC ns) and value."""

    obs_date: list[date]
    usable_ns: npt.NDArray[np.int64]
    value: FloatArray


def as_of(obs: Obs, cutoffs_ns: npt.NDArray[np.int64]) -> FloatArray:
    """Value of the latest-dated observation usable at or before each cutoff (NaN if none)."""
    n = len(obs.value)
    out = np.full(len(cutoffs_ns), np.nan)
    if n == 0:
        return out
    ordinal = np.array([d.toordinal() for d in obs.obs_date], dtype=np.int64)
    order = np.lexsort((ordinal, obs.usable_ns))
    use = obs.usable_ns[order]
    o = ordinal[order]
    best = np.maximum.accumulate(np.where(o == np.maximum.accumulate(o), np.arange(n), -1))
    j = np.searchsorted(use, cutoffs_ns, side="right") - 1
    ok = j >= 0
    out[ok] = obs.value[order][best[j[ok]]]
    return out


def diff_obs(obs: Obs, k: int, group: Sequence[str] | None = None) -> Obs:
    """Change over ``k`` observations; usable when both ends are; NaN across a group switch."""
    v = obs.value
    out = np.full(len(v), np.nan)
    use = obs.usable_ns.copy()
    if len(v) > k:
        out[k:] = v[k:] - v[:-k]
        use[k:] = np.maximum(obs.usable_ns[k:], obs.usable_ns[:-k])
        if group is not None:
            g = np.asarray(group, dtype=object)
            out[k:][g[k:] != g[:-k]] = np.nan
    return Obs(obs_date=obs.obs_date, usable_ns=use, value=out)


def trailing_z(x: FloatArray, segment: Sequence[int], n: int, min_n: int) -> FloatArray:
    """(x - mean of the previous n values) / their sd (ddof 1), inside each segment only."""
    s = pd.Series(x)
    g = pd.Series(np.asarray(segment))
    prev = s.groupby(g).shift(1)
    mean = prev.groupby(g).transform(lambda v: v.rolling(n, min_periods=min_n).mean())
    sd = prev.groupby(g).transform(lambda v: v.rolling(n, min_periods=min_n).std(ddof=1))
    z = (s - mean) / sd.where(sd > 0)
    return z.to_numpy(dtype=float)


# ------------------------------------------------------------------ state sources


def fred_csv(path: Path, col: str, end: date) -> tuple[list[date], FloatArray]:
    """Dates and numeric values of a FRED-style CSV (missing values dropped)."""
    df = read_csv_sealed(path, end, "date")
    v = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
    keep = np.isfinite(v)
    return [d for d, k in zip(df["date"], keep, strict=True) if k], v[keep]


def obs_next_day(days: list[date], value: FloatArray, *, extra_days: int = 0) -> Obs:
    """Observations usable from 00:00 New York of the day after (plus ``extra_days``)."""
    usable = ny_instant([d + timedelta(days=1 + extra_days) for d in days], time(0))
    return Obs(obs_date=days, usable_ns=usable, value=value)


def vix_obs(end: date) -> Obs:
    """VIX close, usable from the next day."""
    days, v = fred_csv(DATA_DIR / "macro" / "vix.csv", "vix", end)
    return obs_next_day(days, v)


def rrp_obs(end: date) -> Obs:
    """ON RRP volume, usable from the next day."""
    days, v = fred_csv(DATA_DIR / "macro" / "rrp.csv", "rrp", end)
    return obs_next_day(days, v)


def epu_obs(end: date) -> Obs:
    """Daily news EPU, usable two calendar days after its date."""
    days, v = fred_csv(DATA_DIR / "epu" / "daily_news.csv", "epu_daily", end)
    return obs_next_day(days, v, extra_days=1)


def tga_obs(end: date) -> Obs:
    """TGA closing balance (USD mn), usable 16:00 New York of the next federal business day."""
    df = read_csv_sealed(DATA_DIR / "macro" / "dts_operating_cash.csv", end, "record_date")
    acct = df["account_type"].str.strip()
    old = acct.isin(["Federal Reserve Account", "Treasury General Account (TGA)"])
    new = acct.eq("Treasury General Account (TGA) Closing Balance")
    val = pd.to_numeric(df["close_today_bal"].where(old, df["open_today_bal"]), errors="coerce")
    sub = pd.DataFrame({"d": df["record_date"], "v": val}).loc[old | new].dropna()
    sub = sub.drop_duplicates("d", keep="last").sort_values("d")
    days = list(sub["d"])
    usable = ny_instant(next_fed_business_day(days), time(16))
    return Obs(obs_date=days, usable_ns=usable, value=sub["v"].to_numpy(dtype=float))


def breakeven_obs(end: date) -> Obs:
    """10-year breakeven (percent) with the file's available_at."""
    df = read_parquet_sealed(
        DATA_DIR / "macro" / "tips_fred",
        date_col="date",
        end=end,
        columns=["t10yie_pct", "available_at"],
    )
    df = df.dropna(subset=["t10yie_pct"]).sort_values("date")
    return Obs(
        obs_date=list(pd.to_datetime(df["date"], utc=True).dt.date),
        usable_ns=to_ns(df["available_at"]),
        value=df["t10yie_pct"].to_numpy(dtype=float) * 100.0,
    )


def swap_spread_obs(end: date) -> tuple[Obs, list[str]]:
    """Mean 2/3/5-year swap spread (bp, 15:00 mark, GSW, primary benchmark) and its benchmark."""
    df = read_parquet_sealed(
        DATA_DIR / "swaps" / "v1" / "swap_spread",
        date_col="date",
        end=end,
        columns=[
            "benchmark",
            "mark",
            "tenor_years",
            "primary_benchmark",
            "treasury_source",
            "spread_bp",
            "available_at",
        ],
        where=(ds.field("mark") == "15:00")
        & (ds.field("treasury_source") == "gsw")
        & ds.field("primary_benchmark")
        & ds.field("tenor_years").isin([2, 3, 5]),
    )
    df = df.dropna(subset=["spread_bp"])
    agg = (
        df.groupby(["date", "benchmark"])
        .agg(
            spread=("spread_bp", "mean"),
            n=("tenor_years", "nunique"),
            avail=("available_at", "max"),
        )
        .reset_index()
    )
    agg = agg.loc[agg["n"].eq(3)].sort_values("date")
    if agg["date"].duplicated().any():
        msg = "swap spread: two primary benchmarks on one date"
        raise ValueError(msg)
    obs = Obs(
        obs_date=list(pd.to_datetime(agg["date"], utc=True).dt.date),
        usable_ns=to_ns(agg["avail"]),
        value=agg["spread"].to_numpy(dtype=float),
    )
    return obs, list(agg["benchmark"].astype(str))


def tff_obs(end: date) -> tuple[Obs, Obs]:
    """Leveraged-fund and asset-manager net ZN z-scores, usable the Monday after release."""
    df = read_parquet_sealed(
        DATA_DIR / "positioning" / "cftc_tff",
        date_col="report_date",
        end=end,
        columns=[
            "lev_money_long_contracts",
            "lev_money_short_contracts",
            "asset_mgr_long_contracts",
            "asset_mgr_short_contracts",
            "available_at",
        ],
        where=(ds.field("report_type") == "futures_only") & (ds.field("contract") == "ZN"),
    )
    df = df.sort_values("report_date").drop_duplicates("report_date", keep="last")
    rel = list(pd.to_datetime(df["available_at"], utc=True).dt.tz_convert(NY).dt.date)
    usable = ny_instant(next_monday(rel), time(0))
    days = list(pd.to_datetime(df["report_date"], utc=True).dt.date)
    seg = [0] * len(days)
    out: list[Obs] = []
    for who in ("lev_money", "asset_mgr"):
        net = (df[f"{who}_long_contracts"] - df[f"{who}_short_contracts"]).to_numpy(dtype=float)
        z = trailing_z(net, seg, Z_WEEKS, Z_MIN_WEEKS)
        out.append(Obs(obs_date=days, usable_ns=usable, value=z))
    return out[0], out[1]


def pd_coupon_obs(end: date) -> Obs:
    """Primary-dealer net nominal coupon position z-score, usable at the file's available_at."""
    keys = [*PD_OLD, *PD_NEW, *PD_LONG_2013, *PD_LONG_2022]
    df = read_parquet_sealed(
        DATA_DIR / "funding" / "nyfed_primary_dealer.parquet",
        date_col="asof_date",
        end=end,
        columns=["keyid", "value_usd_mn", "available_at"],
        where=ds.field("keyid").isin(keys),
    )
    piv = df.pivot_table(index="asof_date", columns="keyid", values="value_usd_mn", aggfunc="first")
    avail = df.groupby("asof_date")["available_at"].max()
    asof = list(pd.to_datetime(piv.index, utc=True).date)
    rows: list[tuple[date, float, int, int]] = []
    for k, d in enumerate(asof):
        if d < PD_NEW_FROM:
            cols, seg = list(PD_OLD), 0
        else:
            long_cols = PD_LONG_2022 if d.year >= 2022 else PD_LONG_2013
            cols, seg = [*PD_NEW, *long_cols], 1
        vals = piv.iloc[k].reindex(cols).to_numpy(dtype=float)
        if np.isfinite(vals).all():
            rows.append((d, float(vals.sum()), seg, k))
    level = np.array([r[1] for r in rows])
    z = trailing_z(level, [r[2] for r in rows], Z_WEEKS, Z_MIN_WEEKS)
    av = to_ns(avail.reindex(piv.index).to_numpy())
    usable = np.array([av[r[3]] for r in rows], dtype=np.int64)
    return Obs(obs_date=[r[0] for r in rows], usable_ns=usable, value=z)


def zn_iv_obs(end: date) -> Obs:
    """ZN 30-day constant-maturity ATM implied vol with the file's available_at."""
    df = read_parquet_sealed(
        DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity",
        date_col="valuation_at",
        end=end,
        columns=["target_days", "atm_iv_ann", "available_at"],
        where=ds.field("target_days") == 30.0,
    )
    df = df.dropna(subset=["atm_iv_ann"]).sort_values("valuation_at")
    return Obs(
        obs_date=list(pd.to_datetime(df["valuation_at"], utc=True).dt.tz_convert(NY).dt.date),
        usable_ns=to_ns(df["available_at"]),
        value=df["atm_iv_ann"].to_numpy(dtype=float),
    )


_PX15_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date <= $end AND volume > 0
    AND hour(timezone('America/New_York', ts_event)) = 14
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""


def fronts(root: str, end: date) -> pd.Series:
    """Front instrument id per session (rolls_volume, previous-session volume), up to ``end``."""
    df = read_parquet_sealed(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet",
        date_col="session_date",
        end=end,
        columns=["root", "front_id"],
        where=ds.field("root") == root,
    )
    df = df.dropna(subset=["front_id"])
    days = list(pd.to_datetime(df["session_date"]).dt.date)
    return pd.Series(df["front_id"].astype(np.int64).to_numpy(), index=days).sort_index()


def prices_15h(root: str, end: date) -> pd.DataFrame:
    """15:00 New York price of every contract of ``root`` (year partitions up to ``end`` only)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    files = [str(base / f"year={y}" / "*.parquet") for y in range(2010, end.year + 1)]
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        out = con.execute(_PX15_SQL, {"files": files, "end": end}).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    guard(f"ohlcv-1m:{root}", out["session_date"], end)
    return out


def same_contract_returns(px: pd.DataFrame, front: pd.Series) -> pd.Series:
    """Daily log return of the contract held into each session (the previous session's front).

    ``px``: session_date, instrument_id, px. Sessions = dates with a price of any contract. The
    return of session t is log(px[t, c] / px[t', c]) with t' the previous session and c the front
    of t' (the front of t when c has no price on t, e.g. an expired contract); NaN when neither
    contract has both prices. Never spans two contracts.
    """
    look = px.set_index(["session_date", "instrument_id"])["px"]
    look = look[~look.index.duplicated()]
    days = sorted(set(px["session_date"]))
    out = np.full(len(days), np.nan)
    for j in range(1, len(days)):
        prev = days[j - 1]
        for c in (front.get(prev), front.get(days[j])):
            if c is None:
                continue
            a = look.get((prev, int(c)))
            b = look.get((days[j], int(c)))
            if a is not None and b is not None and a > 0 and b > 0:
                out[j] = math.log(b / a)
                break
    return pd.Series(out, index=days)


def futures_ret5_obs(root: str, end: date) -> Obs:
    """Sum of the last 5 same-contract 15:00 log returns (bp), usable at 15:00 of the session."""
    ret = same_contract_returns(prices_15h(root, end), fronts(root, end))
    s5 = ret.rolling(5, min_periods=5).sum() * 1e4
    days = list(s5.index)
    return Obs(obs_date=days, usable_ns=ny_instant(days, MARK_TIME), value=s5.to_numpy())


def master_states(r_zt: FloatArray, r_zf: FloatArray, r_zn: FloatArray) -> dict[str, FloatArray]:
    """States from the Treasury marks: each value at session i uses returns up to the mark of i."""
    zt, zf, zn = pd.Series(r_zt), pd.Series(r_zf), pd.Series(r_zn)
    return {
        "zn_ret20": zn.rolling(20, min_periods=20).sum().to_numpy(),
        "zn_rv20": zn.rolling(20, min_periods=20).std(ddof=1).to_numpy(),
        "slope_2s10s_chg20": (zt - zn).rolling(20, min_periods=20).sum().to_numpy(),
        "zn_ret5": zn.rolling(5, min_periods=5).sum().to_numpy(),
        "znzf_rel5": (zn - zf).rolling(5, min_periods=5).sum().to_numpy(),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class StatePanel:
    """Every active state on the extended calendar (federal business days, then the master)."""

    names: tuple[str, ...]
    x: FloatArray  # (N_ext, S)
    days: tuple[date, ...]
    m0: int  # index of the first master session


def build_states(master: Sequence[date], bases: Mapping[str, Any], end: date) -> StatePanel:
    """The 19 active states, each as of 15:00 New York of every extended-calendar day."""
    days, m0 = extended_calendar(master)
    cut = ny_instant(days, MARK_TIME)
    cols: dict[str, FloatArray] = {}
    ms = master_states(bases["ZT"].r, bases["ZF"].r, bases["ZN"].r)
    for name, v in ms.items():
        col = np.full(len(days), np.nan)
        col[m0:] = v
        cols[name] = col
    spread, bench = swap_spread_obs(end)
    lev, am = tff_obs(end)
    vix = vix_obs(end)
    epu_asof = as_of(epu_obs(end), cut)
    sources: dict[str, Obs] = {
        "es_ret5": futures_ret5_obs("ES", end),
        "cl_ret5": futures_ret5_obs("CL", end),
        "fx6e_ret5": futures_ret5_obs("6E", end),
        "vix_level": vix,
        "vix_chg5": diff_obs(vix, 5),
        "be10_chg20": diff_obs(breakeven_obs(end), 20),
        "swapspread_chg20": diff_obs(spread, 20, bench),
        "rrp_chg20": diff_obs(rrp_obs(end), 20),
        "tga_chg20": diff_obs(tga_obs(end), 20),
        "tff_levfund_z": lev,
        "tff_assetmgr_z": am,
        "zn_iv": zn_iv_obs(end),
        "pd_coupon_z": pd_coupon_obs(end),
    }
    for name, obs in sources.items():
        cols[name] = as_of(obs, cut)
    cols["epu_mean20"] = pd.Series(epu_asof).rolling(20, min_periods=20).mean().to_numpy()
    if set(cols) != set(STATE_NAMES):
        msg = f"state set mismatch: {sorted(set(cols) ^ set(STATE_NAMES))}"
        raise ValueError(msg)
    x = np.column_stack([cols[n] for n in STATE_NAMES])
    return StatePanel(names=STATE_NAMES, x=x, days=days, m0=m0)


# ------------------------------------------------------------------ terciles


def percentile_rank(v: FloatArray, window: int, min_hist: int) -> FloatArray:
    """Rank of each value among the trailing ``window`` values ending at it (ties half)."""
    m = len(v)
    pr = np.full(m, np.nan)
    if m >= window:
        w = sliding_window_view(v, window)
        cur = v[window - 1 :, None]
        pr[window - 1 :] = ((w < cur).sum(1) + 0.5 * (w == cur).sum(1)) / window
    for j in range(min_hist - 1, min(window - 1, m)):
        h = v[: j + 1]
        pr[j] = ((h < v[j]).sum() + 0.5 * (h == v[j]).sum()) / (j + 1)
    return pr


def tercile_labels(
    x: FloatArray, window: int = WINDOW, min_hist: int = WINDOW
) -> tuple[LabelArray, BoolArray]:
    """+1 top tercile, -1 bottom, 0 middle, from the trailing ``window`` valid values known at D.

    Returns the labels and where they are defined (finite state with enough history).
    """
    lab = np.zeros(len(x), dtype=np.int8)
    dfn = np.zeros(len(x), dtype=bool)
    pos = np.flatnonzero(np.isfinite(x))
    if len(pos) < min_hist:
        return lab, dfn
    pr = percentile_rank(x[pos], window, min_hist)
    ok = np.isfinite(pr)
    lab[pos[ok]] = np.where(pr[ok] > 2 / 3, 1, np.where(pr[ok] < 1 / 3, -1, 0)).astype(np.int8)
    dfn[pos[ok]] = True
    return lab, dfn


def panel_labels(
    panel: StatePanel, x: FloatArray | None = None, min_hist: int = WINDOW
) -> tuple[LabelArray, BoolArray]:
    """Tercile labels and definedness of every state on the master sessions ``(n, S)``."""
    xs = panel.x if x is None else x
    labs, dfns = zip(
        *(tercile_labels(xs[:, s], WINDOW, min_hist) for s in range(xs.shape[1])), strict=True
    )
    lab = np.column_stack(labs)[panel.m0 :]
    dfn = np.column_stack(dfns)[panel.m0 :]
    return lab, dfn


def rotate_valid(x: FloatArray, k: int) -> FloatArray:
    """Rotate the finite values of ``x`` by ``k`` places among their own positions."""
    out = x.copy()
    pos = np.flatnonzero(np.isfinite(x))
    out[pos] = np.roll(x[pos], k)
    return out


def placebo_x(panel: StatePanel, rng: np.random.Generator) -> FloatArray:
    """Every state rotated by an independent offset in [MIN_SHIFT, m - MIN_SHIFT]."""
    cols = []
    for s in range(panel.x.shape[1]):
        m = int(np.isfinite(panel.x[:, s]).sum())
        k = int(rng.integers(MIN_SHIFT, m - MIN_SHIFT + 1))
        cols.append(rotate_valid(panel.x[:, s], k))
    return np.column_stack(cols)


# ------------------------------------------------------------------ instruments and cells


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Base marks and costs on the master sessions, and entry validity per horizon and instrument.

    ``r``, ``side``, ``roll``: (n, B) long P&L (bp per USD 3k DV01 unit, NaN as 0), cost of one
    order of one unit, cost of carrying one unit across a roll mark. ``legs``: (I, B) leg factors.
    ``valid``: (n, H, I) an entry on session D with horizon h is possible.
    """

    year: IntArray
    r: FloatArray
    side: FloatArray
    roll: FloatArray
    legs: FloatArray
    valid: BoolArray

    @property
    def n(self) -> int:
        """Number of master sessions."""
        return len(self.year)


def footprint_overlap(n: int, h: int, footprints: Sequence[tuple[int, int]]) -> BoolArray:
    """Entries at D whose holding interval (mark D, mark D+h) overlaps a footprint interval."""
    d = np.arange(n, dtype=np.int64)
    entry_t = d * DAY + MARK_MIN
    exit_t = (d + h) * DAY + MARK_MIN
    out = np.zeros(n, dtype=bool)
    for start, end in footprints:
        out |= (entry_t < end) & (exit_t > start)
    return out


def make_market(
    bases: Mapping[str, Any], year: IntArray, footprints: Sequence[tuple[int, int]]
) -> Market:
    """Market arrays from the frozen machine's bases (one per base instrument)."""
    n = len(year)
    legs = np.zeros((len(INSTRUMENTS), len(BASES)))
    for i, inst in enumerate(INSTRUMENTS):
        for b, f in F.INSTRUMENTS[inst]:
            legs[i, BASES.index(b)] = f
    valid = np.ones((n, len(HORIZONS), len(INSTRUMENTS)), dtype=bool)
    for hi, h in enumerate(HORIZONS):
        d = np.arange(n)
        inside = d + h < n
        e = np.minimum(d + h, n - 1)
        fp = footprint_overlap(n, h, footprints)
        for bi, b in enumerate(BASES):
            base = bases[b]
            ok = inside & base.has_mark & base.has_mark[e]
            ok &= (base.cum_nan[e] - base.cum_nan[d]) == 0
            if b in TREASURY:
                ok &= ~fp
            uses = legs[:, bi] != 0
            valid[:, hi, uses] &= ok[:, None]
    return Market(
        year=year,
        r=np.column_stack([np.nan_to_num(bases[b].r) for b in BASES]),
        side=np.column_stack([np.nan_to_num(bases[b].side) for b in BASES]),
        roll=np.column_stack([np.nan_to_num(bases[b].roll_unit) for b in BASES]),
        legs=legs,
        valid=valid,
    )


def hold(entries: npt.NDArray[Any], h: int) -> FloatArray:
    """Units held after each mark: sum of the entries of the last ``h`` sessions (axis 0)."""
    cs = np.cumsum(entries, axis=0, dtype=np.float64)
    out = cs.copy()
    out[h:] -= cs[:-h]
    return out


def lagged(x: FloatArray) -> FloatArray:
    """``x`` shifted one session later along axis 0 (zeros first)."""
    out = np.zeros_like(x)
    out[1:] = x[:-1]
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Cells:
    """Per-cell arrays (n, C), columns ordered (state, side, horizon, instrument)."""

    entries: BoolArray
    held_prev: BoolArray  # a unit was held into the mark of the session
    gross: FloatArray
    cost: FloatArray
    start: IntArray  # (C,) first master session where the cell's state has a tercile (n if none)


def build_cells(lab: LabelArray, dfn: BoolArray, mkt: Market) -> Cells:
    """Unit-long daily gross and own netted cost of every cell."""
    n, s = lab.shape
    i = len(INSTRUMENTS)
    side_mask = np.stack([lab == 1, lab == -1], axis=2)  # (n, S, 2)
    ent = side_mask[:, :, :, None, None] & mkt.valid[:, None, None, :, :]  # (n, S, 2, H, I)
    pos = np.empty(ent.shape)
    for hi, h in enumerate(HORIZONS):
        pos[:, :, :, hi, :] = hold(ent[:, :, :, hi, :], h)
    prev = lagged(pos)
    inst_r = mkt.r @ mkt.legs.T  # (n, I)
    inst_side = mkt.side @ np.abs(mkt.legs).T
    inst_roll = mkt.roll @ np.abs(mkt.legs).T
    gross = prev * inst_r[:, None, None, None, :]
    cost = np.abs(pos - prev) * inst_side[:, None, None, None, :]
    cost += np.minimum(pos, prev) * inst_roll[:, None, None, None, :]
    c = s * 2 * len(HORIZONS) * i
    first = np.where(dfn.any(0), dfn.argmax(0), n).astype(np.int64)
    return Cells(
        entries=ent.reshape(n, c),
        held_prev=(prev > 0).reshape(n, c),
        gross=gross.reshape(n, c),
        cost=cost.reshape(n, c),
        start=np.repeat(first, c // s),
    )


def col_info(c: int) -> tuple[int, int, int, int]:
    """(state, side, horizon index, instrument) of column ``c``."""
    i = len(INSTRUMENTS)
    h = len(HORIZONS)
    return c // (2 * h * i), (c // (h * i)) % 2, (c // i) % h, c % i


def col_key(c: int) -> str:
    """Readable cell label."""
    s, q, hi, i = col_info(c)
    return f"{STATE_NAMES[s]}/{SIDES[q]}/H{HORIZONS[hi]}/{INSTRUMENTS[i]}"


# ------------------------------------------------------------------ training and selection


def nw_auto_t(x: FloatArray, mask: BoolArray) -> FloatArray:
    """Column-wise Newey-West t of the mean over the rows in ``mask`` (desk_cost.nw_t lag rule).

    ``x`` is zero outside the mask and each column's masked rows are contiguous.
    """
    m = mask.sum(0).astype(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = x.sum(0) / m
        e = (x - mean) * mask
        s = (e * e).sum(0) / m
        lag = np.floor(4 * (np.maximum(m, 1) / 100) ** (2 / 9)).astype(np.int64)
        for j in range(1, int(lag.max(initial=0)) + 1):
            w = np.where(lag >= j, 1 - j / (lag + 1), 0.0)
            s = s + 2 * w * (e[j:] * e[:-j]).sum(0) / m
        t = mean / np.sqrt(s / m)
    return np.where((m >= 10) & (s > 0), t, np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Train:
    """Training statistics of every cell for one test year (NaN t when not computed)."""

    sign: IntArray
    t: FloatArray
    k: IntArray
    sd: FloatArray
    halves: BoolArray
    eligible: BoolArray


def train_year(cells: Cells, year: IntArray, y: int) -> Train:
    """Walk-forward training of every cell on sessions dated before 1 January ``y`` only."""
    e = int(np.searchsorted(year, y))
    ncol = cells.gross.shape[1]
    rows = np.arange(e)[:, None]
    mask = rows > cells.start[None, :]
    g = np.where(mask, cells.gross[:e], 0.0)
    c = np.where(mask, cells.cost[:e], 0.0)
    ent = cells.entries[:e]
    k = ent.sum(0).astype(np.int64)
    sign = np.where(g.sum(0) >= 0, 1, -1).astype(np.int64)
    net = sign.astype(np.float64) * g - c
    cum_e = np.cumsum(ent, axis=0)
    split = np.argmax(cum_e > (k // 2)[None, :], axis=0)
    cum_net = np.cumsum(net, axis=0)
    first = cum_net[split, np.arange(ncol)] if e else np.zeros(ncol)
    total = cum_net[-1] if e else np.zeros(ncol)
    halves = (k > 0) & (first > 0) & (total - first > 0)
    t = np.full(ncol, np.nan)
    sd = np.full(ncol, np.nan)
    cand = np.flatnonzero((k >= MIN_ACTIVE) & halves)
    if len(cand):
        t[cand] = nw_auto_t(net[:, cand], mask[:, cand])
        held = cells.held_prev[:e][:, cand] & mask[:, cand]
        nh = held.sum(0)
        with np.errstate(invalid="ignore", divide="ignore"):
            mu = (net[:, cand] * held).sum(0) / nh
            var = (((net[:, cand] - mu) * held) ** 2).sum(0) / (nh - 1)
        sd[cand] = np.sqrt(var)
    eligible = (k >= MIN_ACTIVE) & halves & np.isfinite(t) & (t >= T_MIN) & (sd > 0)
    return Train(sign=sign, t=t, k=k, sd=sd, halves=halves, eligible=eligible)


@dataclass(frozen=True, slots=True, kw_only=True)
class Held:
    """A cell held in one test year."""

    col: int
    year: int
    sign: int
    t: float
    k: int
    sd: float
    weight: float


def select_year(tr: Train, y: int) -> list[Held]:
    """At most one eligible cell per state (highest training t), sized to equal risk."""
    per_state = len(tr.t) // len(STATE_NAMES)
    picks: list[int] = []
    for s in range(len(STATE_NAMES)):
        cols = np.arange(s * per_state, (s + 1) * per_state)
        ok = cols[tr.eligible[cols]]
        if len(ok):
            picks.append(int(ok[np.argmax(tr.t[ok])]))
    if not picks:
        return []
    h = {c: HORIZONS[col_info(c)[2]] for c in picks}
    r_y = min(float(tr.sd[c]) / h[c] for c in picks)
    return [
        Held(
            col=c,
            year=y,
            sign=int(tr.sign[c]),
            t=float(tr.t[c]),
            k=int(tr.k[c]),
            sd=float(tr.sd[c]),
            weight=r_y / float(tr.sd[c]),
        )
        for c in picks
    ]


def book_positions(cells: Cells, mkt: Market, held: Iterable[Held]) -> FloatArray:
    """Signed units per base instrument held after each mark (n, B)."""
    q = np.zeros((mkt.n, len(BASES)))
    for hc in held:
        _, _, hi, i = col_info(hc.col)
        ent = cells.entries[:, hc.col] & (mkt.year == hc.year)
        p = hold(ent, HORIZONS[hi])
        q += (hc.sign * hc.weight) * p[:, None] * mkt.legs[i][None, :]
    return q


def book_ledger(q: FloatArray, mkt: Market) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost of signed base positions (a roll = sell old + buy new)."""
    qp = lagged(q)
    gross = (qp * mkt.r).sum(1)
    carried = np.where(qp * q > 0, np.minimum(np.abs(qp), np.abs(q)), 0.0)
    cost = (mkt.side * np.abs(q - qp) + mkt.roll * carried).sum(1)
    return gross, cost


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run of the machine: cells held per test year and the daily book."""

    held: dict[int, list[Held]]
    gross: FloatArray
    cost: FloatArray

    @property
    def net(self) -> FloatArray:
        """Daily net (bp per USD 3k DV01 unit)."""
        return self.gross - self.cost


def run_machine(lab: LabelArray, dfn: BoolArray, mkt: Market, years: Sequence[int]) -> Machine:
    """Cells, walk-forward selection per test year, sizes and the netted daily book."""
    cells = build_cells(lab, dfn, mkt)
    held = {y: select_year(train_year(cells, mkt.year, y), y) for y in years}
    q = book_positions(cells, mkt, [h for hs in held.values() for h in hs])
    gross, cost = book_ledger(q, mkt)
    return Machine(held=held, gross=gross, cost=cost)


# ------------------------------------------------------------------ statistics and outputs


def fin(x: float) -> float | None:
    """Rounded finite float or None."""
    return round(float(x), 6) if math.isfinite(float(x)) else None


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series (0 when flat)."""
    return float(F.sharpe(x))


def period_stats(net: FloatArray, year: IntArray, years: Sequence[int]) -> dict[str, Any]:
    """Daily-ledger statistics of the sessions in ``years`` (frozen conventions)."""
    m = np.isin(year, list(years))
    x = net[m]
    by_year = {int(y): float(net[year == y].sum()) for y in years}
    flat = float(x.std()) == 0.0
    t10 = 0.0 if flat else float(newey_west_t(x, F.BOOK_NW_LAG))
    ta = 0.0 if flat else float(desk_cost.nw_t(x))
    return {
        "years": [int(y) for y in years],
        "sessions": int(m.sum()),
        "active_sessions": int((x != 0).sum()),
        "sharpe": fin(sharpe(x)),
        "nw_t_lag10": fin(t10),
        "nw_t_auto": fin(ta),
        "mean_daily_net_bp": fin(float(x.mean())),
        "years_positive": int(sum(v > 0 for v in by_year.values())),
        "net_by_year_bp": {str(k): fin(v) for k, v in by_year.items()},
        "sharpe_by_year": {str(y): fin(sharpe(net[year == y])) for y in years},
    }


def concentration(
    lab: LabelArray, dfn: BoolArray, mkt: Market, mach: Machine, years: Sequence[int]
) -> dict[str, Any]:
    """Gross, cost and the book without each held state (sizes unchanged), on ``years``."""
    cells = build_cells(lab, dfn, mkt)
    m = np.isin(mkt.year, list(years))
    every = [h for hs in mach.held.values() for h in hs]
    ex: dict[str, Any] = {}
    for s in sorted({col_info(h.col)[0] for h in every if h.year in years}):
        keep = [h for h in every if col_info(h.col)[0] != s]
        g, c = book_ledger(book_positions(cells, mkt, keep), mkt)
        x = (g - c)[m]
        ex[STATE_NAMES[s]] = {"sharpe": fin(sharpe(x)), "nw_t_lag10": fin(newey_west_t(x, 10))}
    gross, cost = float(mach.gross[m].sum()), float(mach.cost[m].sum())
    return {
        "years": [int(y) for y in years],
        "gross_sharpe": fin(sharpe(mach.gross[m])),
        "cost_share_of_gross": fin(cost / gross) if gross else None,
        "book_without_state": ex,
    }


def pct_rank(values: FloatArray, x: float) -> float:
    """Share of ``values`` below ``x`` (ties half), in percent."""
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def periods_for(years: Sequence[int]) -> dict[str, list[int]]:
    """Each named period's years that are test years of this run."""
    out: dict[str, list[int]] = {}
    for name, ys in PERIODS.items():
        sel = [y for y in years if y in ys]
        if sel:
            out[name] = sel
    return out


def held_summary(mach: Machine) -> dict[str, Any]:
    """Cells held per year and how often each cell, state and instrument was held."""
    per_year = {
        str(y): [
            {
                "cell": col_key(h.col),
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_entries": h.k,
                "relative_weight": round(h.weight, 4),
            }
            for h in hs
        ]
        for y, hs in mach.held.items()
    }
    every = [h for hs in mach.held.values() for h in hs]
    dec = [h for h in every if h.year in PERIODS[DECISION]]

    def top(xs: Iterable[str], k: int = 15) -> list[list[Any]]:
        return [[a, b] for a, b in Counter(xs).most_common(k)]

    return {
        "per_year": per_year,
        "n_cells_per_year": {y: len(v) for y, v in per_year.items()},
        "most_held_cells_all_years": top(f"{col_key(h.col)} ({h.sign:+d})" for h in every),
        "most_held_cells_2019_2024": top(f"{col_key(h.col)} ({h.sign:+d})" for h in dec),
        "states_held_2019_2024": top((STATE_NAMES[col_info(h.col)[0]] for h in dec), 20),
        "instruments_held_2019_2024": top((INSTRUMENTS[col_info(h.col)[3]] for h in dec), 12),
        "horizons_held_2019_2024": top((f"H{HORIZONS[col_info(h.col)[2]]}" for h in dec), 2),
    }


def code_hash(path: Path) -> str:
    """sha256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clockwf1_book(inp: Any) -> FloatArray:
    """CLOCKWF-1's 2019-2024 full daily book from the frozen machine (master sessions)."""
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=list(PERIODS[DECISION]),
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    return np.asarray(wf.net["full"], dtype=float)


def compare_clockwf1(net: FloatArray, wf: FloatArray, year: IntArray) -> dict[str, Any]:
    """Daily correlation and the equal-risk sum on 2019-2024."""
    m = np.isin(year, list(PERIODS[DECISION]))
    a, b = net[m], wf[m]
    sa, sb = float(a.std(ddof=1)), float(b.std(ddof=1))
    corr = float(np.corrcoef(a, b)[0, 1]) if sa > 0 and sb > 0 else math.nan
    combo = (a / sa if sa > 0 else 0 * a) + b / sb
    return {
        "sessions": int(m.sum()),
        "clockwf1_sharpe": fin(sharpe(b)),
        "statewf1_sharpe": fin(sharpe(a)),
        "daily_corr": fin(corr),
        "equal_risk_sum_sharpe": fin(sharpe(combo)),
        "equal_risk_sum_above_clockwf1": bool(sharpe(combo) > sharpe(b)),
    }


def verdict(dec: Mapping[str, Any], pl_pct: float, cmp: Mapping[str, Any]) -> dict[str, Any]:
    """Gates 1 and 2 of the card (gate 3 is the lead's comparison of builds)."""
    g1 = {
        "sharpe_ge_0.7": (dec["sharpe"] or 0.0) >= PASS_SHARPE,
        "nw_t_ge_2": (dec["nw_t_lag10"] or 0.0) >= PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= PASS_YEARS,
        "above_placebo_p95": pl_pct > PASS_PLACEBO_PCT,
    }
    corr = cmp["daily_corr"]
    g2 = {
        "corr_lt_0.3": corr is not None and corr < PASS_CORR,
        "equal_risk_sum_above_clockwf1": bool(cmp["equal_risk_sum_above_clockwf1"]),
    }
    return {
        "gate1": g1,
        "gate1_pass": all(g1.values()),
        "gate2": g2,
        "gate2_pass": all(g2.values()),
        "gate3": "both builds agree: judged by the lead against screen T",
        "pass_this_build": all(g1.values()) and all(g2.values()),
    }


def state_info(panel: StatePanel, dfn: BoolArray, days: Sequence[date]) -> list[dict[str, Any]]:
    """Source, lag, first tercile session and counts per state (no state values)."""
    out: list[dict[str, Any]] = []
    for spec in STATES:
        row: dict[str, Any] = {"state": spec.name, "source": spec.source, "lag": spec.lag}
        if spec.dropped:
            row["dropped"] = spec.dropped
        else:
            s = STATE_NAMES.index(spec.name)
            col = dfn[:, s]
            row["first_tercile_session"] = days[int(col.argmax())].isoformat() if col.any() else ""
            row["master_sessions_with_tercile"] = int(col.sum())
            row["valid_values_extended"] = int(np.isfinite(panel.x[:, s]).sum())
        out.append(row)
    return out


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per (sample, metric); finite values only, status ok."""
    rows: list[dict[str, Any]] = []
    for sample, period in (("development", DEVELOPMENT), ("validation", DECISION)):
        st = res["book"][period]
        metrics: list[tuple[str, Any, str]] = [
            ("sharpe", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("nw_t_auto", st["nw_t_auto"], "t"),
            ("mean_daily_net_bp", st["mean_daily_net_bp"], "bp"),
            ("years_positive", st["years_positive"], "count"),
            ("placebo_percentile", res["placebo"][period]["percentile"], "pct"),
            ("placebo_p95_sharpe", res["placebo"][period]["p95"], "ratio"),
        ]
        if sample == "validation":
            cmp = res["clockwf1"]
            metrics += [
                ("corr_clockwf1_daily", cmp["daily_corr"], "ratio"),
                ("equal_risk_sum_sharpe", cmp["equal_risk_sum_sharpe"], "ratio"),
                ("clockwf1_sharpe", cmp["clockwf1_sharpe"], "ratio"),
                ("gate1_pass", float(res["verdict"]["gate1_pass"]), "bool"),
                ("gate2_pass", float(res["verdict"]["gate2_pass"]), "bool"),
            ]
        for metric, value, unit in metrics:
            if value is None or not math.isfinite(float(value)):
                continue
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": round(float(value), 6),
                    "unit": unit,
                    "n_obs": int(st["sessions"]),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": f"L0 b48 screen U (Claude), {CARD} H1 {period}; see b48u/REPORT.md",
                }
            )
    return rows


# ------------------------------------------------------------------ the run


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs, the state panel and the market arrays of one run."""

    inp: Any
    panel: StatePanel
    mkt: Market


def load_all(cfg: RunConfig) -> Loaded:
    """Frozen machine inputs (marks, costs, OPS-1 footprint) and the 19 states, sealed."""
    if code_hash(FROZEN_PATH) != FROZEN_SHA256:
        msg = f"frozen machine changed: {code_hash(FROZEN_PATH)}"
        raise RuntimeError(msg)
    years = F.POSTPASS_YEARS if cfg.post_pass else tuple(range(2019, 2025))
    inp = F.load_inputs(F.make_config(years, post_pass=cfg.post_pass))
    cal = inp.cal
    panel = build_states(cal.days, inp.bases, cfg.data_end)
    mkt = make_market(inp.bases, np.asarray(cal.year, dtype=np.int64), inp.footprints)
    seal = {**LOADED, **{f"frozen:{k}": v for k, v in F.LOADED.items()}}
    if max(seal.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    return Loaded(inp=inp, panel=panel, mkt=mkt)


def run_default(cfg: RunConfig, n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: real machine, placebo, CLOCKWF-1 comparison; writes results and trials."""
    ld = load_all(cfg)
    cal, mkt, years = ld.inp.cal, ld.mkt, cfg.test_years
    lab, dfn = panel_labels(ld.panel)
    mach = run_machine(lab, dfn, mkt, years)
    per = periods_for(years)
    book = {p: period_stats(mach.net, mkt.year, ys) for p, ys in per.items()}
    lab_v, dfn_v = panel_labels(ld.panel, min_hist=VARIANT_MIN_HISTORY)
    var = run_machine(lab_v, dfn_v, mkt, years)
    pl: dict[str, list[float]] = {p: [] for p in per}
    for k in range(n_placebo):
        lab_p, dfn_p = panel_labels(ld.panel, placebo_x(ld.panel, np.random.default_rng(SEED + k)))
        m = run_machine(lab_p, dfn_p, mkt, years)
        for p, ys in per.items():
            pl[p].append(sharpe(m.net[np.isin(mkt.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    placebo: dict[str, Any] = {"n": n_placebo}
    for p, ys in per.items():
        v = np.array(pl[p]) if pl[p] else np.zeros(1)
        placebo[p] = {
            "percentile": fin(pct_rank(v, sharpe(mach.net[np.isin(mkt.year, ys)]))),
            "p50": fin(float(np.percentile(v, 50))),
            "p95": fin(float(np.percentile(v, 95))),
            "p99": fin(float(np.percentile(v, 99))),
        }
    cmp = compare_clockwf1(mach.net, clockwf1_book(ld.inp), mkt.year)
    seal = {**LOADED, **{f"frozen:{k}": v for k, v in F.LOADED.items()}}
    max_latest = max(seal.values())
    if max_latest >= SEAL.isoformat():
        msg = f"seal breached: {max_latest}"
        raise SealError(msg)
    res: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(Path(__file__)),
        "frozen_sha256": FROZEN_SHA256,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": cfg.post_pass,
            "window": WINDOW,
            "t_min": T_MIN,
            "min_active": MIN_ACTIVE,
            "book_nw_lag": F.BOOK_NW_LAG,
        },
        "seal": {
            "latest_date_loaded": seal,
            "max_latest": max_latest,
            "first_unreadable": SEAL.isoformat(),
        },
        "data": {
            "master_sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "extended_calendar_days": len(ld.panel.days),
            "states_active": len(STATE_NAMES),
            "cells": len(STATE_NAMES) * 2 * len(HORIZONS) * len(INSTRUMENTS),
            "ops1_operations": ld.inp.n_ops,
        },
        "states": state_info(ld.panel, dfn, cal.days),
        "book": book,
        "held": held_summary(mach),
        "placebo": placebo,
        "clockwf1": cmp,
        "concentration_2019_2024": concentration(lab, dfn, mkt, mach, PERIODS[DECISION]),
        "variant_terciles_from_250": {
            "note": "information only: terciles from 250 values (expanding to 750), no placebo",
            "book": {p: period_stats(var.net, mkt.year, ys) for p, ys in per.items()},
            "n_cells_per_year": {str(y): len(v) for y, v in var.held.items()},
        },
    }
    res["verdict"] = verdict(book[DECISION], placebo[DECISION]["percentile"] or 0.0, cmp)
    (HERE / OUT_RESULTS).write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res, res["code_sha256"])
    (HERE / OUT_TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def run_post_pass(cfg: RunConfig) -> dict[str, Any]:
    """The card's single frozen read of 2025-2026 (never run by this screen)."""
    ld = load_all(cfg)
    lab, dfn = panel_labels(ld.panel)
    mach = run_machine(lab, dfn, ld.mkt, cfg.test_years)
    per = periods_for(cfg.test_years)
    res = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "code_sha256": code_hash(Path(__file__)),
        "config": {"test_years": list(cfg.test_years), "data_end": cfg.data_end.isoformat()},
        "seal": {"latest_date_loaded": dict(LOADED)},
        "book": {p: period_stats(mach.net, ld.mkt.year, ys) for p, ys in per.items()},
        "held": held_summary(mach),
    }
    (HERE / OUT_POSTPASS).write_text(json.dumps(res, indent=1, default=str) + "\n")
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo``, ``--post-pass-read`` (refused by default)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--post-pass-read", action="store_true", help="single read of 2025-2026")
    ap.add_argument("--confirm-builds-agree", action="store_true", help="gate 3, by the lead")
    args = ap.parse_args(argv)
    if args.post_pass_read:
        check_post_pass_allowed(
            HERE / OUT_RESULTS, HERE / OUT_POSTPASS, builds_agree=args.confirm_builds_agree
        )
        res = run_post_pass(make_config(None, post_pass=True))
        print(json.dumps(res["book"], indent=1))
        return 0
    res = run_default(make_config(None, post_pass=False), args.placebo)
    show = {
        "book": {
            p: {k: v for k, v in st.items() if k != "net_by_year_bp"}
            for p, st in res["book"].items()
        },
        "placebo": res["placebo"],
        "clockwf1": res["clockwf1"],
        "verdict": res["verdict"],
        "n_cells_per_year": res["held"]["n_cells_per_year"],
        "max_latest": res["seal"]["max_latest"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
