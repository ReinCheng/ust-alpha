# ruff: noqa: PLR0911, PLR0915, PLR0917
"""L0 batch 37 screen B (Claude, second implementation): six daily cards from public sources.

Binding rules: ``research/signals/L0/batch_2026-12-08_b37_unconv_daily.md`` (frozen specifics win),
the source sections it names in ``research/ideas/unconventional_2026-12-08/`` and the common rules
of batches 36 and 31. The numbered rulings are ``RULINGS`` below (also written to ``results.json``
and ``REPORT.md``); they were fixed before any return was computed. Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b37b/run_b37b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level,
no trade ledger, no cost parameter). Nothing dated 2025-01-01 or later is loaded.
"""

import hashlib
import json
import math
import os
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.book.ledger import year_share
from ustalpha.cashrv.cards import se_floor
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import basis, cash
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.reference import eom1_mtm
from ustalpha.studies import roll2

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
DATA_FROM: Final = date(2010, 1, 1)
K_DV01: Final = desk_cost.DECISION_K
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
NB_DEV_START: Final = date(2011, 7, 1)
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")
USD_PER_POINT: Final[dict[str, float]] = {r: 2000.0 if r == "ZT" else 1000.0 for r in ROOTS}
FEE_USD_SIDE: Final = 1.25
MONTH_CODE: Final[dict[str, int]] = {"H": 3, "M": 6, "U": 9, "Z": 12}
VAL_YEARS: Final = 4.0
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CORR_MIN_OBS: Final = 250
ROLL_EXIT_OFFSET: Final = -3  # common rule: exit at FND-3 if the hold would cross

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, date] = {}

RULINGS: Final = (
    "1 Seal: every read filters year partitions and dates to < 2025-01-01 before loading "
    "(settlements, 1-minute bars, FedInvest, funding rates, GSW, auctions, security master); "
    "a guard raises on any later row and records the latest date per input.",
    "2 Windows: development 2010-06-07..2018-12-31 (NBTIME-1 from 2011-07-01), validation "
    "2019-2022, recent 2023-2024, all in one run and reported apart. An event belongs to the "
    "window of its entry session; its daily P&L is booked on the sessions it spans (a hold may "
    "run past the window end). An event whose exit would fall on or after 2025-01-01 is dropped "
    "and counted. Inputs may look back before a window.",
    "3 Sessions: CBOT Treasury sessions = trade dates with a ZN outright settlement in the data "
    "(checked against the CBOT rule calendar of ustalpha.studies.roll2). 'FND-k', 'TDk', 'hold "
    "n sessions' count these sessions. The rule calendar extends the list past 2024 only to "
    "locate the first notice days of 2025 contracts (no data).",
    "4 Contracts: quarterly outrights keyed by root and delivery month (symbol decoded against "
    "the trade date; ids are reused). FND = last business day before the delivery month "
    "(roll2.first_notice_day). The held contract for an entry at session d is the nearest "
    "contract with d before its FND-3; every hold exits at the earlier of its scheduled exit and "
    "FND-3 of the held contract (rolls never crossed). ROLLPRES-1 holds the deferred contract it "
    "names.",
    "5 Prices and P&L: entries, exits and daily marks are CME settlements of the held contract "
    "(the 15:00 New York settlement, executable as trade at settlement). P&L in bp of yield per "
    "USD 3k DV01 = settlement change in points x 100 / dv01_bp, dv01_bp from "
    "ustalpha.risk.dv01.futures_dv01_bp_series (GSW strictly before the entry session, RISK-1), "
    "fixed at entry for the life of the event. A missing interior settlement carries the last one.",
    "6 Decision prices: a rule that reads day d's own price and trades at d's settlement uses the "
    "15:00 mark instead (close of the contract's last 1-minute bar starting 14:00-14:59 New York "
    "on d, PROCESS 2b C1); no mark, no signal. A settlement of d-1 read at d's 15:00 decision must "
    "be known by then (final received by 15:00, or a preliminary received by 15:00 with the same "
    "value); otherwise the rule skips d (counted). Open interest for d is used only from its "
    "open_interest_at.",
    "7 Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost; the l0b30 extract, cross-"
    "checked against the private table, which supplies UB); entry cost on the entry session and "
    "exit cost on the exit session of the daily ledger. A fractional tranche pays the 3k per-order "
    "bp rate times its weight. Stress: one tick per side (the contract's min_price_increment) "
    "plus USD 1.25 per contract per side, in place of desk-v1. desk-v2 only if UST_DESK_V2_BP is "
    "set (its value is never written); it was not set for this run.",
    "8 Events: per-event figures are bp per USD 3k DV01 of the event's own position (an NBTIME-1 "
    "tranche of 1/5 unit is scaled to a full unit). Events stack: overlapping events of one arm "
    "and root are separate positions summed in the daily ledger. Pooled arms: each root's event is "
    "a full unit and the daily ledger is the sum over roots.",
    "9 Statistics: event t = iid t of per-event net; floored daily t = mean / max(iid, NW10, NW21) "
    "SE of the daily net ledger including flat sessions (ustalpha.cashrv.cards.se_floor); by year "
    "(entry year); top-5 share = summed net of the five best ledger days over the window's summed "
    "net (and the same for the five best events); gross / round trip = mean gross per event over "
    "the mean desk-v1 round trip per event.",
    "10 L0 (development): floored daily t >= 2.0; net per event > 0 in at least 2 of the "
    "sub-periods 2010-12 (NBTIME-1 2011-07..2012), 2013-15, 2016-18; gross >= 3x round trip; "
    "validation MDE = 2 x sd(development net per event) / sqrt(N_val), N_val = development "
    "events per year x 4, <= development mean net. Fewer than 100 development events = "
    "underpowered (cannot pass L0); the four-gate result is still reported.",
    "11 Book admission (batch 16 + batch 31), H1 only: daily mean net > 0 in development and "
    "validation; development floored daily t >= 1.0; daily mean without the five best days > 0 "
    "in each of the two; largest calendar-year share of summed daily net <= 40% development, "
    "<= 60% validation; correlation with the EOM-1 proxy < 0.3 (each window and development plus "
    "validation pooled, at least 250 common sessions); recent net per event > 0.",
    "12 EOM-1 proxy: ustalpha.screen.reference.eom1_mtm(sample) daily net (long ZN over the last "
    "three marked sessions of each month); correlated with each arm's daily net ledger on common "
    "sessions.",
    "13 Holm: two-sided normal p of each arm's development floored daily t, Holm-adjusted over the "
    "card's arms (H1 and its secondaries). H1 alone decides; secondaries are never admitted.",
    "14 Event calendars: FOMC statements from configs/calendars/fomc_events.csv (scheduled and "
    "unscheduled; 'FOMC weeks' use scheduled statements, ISO week Monday-Sunday). 08:30 releases: "
    "the BLS file (employment, CPI, PPI, ECI, import prices) plus weekly jobless claims by rule "
    "(every Thursday, the Wednesday before when Thursday is New Year, Independence Day, "
    "Thanksgiving or Christmas). 10:00 releases: ISM manufacturing, ISM services and Conference "
    "Board confidence (configs/events/us_1000_rule_releases.csv). Other 08:30 or 10:00 releases "
    "(retail sales, GDP, durable goods, housing, Michigan sentiment, ...) are not held: a stated "
    "gap; OISHOCK-1 reports a release-spike diagnostic. Coupon auctions: every note and bond "
    "auction (TIPS included, FRN excluded) in configs/calendars/treasury_auctions_notes_bonds.csv.",
    "15 NBTIME-1 net basis: for contract C and day t, every deliverable "
    "(ustalpha.data.basis.deliverable_basket, eligible on t) with a FedInvest END OF DAY price on "
    "t (the 15:30 snapshot), C's settlement on t, cash settlement t+1 Fedwire day, regular "
    "semiannual coupons (odd first coupons not modelled, as batch 19), income and financed "
    "exposure to C's last delivery day, act/360 at the overnight fixing dated on or before t "
    "(SOFR from 2018-04-02, EFFR before, as batch 19 ruling 7). CTD = largest implied repo; "
    "NB = (gross basis - carry) x 32, in 32nds.",
    "16 NBTIME-1 timing: NB(t) is usable at d only if t < d, the END OF DAY price of t was "
    "released (eod_available_at) and t's settlement was known by d's 15:00. At d the 20 latest "
    "usable NB of the held contract C are taken; the latest must be d-1 or d-2 and the 20 must lie "
    "within the last 25 sessions; s = sign(MA5 - MA20); s = 0 no trade. CTD-switch day: the CTD "
    "of the latest NB differs from the CTD of the one before. FND-10 onwards: no entry from FND-10 "
    "through FND of the expiring contract.",
    "17 NBTIME-1 tranches: each eligible session opens 1/5 unit, held 5 sessions (to the "
    "settlement of d+5), capped at FND-3; H1 direction -s, S1 +s; S2 = H1 summed over ZT, ZF, ZN, "
    "ZB.",
    "18 ROLLPRES-1: for each root and roll (expiring C, deferred C'), SS = P_C - P_C'; dSS = "
    "SS(FND-5) - SS(FND-15), both from the 15:00 marks of both contracts (FND-15: the settlement "
    "spread when a mark is missing; FND-5: no mark, no event). Top quintile: dSS above the 80th "
    "percentile (numpy linear) of the root's previous 12 defined dSS; bottom: below the 20th. H1: "
    "top -> short C', bottom -> long C', at the FND-5 settlement, held 10 sessions; S1 the "
    "opposite; pooled ZT ZF ZN ZB UB. OI pace (report only): C' share of C + C' open interest "
    "for trade date FND-6 (known by FND-5 15:00) against the median of the previous 12 rolls.",
    "19 OISHOCK-1: front-panel (rates_1m v2) bars of session d; window = bars starting "
    "08:20-08:49 New York; V = window volume; r = close of the last window bar minus the last "
    "trade before 08:20 (close of the last bar starting before 08:20 in the session; else the "
    "08:20 open), in points; trigger V >= 3 x median V of the previous 20 sessions and |r| >= 2 x "
    "sd(r) of the previous 60 sessions (ddof 1; all previous sessions, excluded days included). "
    "Excluded days: 08:30 or 10:00 release, FOMC statement, coupon auction, no 15:00 close. "
    "Confirmation: (P15 - P0) / (P1 - P0) >= 0.5 with P15 the 15:00 mark. Enter sign(r) at d's "
    "settlement of the held contract; H1 3 sessions, S1 1, S2 5; S3 = H1 on ZF, ZN, UB summed.",
    "20 OIACC-1: aggregate OI(t) = sum of open interest of the root's outright contracts for "
    "trade date t received by the decision (t+1 15:00), valid only if those records cover at "
    "least 99% of all records for t. H(t), L(t) = high and low of the held contract's 1-minute "
    "bars starting 08:20-14:59 on t (contract held from d+1). Signal at d: dH(d), dH(d-1), dL(d), "
    "dL(d-1) > 0, d2H(d) = dH(d) - dH(d-1) > 0, d2L(d) > 0, dOI(d), dOI(d-1) > 0, d2OI(d) > 0 -> "
    "long; price mirror with the same OI conditions -> short. Entry at d+1's settlement, hold 3 "
    "sessions. S1: sign(settle(d) - settle(d-1)) of the held contract when dOI(d) > 0, 1 session, "
    "entry d+1. Exclusions for every arm: entry session within FND-15..FND+2 of any contract, or "
    "in an ISO week with a scheduled FOMC statement. S2 = H1 summed over ZT ZF ZN ZB UB.",
    "21 XRUN8-1: held contract's own settlements (no splicing); P(t) = settlement for t < d and "
    "the 15:00 mark for d (ruling 6); SMA5(t) = mean P(t-4..t). Long trigger at d: P(t) > SMA5(t) "
    "for each of t = d-8..d-1 and P(d) < SMA5(d); short mirror (8 below, first above). Enter at "
    "d's settlement, hold 10 sessions, cap FND-3. S1 the opposite sign; S2 H1 on ZN alone. "
    "Diagnostic (report only): the same rule with d's settlement as the trigger price.",
    "22 TDM10-1: trading day k = k-th session of the calendar month (ruling 3). Long the held "
    "contract from TD9's settlement to TD12's (3 sessions). H1 ZN; S1 ZB; S2 ZN without "
    "February, May, August and November.",
    "23 Report-only diagnostics (never a verdict): long and short apart; entry one session later "
    "(H1); the one-tick stress; OISHOCK-1 days whose 08:30 bar volume is at least 5x the median of "
    "the 08:20-08:29 bars (an unheld release is likely) and the source's asymmetric hold (longs 5, "
    "shorts 1); ROLLPRES-1 OI pace; XRUN8-1 settlement trigger; NBTIME-1 net basis level checks.",
)


# ---------------------------------------------------------------------------------------------
# Seal and small helpers
# ---------------------------------------------------------------------------------------------


def as_date(x: Any) -> date:
    """A calendar date from a date, datetime or pandas timestamp (tz-aware -> New York date)."""
    if isinstance(x, pd.Timestamp):
        return x.tz_convert(NY).date() if x.tzinfo is not None else x.date()
    if isinstance(x, datetime):
        return x.astimezone(NY).date() if x.tzinfo is not None else x.date()
    if isinstance(x, date):
        return x
    return pd.Timestamp(x).date()


def guard(days: Iterable[Any], what: str) -> None:
    """Raise if any loaded date is on or after the seal; record the latest date per input."""
    values = [as_date(d) for d in days if d is not None and not pd.isna(d)]
    if not values:
        return
    last = max(values)
    if last >= SEAL:
        msg = f"{what}: a row dated {last} is sealed (>= {SEAL})"
        raise ValueError(msg)
    LOADED[what] = max(LOADED.get(what, last), last)


def ny_ns(day: date, hour: int, minute: int = 0) -> int:
    """UTC nanoseconds of a New York wall-clock time on ``day``."""
    ts = pd.Timestamp(datetime(day.year, day.month, day.day, hour, minute), tz=NY)
    return int(ts.tz_convert("UTC").value)


def decode_delivery(symbol: str, trade_day: date) -> int:
    """Delivery month as ``yyyymm`` of a one-digit-year quarterly symbol traded on ``trade_day``."""
    month = MONTH_CODE[symbol[-2]]
    digit = int(symbol[-1])
    year = trade_day.year + (digit - trade_day.year) % 10
    return year * 100 + month


def deliveries_grid(first: int = 201003, last: int = 202512) -> list[int]:
    """Quarterly delivery months ``yyyymm`` from ``first`` to ``last`` inclusive."""
    out: list[int] = []
    y, m = divmod(first, 100)
    while y * 100 + m <= last:
        out.append(y * 100 + m)
        m += 3
        if m > 12:
            y, m = y + 1, m - 12
    return out


def fnd_date(delivery: int) -> date:
    """First notice day of a delivery month ``yyyymm``."""
    y, m = divmod(delivery, 100)
    return roll2.first_notice_day(y, m)


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Session dates with data, the rule-calendar extension and FND indices per delivery."""

    days: list[date]  # data sessions, < SEAL
    ext: list[date]  # days plus rule business days to 2025-12-31 (index only)
    deliveries: list[int]
    fnd_i: dict[int, int]  # index in ``ext`` of the FND of each delivery
    decision_ns: IntArray  # 15:00 New York of each data session, UTC ns

    @property
    def n(self) -> int:
        """Number of data sessions."""
        return len(self.days)

    def index_of(self, day: date) -> int:
        """Index of the last session on or before ``day`` (in ``ext``)."""
        return int(np.searchsorted(np.array(self.ext, dtype="datetime64[D]"), day, "right")) - 1

    def held(self, i: int) -> int:
        """Delivery of the contract held for an entry at session ``i`` (ruling 4)."""
        for dlv in self.deliveries:
            if i < self.fnd_i[dlv] + ROLL_EXIT_OFFSET:
                return dlv
        msg = f"no held contract for session {i}"
        raise ValueError(msg)

    def exit_cap(self, delivery: int) -> int:
        """Last session a position in ``delivery`` may be held to (FND-3)."""
        return self.fnd_i[delivery] + ROLL_EXIT_OFFSET

    def near_fnd(self, i: int, before: int, after: int) -> bool:
        """True when session ``i`` lies within FND-before..FND+after of any delivery."""
        return any(f - before <= i <= f + after for f in self.fnd_i.values())


def make_calendar(sessions: Sequence[date]) -> Calendar:
    """Build the calendar from the data sessions (< SEAL) and the rule calendar of 2025."""
    days = sorted(sessions)
    guard(days, "sessions")
    extra: list[date] = []
    day = SEAL
    while day <= date(2025, 12, 31):
        if roll2.is_business_day(day):
            extra.append(day)
        day += timedelta(days=1)
    ext = [*days, *extra]
    arr = np.array(ext, dtype="datetime64[D]")
    deliveries = deliveries_grid()
    fnd_i = {
        d: int(np.searchsorted(arr, np.datetime64(fnd_date(d)), "right")) - 1 for d in deliveries
    }
    dec = np.array([ny_ns(d, 15) for d in days], dtype=np.int64)
    return Calendar(days=days, ext=ext, deliveries=deliveries, fnd_i=fnd_i, decision_ns=dec)


# ---------------------------------------------------------------------------------------------
# Market data
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class RootData:
    """Per-root matrices indexed [session, delivery column] (NaN where absent)."""

    root: str
    col: dict[int, int]
    settle: FloatArray
    settle_at: FloatArray
    prelim: FloatArray
    prelim_at: FloatArray
    oi: FloatArray
    oi_at: FloatArray
    mark: FloatArray
    mark1530: FloatArray
    hi: FloatArray
    lo: FloatArray
    tick: dict[int, float]
    bpp: FloatArray  # bp of yield per point at each session (entry side)
    known1: BoolArray = field(default_factory=lambda: np.zeros((0, 0), dtype=bool))


def _daily_stats(root: str) -> pd.DataFrame:
    path = DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}"
    raw = pd.read_parquet(path)
    raw = raw.loc[raw["symbol"].str.fullmatch(rf"{root}[HMUZ]\d")]
    td = pd.to_datetime(raw["trade_date"].astype(str))
    raw = raw.loc[(td >= pd.Timestamp(DATA_FROM)) & (td < pd.Timestamp(SEAL))].copy()
    raw["session_date"] = pd.to_datetime(raw["trade_date"].astype(str)).dt.date
    guard(raw["session_date"], f"daily_stats {root}")
    raw["delivery"] = [
        decode_delivery(s, d) for s, d in zip(raw["symbol"], raw["session_date"], strict=True)
    ]
    return raw


def _bars_daily(root: str) -> pd.DataFrame:
    """15:00 mark and RTH high/low per session and outright contract from norm 1-minute bars."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    sql = f"""
    WITH b AS (
        SELECT session_date, symbol, instrument_id, ts_event, close, high, low, volume,
            CAST(timezone('America/New_York', ts_event) AS TIME) AS t
        FROM read_parquet('{path}', hive_partitioning = true)
        WHERE year BETWEEN {DATA_FROM.year} AND {SEAL.year - 1}
            AND session_date >= DATE '{DATA_FROM}' AND session_date < DATE '{SEAL}'
            AND regexp_full_match(symbol, '{root}[HMUZ][0-9]')
            AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
    )
    SELECT session_date, symbol, instrument_id,
        arg_max(close, ts_event) FILTER (WHERE t >= TIME '14:00' AND t < TIME '15:00') AS mark,
        arg_max(close, ts_event) FILTER (WHERE t >= TIME '15:00' AND t < TIME '15:30') AS mark1530,
        max(high) FILTER (WHERE t >= TIME '08:20' AND t < TIME '15:00') AS hi,
        min(low) FILTER (WHERE t >= TIME '08:20' AND t < TIME '15:00') AS lo,
        sum(volume) AS vol
    FROM b GROUP BY ALL
    """
    with duckdb.connect() as con:
        out = con.execute(sql).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    guard(out["session_date"], f"ohlcv-1m {root}")
    out["delivery"] = [
        decode_delivery(s, d) for s, d in zip(out["symbol"], out["session_date"], strict=True)
    ]
    # one instrument per (session, delivery): keep the busiest
    return out.sort_values("vol", ascending=False).drop_duplicates(["session_date", "delivery"])


def _ticks(root: str) -> dict[int, float]:
    inst = pd.read_parquet(DATA_DIR / "ref" / "v1" / "instruments.parquet")
    inst = inst.loc[
        inst["root"].eq(root)
        & inst["raw_symbol"].str.fullmatch(rf"{root}[HMUZ]\d")
        & inst["expiration"].lt(pd.Timestamp(SEAL) + pd.DateOffset(months=15))
    ]
    out: dict[int, float] = {}
    for exp, tick in zip(inst["expiration"], inst["min_price_increment"], strict=True):
        if pd.isna(exp) or not np.isfinite(tick):
            continue
        key = exp.year * 100 + exp.month
        out[key] = float(tick)
    return out


def _matrix(frame: pd.DataFrame, value: str, cal: Calendar, col: dict[int, int]) -> FloatArray:
    out = np.full((cal.n, len(col)), np.nan)
    pos = {d: i for i, d in enumerate(cal.days)}
    rows = frame["session_date"].map(pos)
    ok = rows.notna() & frame["delivery"].isin(col.keys())
    sub = frame.loc[ok]
    r = sub["session_date"].map(pos).to_numpy(dtype=np.int64)
    c = sub["delivery"].map(col).to_numpy(dtype=np.int64)
    out[r, c] = sub[value].to_numpy(dtype=float)
    return out


def _ns(series: pd.Series) -> FloatArray:
    ts = pd.to_datetime(series, utc=True)
    v = ts.astype("int64").to_numpy(dtype=float)
    return np.where(ts.isna().to_numpy(), np.nan, v)


def load_root(root: str, cal: Calendar, gsw: pd.DataFrame) -> RootData:
    """All daily inputs of one root on the session calendar."""
    st = _daily_stats(root)
    col = {d: i for i, d in enumerate(cal.deliveries)}
    st = st.assign(
        settle_ns=_ns(st["settle_at"]),
        prelim_ns=_ns(st["prelim_settle_at"]),
        oi_ns=_ns(st["open_interest_at"]),
    )
    st = st.sort_values("settle_ns").drop_duplicates(["session_date", "delivery"], keep="last")
    bars = _bars_daily(root)
    dv01 = futures_dv01_bp_series(root, cal.days, curve=gsw).to_numpy(dtype=float)
    rd = RootData(
        root=root,
        col=col,
        settle=_matrix(st, "settle_px", cal, col),
        settle_at=_matrix(st, "settle_ns", cal, col),
        prelim=_matrix(st, "prelim_settle_px", cal, col),
        prelim_at=_matrix(st, "prelim_ns", cal, col),
        oi=_matrix(st, "open_interest", cal, col),
        oi_at=_matrix(st, "oi_ns", cal, col),
        mark=_matrix(bars, "mark", cal, col),
        mark1530=_matrix(bars, "mark1530", cal, col),
        hi=_matrix(bars, "hi", cal, col),
        lo=_matrix(bars, "lo", cal, col),
        tick=_ticks(root),
        bpp=100.0 / dv01,
    )
    rd.known1 = known_previous(rd.settle, rd.settle_at, rd.prelim, rd.prelim_at, cal.decision_ns)
    return rd


def known_previous(
    settle: FloatArray,
    settle_at: FloatArray,
    prelim: FloatArray,
    prelim_at: FloatArray,
    decision_ns: IntArray,
) -> BoolArray:
    """``out[i, c]``: the settlement of session i-1 was known at session i's 15:00 (ruling 6)."""
    out = np.zeros(settle.shape, dtype=bool)
    if settle.shape[0] < 2:
        return out
    dec = decision_ns[1:, None].astype(float)
    final_ok = settle_at[:-1] <= dec
    pre_ok = (prelim_at[:-1] <= dec) & np.isclose(prelim[:-1], settle[:-1])
    out[1:] = np.isfinite(settle[:-1]) & (final_ok | pre_ok)
    return out


# ---------------------------------------------------------------------------------------------
# Event calendars
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Events:
    """Day sets of the exclusion calendars (ruling 14)."""

    rel0830: frozenset[date]
    rel1000: frozenset[date]
    fomc: frozenset[date]
    fomc_sched: frozenset[date]
    auctions: frozenset[date]

    def fomc_week(self, day: date) -> bool:
        """True when ``day``'s ISO week holds a scheduled FOMC statement."""
        monday = day - timedelta(days=day.weekday())
        return any(monday + timedelta(days=k) in self.fomc_sched for k in range(7))


def jobless_claims_days(start: date, end: date) -> set[date]:
    """Weekly claims release days by rule: Thursdays, Wednesday when Thursday is a holiday."""
    hol = USFederalHolidayCalendar().holidays(start, end + timedelta(days=7), return_name=True)
    moved = {
        d.date()
        for d, name in zip(pd.DatetimeIndex(hol.index), hol, strict=True)
        if d.weekday() == 3
        and name in {"New Year's Day", "July 4th", "Thanksgiving Day", "Christmas Day"}
    }
    out: set[date] = set()
    day = start + timedelta(days=(3 - start.weekday()) % 7)
    while day <= end:
        out.add(day - timedelta(days=1) if day in moved else day)
        day += timedelta(days=7)
    return out


def load_events() -> Events:
    """Read the release, FOMC and auction calendars, sealed at 2025-01-01."""
    cfg = REPO_ROOT / "configs"

    def days(
        path: Path, column: str, keep: Callable[[pd.DataFrame], pd.Series] | None = None
    ) -> set[date]:
        frame = pd.read_csv(path, dtype=str)
        if keep is not None:
            frame = frame.loc[keep(frame)]
        out = {pd.Timestamp(x).date() for x in frame[column]}
        return {d for d in out if d < SEAL}

    bls = days(cfg / "events" / "us_bls_0830_2009_2026.csv", "date")
    claims = jobless_claims_days(date(2009, 1, 1), date(2024, 12, 31))
    r1000 = days(cfg / "events" / "us_1000_rule_releases.csv", "date")
    fomc = days(cfg / "calendars" / "fomc_events.csv", "date")
    fomc_s = days(
        cfg / "calendars" / "fomc_events.csv", "date", lambda f: f["scheduled"].astype(int).eq(1)
    )
    auc = days(
        cfg / "calendars" / "treasury_auctions_notes_bonds.csv",
        "auction_date",
        lambda f: f["floating_rate"].eq("No") & f["security_type"].isin(["Note", "Bond"]),
    )
    for name, s in (("bls", bls), ("1000", r1000), ("fomc", fomc), ("auctions", auc)):
        guard(s, f"calendar {name}")
    return Events(
        rel0830=frozenset(bls | claims),
        rel1000=frozenset(r1000),
        fomc=frozenset(fomc),
        fomc_sched=frozenset(fomc_s),
        auctions=frozenset(auc),
    )


# ---------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------


def order_costs() -> dict[str, float]:
    """desk-v1 order cost in bp at USD 3k DV01 per root (ruling 7; never printed)."""
    extract = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    full = desk_cost.load()
    for r in ROOTS:
        if r in extract and not math.isclose(
            extract[r].order_cost_bp(K_DV01), full[r].order_cost_bp(K_DV01)
        ):
            msg = f"desk-v1 copies disagree for {r}"
            raise ValueError(msg)
    return {r: (extract[r] if r in extract else full[r]).order_cost_bp(K_DV01) for r in ROOTS}


def desk_v2_bp() -> float | None:
    """The desk-v2 flat order cost from the environment, or None (never written)."""
    raw = os.environ.get("UST_DESK_V2_BP")
    if not raw:
        return None
    return float(raw)


def tick_side_bp(tick_px: float, bpp: float, usd_per_point: float) -> float:
    """One tick plus USD 1.25 per contract, one side, bp per USD 3k DV01 (ruling 7)."""
    return tick_px * bpp + FEE_USD_SIDE * bpp / usd_per_point


# ---------------------------------------------------------------------------------------------
# Event engine
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One position: root, delivery held, entry and exit session indices, sign and weight."""

    root: str
    delivery: int
    entry: int
    exit: int
    direction: int
    weight: float = 1.0
    tag: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """Per-event figures (per full unit) and the daily ledgers by window."""

    events: pd.DataFrame
    daily_net: dict[str, pd.Series]
    daily_gross: dict[str, pd.Series]
    daily_tick: dict[str, pd.Series]
    dropped_seal: int
    dropped_price: int
    max_units: float


def window_of(day: date, windows: Mapping[str, tuple[date, date]]) -> str | None:
    """The window holding ``day``, if any."""
    for name, (a, b) in windows.items():
        if a <= day <= b:
            return name
    return None


def make_event(
    cal: Calendar,
    root: str,
    entry: int,
    hold: int,
    direction: int,
    *,
    weight: float = 1.0,
    delivery: int | None = None,
    tag: str = "",
) -> Event:
    """An event in the held contract (or ``delivery``) with the FND-3 exit cap (ruling 4)."""
    dlv = cal.held(entry) if delivery is None else delivery
    exit_ = min(entry + hold, cal.exit_cap(dlv))
    if exit_ <= entry:
        msg = f"empty hold at session {entry} for {root} {dlv}"
        raise ValueError(msg)
    return Event(
        root=root,
        delivery=dlv,
        entry=entry,
        exit=exit_,
        direction=direction,
        weight=weight,
        tag=tag,
    )


def book(
    events: Sequence[Event],
    cal: Calendar,
    data: Mapping[str, RootData],
    costs: Mapping[str, float],
    windows: Mapping[str, tuple[date, date]] = WINDOWS,
    v2: float | None = None,
) -> Booked:
    """Settle-to-settle P&L per event and per session (rulings 5, 7, 8)."""
    n = cal.n
    net = {w: np.zeros(n) for w in windows}
    gross = {w: np.zeros(n) for w in windows}
    tick = {w: np.zeros(n) for w in windows}
    last_exit = dict.fromkeys(windows, -1)
    units = np.zeros(n)
    rows: list[dict[str, Any]] = []
    dropped_seal = dropped_price = 0
    for ev in events:
        if ev.exit >= n:
            dropped_seal += 1
            continue
        w = window_of(cal.days[ev.entry], windows)
        if w is None:
            continue
        rd = data[ev.root]
        c = rd.col[ev.delivery]
        px = rd.settle[ev.entry : ev.exit + 1, c]
        if not np.isfinite(px[0]):
            dropped_price += 1
            continue
        px = pd.Series(px).ffill().to_numpy(dtype=float)
        bpp = float(rd.bpp[ev.entry])
        if not np.isfinite(bpp):
            dropped_price += 1
            continue
        steps = ev.direction * np.diff(px) * bpp
        side = costs[ev.root]
        tick_px = rd.tick.get(ev.delivery, np.nan)
        side_tick = tick_side_bp(tick_px, bpp, USD_PER_POINT[ev.root])
        g = float(steps.sum())
        row: dict[str, Any] = {
            "root": ev.root,
            "delivery": ev.delivery,
            "entry": ev.entry,
            "exit": ev.exit,
            "entry_date": cal.days[ev.entry],
            "window": w,
            "year": cal.days[ev.entry].year,
            "direction": ev.direction,
            "weight": ev.weight,
            "tag": ev.tag,
            "gross": g,
            "rt": 2.0 * side,
            "net": g - 2.0 * side,
            "net_tick": g - 2.0 * side_tick,
            "hold": ev.exit - ev.entry,
        }
        if v2 is not None:
            row["net_v2"] = g - 2.0 * v2
        rows.append(row)
        span = slice(ev.entry + 1, ev.exit + 1)
        gross[w][span] += ev.weight * steps
        net[w][span] += ev.weight * steps
        tick[w][span] += ev.weight * steps
        net[w][ev.entry] -= ev.weight * side
        net[w][ev.exit] -= ev.weight * side
        tick[w][ev.entry] -= ev.weight * side_tick
        tick[w][ev.exit] -= ev.weight * side_tick
        units[span] += ev.weight
        last_exit[w] = max(last_exit[w], ev.exit)
    frame = pd.DataFrame(rows)
    out_net: dict[str, pd.Series] = {}
    out_gross: dict[str, pd.Series] = {}
    out_tick: dict[str, pd.Series] = {}
    for w, (a, b) in windows.items():
        i0 = cal.index_of(a - timedelta(days=1)) + 1
        i1 = max(cal.index_of(b), last_exit[w])
        idx = pd.Index(cal.days[i0 : i1 + 1], name="session_date")
        out_net[w] = pd.Series(net[w][i0 : i1 + 1], index=idx)
        out_gross[w] = pd.Series(gross[w][i0 : i1 + 1], index=idx)
        out_tick[w] = pd.Series(tick[w][i0 : i1 + 1], index=idx)
    return Booked(
        events=frame,
        daily_net=out_net,
        daily_gross=out_gross,
        daily_tick=out_tick,
        dropped_seal=dropped_seal,
        dropped_price=dropped_price,
        max_units=float(units.max()) if n else 0.0,
    )


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def iid_t(x: npt.ArrayLike) -> float:
    """Mean over its iid standard error; NaN under 2 observations or zero spread."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def top_share(values: npt.ArrayLike, k: int = 5) -> float:
    """Summed top-k values over the total (NaN when the total is not positive)."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    total = float(v.sum())
    if total <= 0 or len(v) == 0:
        return math.nan
    return float(np.sort(v)[::-1][:k].sum() / total)


def ex_best(values: npt.ArrayLike, k: int = 5) -> float:
    """Mean after removing the k largest values."""
    v = np.sort(np.asarray(values, dtype=float))
    v = v[np.isfinite(v)]
    rest = v[:-k] if len(v) > k else v[:0]
    return float(rest.mean()) if len(rest) else math.nan


def corr(a: pd.Series, b: pd.Series, min_obs: int = CORR_MIN_OBS) -> float:
    """Pearson correlation on common index labels; NaN under ``min_obs`` or no variance."""
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(j) < min_obs:
        return math.nan
    x, y = j.iloc[:, 0].to_numpy(dtype=float), j.iloc[:, 1].to_numpy(dtype=float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


def fin(x: float) -> float | None:
    """A finite float rounded for JSON, else None."""
    return round(float(x), 6) if x is not None and np.isfinite(x) else None


def window_stats(
    ev: pd.DataFrame,
    daily_net: pd.Series,
    daily_gross: pd.Series,
    daily_tick: pd.Series,
    eom: pd.Series,
    years: float,
) -> dict[str, Any]:
    """Every per-window figure of one arm (rulings 9 and 12)."""
    n = len(ev)
    out: dict[str, Any] = {"events": n, "sessions": len(daily_net)}
    if n:
        out |= {
            "long": int((ev["direction"] > 0).sum()),
            "short": int((ev["direction"] < 0).sum()),
            "gross_bp": fin(ev["gross"].mean()),
            "net_bp": fin(ev["net"].mean()),
            "rt_bp": fin(ev["rt"].mean()),
            "gross_over_rt": fin(ev["gross"].mean() / ev["rt"].mean()),
            "net_sd_bp": fin(ev["net"].std(ddof=1)) if n > 1 else None,
            "event_t": fin(iid_t(ev["net"])),
            "gross_event_t": fin(iid_t(ev["gross"])),
            "tick_stress_net_bp": fin(ev["net_tick"].mean()),
            "hit_rate": fin((ev["net"] > 0).mean()),
            "events_per_year": fin(n / years),
            "mean_hold": fin(ev["hold"].mean()),
            "top5_events_share": fin(top_share(ev["net"] * ev["weight"])),
            "long_net_bp": fin(ev.loc[ev["direction"] > 0, "net"].mean()),
            "short_net_bp": fin(ev.loc[ev["direction"] < 0, "net"].mean()),
        }
        if "net_v2" in ev:
            out["desk_v2_net_bp"] = fin(ev["net_v2"].mean())
        by_year = ev.groupby("year").agg(n=("net", "size"), net=("net", "mean"))
        wsum = (ev["net"] * ev["weight"]).groupby(ev["year"]).sum()
        out["by_year"] = {
            str(y): {"n": int(r.n), "net_bp": fin(r.net), "net_sum_units_bp": fin(wsum[y])}
            for y, r in by_year.iterrows()
        }
    inf = se_floor(daily_net.to_numpy(dtype=float))
    ginf = se_floor(daily_gross.to_numpy(dtype=float))
    tinf = se_floor(daily_tick.to_numpy(dtype=float))
    share, year = year_share(daily_net)
    out |= {
        "daily_mean_bp": fin(inf.mean_bp),
        "daily_floored_t": fin(inf.t),
        "daily_nw21_t": fin(inf.mean_bp / inf.nw21_se_bp) if inf.nw21_se_bp > 0 else None,
        "gross_daily_floored_t": fin(ginf.t),
        "tick_daily_floored_t": fin(tinf.t),
        "daily_sum_bp": fin(float(daily_net.sum())),
        "top5_days_share": fin(top_share(daily_net)),
        "daily_ex_best5_bp": fin(ex_best(daily_net)),
        "max_year_share": fin(share),
        "max_year": year,
        "corr_eom1": fin(corr(daily_net, eom)),
    }
    return out


def sub_period_nets(ev: pd.DataFrame, card: str) -> dict[str, float | None]:
    """Development net per event by sub-period (ruling 10)."""
    out: dict[str, float | None] = {}
    for name, (a, b) in SUBPERIODS.items():
        lo = max(a, NB_DEV_START) if card == "NBTIME-1" and name == "2010-12" else a
        sel = ev.loc[(ev["entry_date"] >= lo) & (ev["entry_date"] <= b), "net"] if len(ev) else []
        out[name] = fin(float(np.mean(sel))) if len(sel) else None
    return out


def holm(p: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    out: dict[str, float] = {}
    run = 0.0
    items = sorted(p.items(), key=lambda kv: kv[1])
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, v * (len(items) - i)))
        out[k] = run
    return out


def two_sided_p(t: float | None) -> float:
    """Two-sided normal p of a t statistic (1 when undefined)."""
    if t is None or not np.isfinite(t):
        return 1.0
    return 2.0 * NormalDist().cdf(-abs(t))


def l0_verdict(
    dev: Mapping[str, Any], subs: Mapping[str, float | None], dev_years: float
) -> dict[str, Any]:
    """The four L0 gates plus the 100-event floor (ruling 10)."""
    n = int(dev.get("events", 0))
    t = dev.get("daily_floored_t")
    mean = dev.get("net_bp")
    sd = dev.get("net_sd_bp")
    ratio = dev.get("gross_over_rt")
    pos = sum(1 for v in subs.values() if v is not None and v > 0)
    n_val = n / dev_years * VAL_YEARS if n else 0.0
    mde = 2.0 * sd / math.sqrt(n_val) if sd is not None and n_val > 0 else math.nan
    gates = {
        "t_ge_2": bool(t is not None and t >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(ratio is not None and ratio >= GROSS_MULTIPLE),
        "mde_le_mean": bool(mean is not None and np.isfinite(mde) and mde <= mean),
    }
    four = all(gates.values())
    return {
        "gates": gates,
        "positive_subperiods": pos,
        "val_mde_bp": fin(mde),
        "four_gates": four,
        "underpowered": n < UNDERPOWERED_N,
        "l0_pass": four and n >= UNDERPOWERED_N,
    }


def admission(stats: Mapping[str, Mapping[str, Any]], pooled_corr: float) -> dict[str, Any]:
    """Book admission checks on development and validation plus recent net > 0 (ruling 11)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    def below(x: Any, lim: float) -> bool:
        return x is not None and x <= lim

    corrs = [dev.get("corr_eom1"), val.get("corr_eom1"), fin(pooled_corr)]
    checks = {
        "dev_mean_gt_0": pos(dev.get("daily_mean_bp")),
        "val_mean_gt_0": pos(val.get("daily_mean_bp")),
        "dev_t_ge_1": bool(
            dev.get("daily_floored_t") is not None and dev["daily_floored_t"] >= ADMIT_T
        ),
        "dev_ex_best5_gt_0": pos(dev.get("daily_ex_best5_bp")),
        "val_ex_best5_gt_0": pos(val.get("daily_ex_best5_bp")),
        "dev_year_share_le_40": below(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": below(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom1_corr_lt_0_3": all(c is None or c < ADMIT_CORR for c in corrs),
        "recent_net_gt_0": pos(rec.get("net_bp")),
    }
    return {
        "checks": checks,
        "pooled_corr_eom1": fin(pooled_corr),
        "book_candidate": all(checks.values()),
    }


# ---------------------------------------------------------------------------------------------
# NBTIME-1: net basis
# ---------------------------------------------------------------------------------------------


def _fedwire_next(days: npt.NDArray[np.datetime64]) -> npt.NDArray[np.datetime64]:
    hol = USFederalHolidayCalendar().holidays("2008-01-01", "2026-12-31")
    cal = np.busdaycalendar(holidays=np.asarray(hol.date, dtype="datetime64[D]"))
    return np.busday_offset(days.astype("datetime64[D]"), 1, roll="forward", busdaycal=cal)


def accrued(
    day: npt.NDArray[np.datetime64], coupon: FloatArray, maturity: npt.NDArray[np.datetime64]
) -> FloatArray:
    """Accrued interest per 100 (act/act, regular semiannual coupons)."""
    prev, nxt, _ = cash.coupon_period(day, maturity)
    frac = (day - prev).astype(float) / (nxt - prev).astype(float)
    return coupon / 2.0 * frac


def carry_terms(
    settle: npt.NDArray[np.datetime64],
    delivery: npt.NDArray[np.datetime64],
    clean: FloatArray,
    coupon: FloatArray,
    maturity: npt.NDArray[np.datetime64],
) -> tuple[FloatArray, FloatArray]:
    """Income to delivery and financed exposure H (points x years of 360) per 100 face.

    Income = accrued at delivery - accrued at settlement + coupons paid in (settle, delivery];
    H = ((clean + accrued) x days - sum of coupon x days from payment to delivery) / 360.
    """
    ai0 = accrued(settle, coupon, maturity)
    ai1 = accrued(delivery, coupon, maturity)
    paid = np.zeros(len(settle))
    paid_days = np.zeros(len(settle))
    _, nxt, _ = cash.coupon_period(settle, maturity)
    for _ in range(4):
        due = (nxt <= delivery) & (nxt <= maturity)
        if not due.any():
            break
        paid += np.where(due, coupon / 2.0, 0.0)
        paid_days += np.where(due, coupon / 2.0 * (delivery - nxt).astype(float), 0.0)
        _, nxt2, _ = cash.coupon_period(nxt, maturity)
        nxt = np.where(due, nxt2, nxt)
    days = (delivery - settle).astype(float)
    income = ai1 - ai0 + paid
    exposure = ((clean + ai0) * days - paid_days) / 360.0
    return income, exposure


def net_basis_32(
    clean: FloatArray,
    fut: FloatArray,
    cf: FloatArray,
    income: FloatArray,
    exposure: FloatArray,
    rate_bp: FloatArray,
) -> tuple[FloatArray, FloatArray]:
    """Implied repo (bp, act/360) and net basis in 32nds."""
    gross = clean - fut * cf
    with np.errstate(divide="ignore", invalid="ignore"):
        irr = 1e4 * (income - gross) / exposure
    carry = income - rate_bp / 1e4 * exposure
    return irr, (gross - carry) * 32.0


def load_funding() -> pd.Series:
    """Overnight fixing in bp by observation date: SOFR from its start, EFFR before (ruling 15)."""
    path = DATA_DIR / "funding" / "nyfed_rates"
    parts = [
        pd.read_parquet(p)
        for p in sorted(path.glob("year=*/*.parquet"))
        if int(p.parent.name[5:]) < SEAL.year
    ]
    if not parts:
        msg = "no NY Fed rate partitions found"
        raise FileNotFoundError(msg)
    r = pd.concat(parts, ignore_index=True)
    r["day"] = pd.to_datetime(r["date"], utc=True).dt.date
    r = r.loc[r["day"] < SEAL]
    guard(r["day"], "nyfed_rates")
    sofr = r.loc[r["rate_type"].eq("SOFR")].set_index("day")["rate_pct"]
    effr = r.loc[r["rate_type"].eq("EFFR")].set_index("day")["rate_pct"]
    start = min(sofr.index)
    out = pd.concat([effr.loc[[d for d in effr.index if d < start]], sofr]).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    return out * 100.0


def build_net_basis(
    root: str, cal: Calendar, rd: RootData, funding: pd.Series, *, aligned: bool = False
) -> pd.DataFrame:
    """CTD net basis (32nds), CTD cusip and availability per (session, delivery) (rulings 15-16).

    ``aligned`` (report only, ruling 23) prices the futures at the last 1-minute close before
    15:30 New York, the clock of the FedInvest END OF DAY price, instead of the settlement.
    """
    fut_px = rd.mark1530 if aligned else rd.settle
    fi = cash.prices(date(2011, 1, 1), SEAL - timedelta(days=1))
    fi = fi.loc[fi["eod_px"].notna() & fi["eod_px"].gt(0)]
    fi = fi.assign(day=pd.to_datetime(fi["date"]).dt.date)
    guard(fi["day"], "fedinvest")
    sec = cash.securities()
    auc = cash.auctions()
    auc = auc.loc[pd.to_datetime(auc["auction_date"]) < pd.Timestamp(SEAL)]
    sec = sec.loc[pd.to_datetime(sec["issue_date"]) < pd.Timestamp(SEAL)]
    pos = {d: i for i, d in enumerate(cal.days)}
    fi = fi.loc[fi["day"].isin(pos.keys())]
    days_all = sorted(set(fi["day"]))
    eod_at = fi.groupby("day")["eod_available_at"].max()
    fund_idx = np.array(funding.index, dtype="datetime64[D]")
    fund_val = funding.to_numpy(dtype=float)
    parts: list[pd.DataFrame] = []
    for dlv in cal.deliveries:
        y, m = divmod(dlv, 100)
        month = date(y, m, 1)
        if month < date(2011, 6, 1) or month > date(2025, 6, 1):
            continue
        basket = basis.deliverable_basket(root, month, sec, auc)
        if basket.empty:
            continue
        last_dlv = basis.last_delivery_date(root, month)
        c = rd.col[dlv]
        # sessions where this contract is one of the two nearest not yet in delivery
        prev_month = (pd.Timestamp(month) - pd.DateOffset(months=6)).date()
        span = [d for d in days_all if prev_month - timedelta(days=45) <= d < month]
        if not span:
            continue
        sub = fi.loc[fi["day"].isin(span) & fi["cusip"].isin(basket["cusip"])]
        sub = sub.merge(
            basket[["cusip", "conversion_factor", "eligible_from", "coupon_pct", "maturity"]],
            on="cusip",
            suffixes=("_fi", ""),
        )
        sub = sub.loc[pd.to_datetime(sub["eligible_from"]).dt.date <= sub["day"]]
        if sub.empty:
            continue
        rows_i = sub["day"].map(pos).to_numpy(dtype=np.int64)
        fut = fut_px[rows_i, c]
        day64 = np.array(sub["day"], dtype="datetime64[D]")
        settle64 = _fedwire_next(day64)
        dlv64 = np.full(len(sub), np.datetime64(last_dlv), dtype="datetime64[D]")
        mat64 = np.array(pd.to_datetime(sub["maturity"]).dt.date, dtype="datetime64[D]")
        coupon = sub["coupon_pct"].to_numpy(dtype=float)
        clean = sub["eod_px"].to_numpy(dtype=float)
        ok = np.isfinite(fut) & (settle64 < dlv64) & (mat64 > dlv64)
        k = np.searchsorted(fund_idx, day64, "right") - 1
        rate = np.where(k >= 0, fund_val[np.clip(k, 0, None)], np.nan)
        income, expo = carry_terms(settle64, dlv64, clean, coupon, mat64)
        irr, nb = net_basis_32(
            clean, fut, sub["conversion_factor"].to_numpy(dtype=float), income, expo, rate
        )
        ok &= np.isfinite(irr) & (expo > 0) & np.isfinite(nb)
        frame = pd.DataFrame(
            {"day": sub["day"].to_numpy(), "cusip": sub["cusip"].to_numpy(), "irr": irr, "nb32": nb}
        ).loc[ok]
        if frame.empty:
            continue
        ctd = frame.sort_values(["irr", "cusip"], ascending=[False, True]).drop_duplicates("day")
        ctd = ctd.assign(
            delivery=dlv,
            n_basket=frame.groupby("day")["cusip"].transform("size").reindex(ctd.index),
        )
        parts.append(ctd)
    out = pd.concat(parts, ignore_index=True)
    out["eod_at"] = out["day"].map(eod_at)
    out["i"] = out["day"].map(pos).astype(np.int64)
    return out.sort_values(["delivery", "i"]).reset_index(drop=True)


def nbtime_signals(
    cal: Calendar, rd: RootData, nb: pd.DataFrame
) -> tuple[dict[int, int], dict[str, int]]:
    """Signal s per entry session (ruling 16) and skip counts."""
    eod_ns = pd.to_datetime(nb["eod_at"], utc=True).astype("int64").to_numpy(dtype=float)
    nb = nb.assign(eod_ns=eod_ns)
    by_dlv = {d: g.reset_index(drop=True) for d, g in nb.groupby("delivery")}
    sig: dict[int, int] = {}
    skips = {"fnd_window": 0, "no_history": 0, "ctd_switch": 0, "flat": 0, "unknown_settle": 0}
    start = cal.index_of(NB_DEV_START - timedelta(days=1)) + 1
    for i in range(start, cal.n):
        if cal.near_fnd(i, 10, 0):
            skips["fnd_window"] += 1
            continue
        dlv = cal.held(i)
        g = by_dlv.get(dlv)
        if g is None:
            skips["no_history"] += 1
            continue
        dec = float(cal.decision_ns[i])
        usable = g.loc[(g["i"] < i) & (g["eod_ns"] <= dec)]
        # the settlement of i-1 must have been known (ruling 6)
        if len(usable) and int(usable["i"].iloc[-1]) == i - 1 and not rd.known1[i, rd.col[dlv]]:
            usable = usable.iloc[:-1]
            skips["unknown_settle"] += 1
        last20 = usable.tail(20)
        if (
            len(last20) < 20
            or int(last20["i"].iloc[-1]) < i - 2
            or int(last20["i"].iloc[0]) < i - 25
        ):
            skips["no_history"] += 1
            continue
        if last20["cusip"].iloc[-1] != last20["cusip"].iloc[-2]:
            skips["ctd_switch"] += 1
            continue
        v = last20["nb32"].to_numpy(dtype=float)
        s = int(np.sign(v[-5:].mean() - v.mean()))
        if s == 0:
            skips["flat"] += 1
            continue
        sig[i] = s
    return sig, skips


def nb_diagnostics(cal: Calendar, nb: pd.DataFrame) -> dict[str, Any]:
    """Aggregate checks of the net basis build (report only)."""
    out: dict[str, Any] = {"rows": len(nb), "median_basket_priced": fin(nb["n_basket"].median())}
    lv = []
    for dlv, g in nb.groupby("delivery"):
        f = cal.fnd_i[int(dlv)]
        for k, name in ((40, "fnd_m40"), (10, "fnd_m10"), (1, "fnd_m1")):
            r = g.loc[g["i"] == f - k, "nb32"]
            if len(r):
                lv.append((name, float(r.iloc[0])))
    df = pd.DataFrame(lv, columns=["at", "nb32"])
    out["median_nb32"] = {k: fin(v.median()) for k, v in df.groupby("at")["nb32"]}
    out["share_nb_negative_below_minus1_32"] = fin(float((nb["nb32"] < -1).mean()))
    sw = nb.groupby("delivery")["cusip"].apply(lambda s: int((s != s.shift()).sum() - 1))
    out["ctd_switches_per_contract_median"] = fin(sw.median())
    return out


# ---------------------------------------------------------------------------------------------
# Card rules
# ---------------------------------------------------------------------------------------------


def nbtime_events(cal: Calendar, sig: Mapping[int, int], root: str, direction: int) -> list[Event]:
    """1/5-unit tranches held 5 sessions (ruling 17); ``direction`` -1 for H1, +1 for S1."""
    return [make_event(cal, root, i, 5, direction * s, weight=0.2) for i, s in sorted(sig.items())]


def quintile_side(hist: FloatArray, x: float, n: int = 12) -> int:
    """+1 above the 80th percentile of the last ``n`` values, -1 below the 20th, else 0."""
    if len(hist) < n or not np.isfinite(x):
        return 0
    hi, lo = np.quantile(hist[-n:], 0.8), np.quantile(hist[-n:], 0.2)
    return 1 if x > hi else (-1 if x < lo else 0)


def rollpres_rolls(cal: Calendar, rd: RootData) -> pd.DataFrame:
    """dSS, quintile side and OI pace per roll (ruling 18)."""
    rows = []
    for dlv in cal.deliveries:
        f = cal.fnd_i[dlv]
        e, s0 = f - 5, f - 15
        if s0 < 1 or e >= cal.n:
            continue
        y, m = divmod(dlv, 100)
        nxt = (y + (m + 3 > 12)) * 100 + ((m + 2) % 12 + 1)
        if nxt not in rd.col:
            continue
        c, cn = rd.col[dlv], rd.col[nxt]
        m0 = rd.mark[s0, c] - rd.mark[s0, cn]
        if not np.isfinite(m0):
            m0 = rd.settle[s0, c] - rd.settle[s0, cn]
        m1 = rd.mark[e, c] - rd.mark[e, cn]
        d_ss = m1 - m0 if np.isfinite(m0) and np.isfinite(m1) else np.nan
        dec = float(cal.decision_ns[e])
        oi_c, oi_n = rd.oi[e - 1, c], rd.oi[e - 1, cn]
        on_time = rd.oi_at[e - 1, c] <= dec and rd.oi_at[e - 1, cn] <= dec
        share = (
            oi_n / (oi_c + oi_n)
            if on_time and np.isfinite(oi_c + oi_n) and oi_c + oi_n > 0
            else np.nan
        )
        rows.append({"delivery": dlv, "next": nxt, "entry": e, "d_ss": d_ss, "pace": share})
    out = pd.DataFrame(rows)
    side, ahead = [], []
    for k in range(len(out)):
        hist = out["d_ss"].iloc[:k].dropna().tail(12).to_numpy(dtype=float)
        side.append(quintile_side(hist, float(out["d_ss"].iloc[k])))
        ph = out["pace"].iloc[:k].dropna().tail(12)
        p = out["pace"].iloc[k]
        ahead.append(bool(len(ph) >= 6 and np.isfinite(p) and p > float(np.median(ph))))
    return out.assign(side=side, pace_ahead=ahead)


def rollpres_events(cal: Calendar, rolls: pd.DataFrame, root: str, sign: int) -> list[Event]:
    """H1: top quintile -> short deferred (sign -1 x side); S1 the opposite (ruling 18)."""
    out = []
    for r in rolls.itertuples():
        if r.side == 0:
            continue
        tag = "ahead" if r.pace_ahead else "behind"
        out.append(
            make_event(
                cal, root, int(r.entry), 10, -sign * int(r.side), delivery=int(r.next), tag=tag
            )
        )
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Window830:
    """Per-session opening-window values of one root (ruling 19)."""

    days: list[date]
    vol: FloatArray
    ret: FloatArray
    p0: FloatArray
    p1: FloatArray
    p15: FloatArray
    spike: FloatArray


def load_window830(root: str, cal: Calendar) -> Window830:
    """Front-panel opening window, 08:30 spike ratio and 15:00 mark per session."""
    panel = DATA_DIR / "panels" / "rates_1m" / "v2" / f"root={root}" / "**" / "*.parquet"
    sql = f"""
    WITH b AS (
        SELECT session_date, instrument_id, ts, open, close, volume,
            timezone('America/New_York', ts) AS ny
        FROM read_parquet('{panel}', hive_partitioning = true)
        WHERE year BETWEEN {DATA_FROM.year} AND {SEAL.year - 1}
            AND session_date >= DATE '{DATA_FROM}' AND session_date < DATE '{SEAL}'
    ), c AS (
        SELECT *, ny - CAST(session_date AS TIMESTAMP) AS off FROM b
    )
    SELECT session_date, count(DISTINCT instrument_id) FILTER (WHERE off < INTERVAL 15 HOUR) AS nid,
        arg_max(close, ts) FILTER (WHERE off < INTERVAL '8 hours 20 minutes') AS p0,
        arg_min(open, ts) FILTER (WHERE off >= INTERVAL '8 hours 20 minutes'
            AND off < INTERVAL '8 hours 50 minutes') AS o820,
        arg_max(close, ts) FILTER (WHERE off >= INTERVAL '8 hours 20 minutes'
            AND off < INTERVAL '8 hours 50 minutes') AS p1,
        sum(volume) FILTER (WHERE off >= INTERVAL '8 hours 20 minutes'
            AND off < INTERVAL '8 hours 50 minutes') AS v,
        sum(volume) FILTER (WHERE off >= INTERVAL '8 hours 30 minutes'
            AND off < INTERVAL '8 hours 31 minutes') AS v830,
        median(volume) FILTER (WHERE off >= INTERVAL '8 hours 20 minutes'
            AND off < INTERVAL '8 hours 30 minutes') AS vpre,
        arg_max(close, ts) FILTER (WHERE off >= INTERVAL 14 HOUR AND off < INTERVAL 15 HOUR) AS p15
    FROM c GROUP BY session_date ORDER BY session_date
    """
    with duckdb.connect() as con:
        df = con.execute(sql).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(df["session_date"], f"rates_1m {root}")
    df = df.set_index("session_date").reindex(cal.days)
    p0 = df["p0"].fillna(df["o820"]).to_numpy(dtype=float)
    p1 = df["p1"].to_numpy(dtype=float)
    multi = df["nid"].fillna(0).to_numpy(dtype=float) > 1
    p1 = np.where(multi, np.nan, p1)
    vol = df["v"].to_numpy(dtype=float)
    vpre = df["vpre"].to_numpy(dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        spike = df["v830"].to_numpy(dtype=float) / vpre
    return Window830(
        days=cal.days,
        vol=vol,
        ret=p1 - p0,
        p0=p0,
        p1=p1,
        p15=df["p15"].to_numpy(dtype=float),
        spike=spike,
    )


def oishock_triggers(
    w: Window830, cal: Calendar, ev: Events
) -> tuple[dict[int, int], dict[str, int], set[int]]:
    """Trigger sessions with direction (ruling 19), skip counts and spike-flagged sessions."""
    vol = pd.Series(w.vol)
    ret = pd.Series(w.ret)
    med20 = vol.shift(1).rolling(20, min_periods=20).median().to_numpy(dtype=float)
    sd60 = ret.shift(1).rolling(60, min_periods=60).std(ddof=1).to_numpy(dtype=float)
    out: dict[int, int] = {}
    spikes: set[int] = set()
    skips = {"excluded_day": 0, "confirm_failed": 0, "raw_triggers": 0}
    for i, day in enumerate(cal.days):
        v, r = w.vol[i], w.ret[i]
        if not (
            np.isfinite(v) and np.isfinite(r) and np.isfinite(med20[i]) and np.isfinite(sd60[i])
        ):
            continue
        if sd60[i] <= 0 or v < 3.0 * med20[i] or abs(r) < 2.0 * sd60[i] or r == 0:
            continue
        skips["raw_triggers"] += 1
        if (
            day in ev.rel0830
            or day in ev.rel1000
            or day in ev.fomc
            or day in ev.auctions
            or not np.isfinite(w.p15[i])
        ):
            skips["excluded_day"] += 1
            continue
        if (w.p15[i] - w.p0[i]) / r < 0.5:
            skips["confirm_failed"] += 1
            continue
        out[i] = int(np.sign(r))
        if np.isfinite(w.spike[i]) and w.spike[i] >= 5.0:
            spikes.add(i)
    return out, skips, spikes


def oiacc_signals(
    cal: Calendar, rd: RootData, ev: Events
) -> tuple[dict[int, int], dict[int, int], dict[str, int]]:
    """H1 and S1 entry sessions -> direction (ruling 20) and skip counts."""
    n = cal.n
    total = np.nansum(np.where(np.isfinite(rd.oi), rd.oi, 0.0), axis=1)
    h1: dict[int, int] = {}
    s1: dict[int, int] = {}
    skips = {"excluded_entry": 0, "oi_unknown": 0, "price_unknown": 0}

    def agg_oi(t: int, known_by: float) -> float:
        on = np.isfinite(rd.oi[t]) & (rd.oi_at[t] <= known_by)
        tot = total[t]
        if tot <= 0:
            return math.nan
        got = float(rd.oi[t][on].sum())
        return got if got >= 0.99 * tot else math.nan

    for e in range(4, n):
        d = e - 1
        if cal.near_fnd(e, 15, 2) or ev.fomc_week(cal.days[e]):
            skips["excluded_entry"] += 1
            continue
        dec = float(cal.decision_ns[e])
        oi = [agg_oi(t, dec) for t in (d - 2, d - 1, d)]
        if not all(np.isfinite(oi)):
            skips["oi_unknown"] += 1
            continue
        doi1, doi0 = oi[2] - oi[1], oi[1] - oi[0]
        dlv = cal.held(e)
        c = rd.col[dlv]
        # S1: sign of the settlement change of d, known at e's 15:00
        if doi1 > 0 and rd.known1[e, c]:
            dp = rd.settle[d, c] - rd.settle[d - 1, c]
            if np.isfinite(dp) and dp != 0:
                s1[e] = int(np.sign(dp))
        hh = rd.hi[d - 2 : d + 1, c]
        ll = rd.lo[d - 2 : d + 1, c]
        if not (np.isfinite(hh).all() and np.isfinite(ll).all()):
            skips["price_unknown"] += 1
            continue
        dh, dl = np.diff(hh), np.diff(ll)
        oi_ok = doi1 > 0 and doi0 > 0 and doi1 - doi0 > 0
        if not oi_ok:
            continue
        if (dh > 0).all() and (dl > 0).all() and dh[1] - dh[0] > 0 and dl[1] - dl[0] > 0:
            h1[e] = 1
        elif (dh < 0).all() and (dl < 0).all() and dh[1] - dh[0] < 0 and dl[1] - dl[0] < 0:
            h1[e] = -1
    return h1, s1, skips


def xrun8_signals(
    cal: Calendar, rd: RootData, *, literal: bool = False
) -> tuple[dict[int, int], dict[str, int]]:
    """Trigger sessions -> trend direction (ruling 21); ``literal`` uses d's settlement."""
    out: dict[int, int] = {}
    skips = {"no_mark": 0, "unknown_settle": 0}
    for i in range(13, cal.n):
        dlv = cal.held(i)
        c = rd.col[dlv]
        s = rd.settle[i - 12 : i, c]
        if not np.isfinite(s).all():
            continue
        today = rd.settle[i, c] if literal else rd.mark[i, c]
        if not np.isfinite(today):
            skips["no_mark"] += 1
            continue
        if not literal and not rd.known1[i, c]:
            skips["unknown_settle"] += 1
            continue
        p = np.append(s, today)  # p[k] = price at session i-12+k
        sma = np.array([p[k - 4 : k + 1].mean() for k in range(4, 13)])  # t = i-8..i
        px = p[4:13]
        above, below = px > sma, px < sma
        if above[:8].all() and below[8]:
            out[i] = 1
        elif below[:8].all() and above[8]:
            out[i] = -1
    return out, skips


def trading_day_of_month(cal: Calendar) -> list[int]:
    """1-based session count within each calendar month (ruling 22)."""
    out, prev, k = [], (0, 0), 0
    for d in cal.days:
        key = (d.year, d.month)
        k = k + 1 if key == prev else 1
        prev = key
        out.append(k)
    return out


def tdm_events(cal: Calendar, root: str, skip_months: frozenset[int] = frozenset()) -> list[Event]:
    """Long from TD9's settlement to TD12's (ruling 22)."""
    tdm = trading_day_of_month(cal)
    out = []
    for i, k in enumerate(tdm):
        if k != 9 or cal.days[i].month in skip_months:
            continue
        j = i + 3
        if j < cal.n and tdm[j] != 12:
            continue  # month shorter than 12 sessions (never in practice)
        out.append(make_event(cal, root, i, 3, 1))
    return out


# ---------------------------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One registered arm: card, candidate id and its events."""

    card: str
    cid: str
    events: list[Event]
    windows: dict[str, tuple[date, date]]


def card_windows(card: str) -> dict[str, tuple[date, date]]:
    """The card's windows (NBTIME-1 development starts 2011-07-01)."""
    if card == "NBTIME-1":
        return {**WINDOWS, "development": (NB_DEV_START, WINDOWS["development"][1])}
    return dict(WINDOWS)


def delayed(events: Sequence[Event], cal: Calendar) -> list[Event]:
    """Each event entered one session later, same scheduled exit length (report only)."""
    out = []
    for e in events:
        if e.entry + 1 >= cal.exit_cap(e.delivery):
            continue
        hold = e.exit - e.entry
        out.append(
            Event(
                root=e.root,
                delivery=e.delivery,
                entry=e.entry + 1,
                exit=min(e.entry + 1 + hold, cal.exit_cap(e.delivery)),
                direction=e.direction,
                weight=e.weight,
                tag=e.tag,
            )
        )
    return out


def summarize(
    arm: Arm,
    cal: Calendar,
    data: Mapping[str, RootData],
    costs: Mapping[str, float],
    eom: Mapping[str, pd.Series],
    v2: float | None,
) -> dict[str, Any]:
    """Book an arm and compute every window's statistics."""
    b = book(arm.events, cal, data, costs, arm.windows, v2)
    stats: dict[str, Any] = {}
    for w, (a, z) in arm.windows.items():
        ev = b.events.loc[b.events["window"] == w] if len(b.events) else b.events
        years = ((z - a).days + 1) / 365.25
        stats[w] = window_stats(
            ev, b.daily_net[w], b.daily_gross[w], b.daily_tick[w], eom[w], years
        )
    dev_ev = b.events.loc[b.events["window"] == "development"] if len(b.events) else b.events
    subs = sub_period_nets(dev_ev, arm.card)
    a, z = arm.windows["development"]
    dev_years = ((z - a).days + 1) / 365.25
    pooled = pd.concat([b.daily_net["development"], b.daily_net["validation"]])
    pooled = pooled[~pooled.index.duplicated(keep="first")]
    eom_pooled = pd.concat([eom["development"], eom["validation"]])
    return {
        "windows": stats,
        "subperiods_dev_net_bp": subs,
        "l0": l0_verdict(stats["development"], subs, dev_years),
        "pooled_corr_eom1": corr(pooled, eom_pooled),
        "dropped_seal": b.dropped_seal,
        "dropped_no_price": b.dropped_price,
        "max_concurrent_units": fin(b.max_units),
        "_booked": b,
    }


def tag_split(b: Booked) -> dict[str, Any]:
    """Net per event by window and tag (report only)."""
    if b.events.empty:
        return {}
    g = b.events.groupby(["window", "tag"])["net"].agg(["size", "mean"])
    return {
        f"{w}|{t}": {"n": int(r["size"]), "net_bp": fin(r["mean"])} for (w, t), r in g.iterrows()
    }


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One JSON row per arm, window and metric (no nulls)."""
    rows: list[dict[str, Any]] = []
    note_base = "L0 batch 37 screen B (Claude); rulings in L0/claude/b37b/REPORT.md"
    metrics = (
        ("events", "events", "count"),
        ("gross_bp_per_event", "gross_bp", "bp"),
        ("net_bp_per_event", "net_bp", "bp"),
        ("round_trip_bp", "rt_bp", "bp"),
        ("gross_over_round_trip", "gross_over_rt", "ratio"),
        ("event_t", "event_t", "t"),
        ("gross_event_t", "gross_event_t", "t"),
        ("daily_net_floored_t", "daily_floored_t", "t"),
        ("gross_daily_floored_t", "gross_daily_floored_t", "t"),
        ("daily_mean_net_bp", "daily_mean_bp", "bp"),
        ("tick_stress_net_bp_per_event", "tick_stress_net_bp", "bp"),
        ("top5_share", "top5_days_share", "ratio"),
        ("top5_events_share", "top5_events_share", "ratio"),
        ("corr_eom1_proxy", "corr_eom1", "corr"),
    )
    for card, arms in results["cards"].items():
        for cid, res in arms["arms"].items():
            for w, st in res["windows"].items():
                n = int(st.get("events", 0))
                for name, key, unit in metrics:
                    v = st.get(key)
                    if v is None or not np.isfinite(v):
                        continue
                    rows.append(_row(cid, w, name, float(v), unit, n, f"{note_base}; {card}"))
            dev_n = int(res["windows"]["development"].get("events", 0))
            hp = arms["holm_dev"].get(cid)
            if hp is not None:
                rows.append(
                    _row(
                        cid, "development", "holm_p", float(hp), "p", dev_n, f"{note_base}; {card}"
                    )
                )
            rows.append(
                _row(
                    cid,
                    "development",
                    "l0_pass",
                    float(res["l0"]["l0_pass"]),
                    "bool",
                    dev_n,
                    f"{note_base}; {card}",
                )
            )
            if "admission" in res:
                adm = res["admission"]
                rows.append(
                    _row(
                        cid,
                        "validation",
                        "book_candidate",
                        float(adm["book_candidate"]),
                        "bool",
                        dev_n,
                        f"{note_base}; {card}",
                    )
                )
                rn = int(res["windows"]["recent"].get("events", 0))
                rows.append(
                    _row(
                        cid,
                        "recent",
                        "recent_net_gt_0",
                        float(adm["checks"]["recent_net_gt_0"]),
                        "bool",
                        rn,
                        f"{note_base}; {card}",
                    )
                )
    return rows


def _row(
    cid: str, sample: str, metric: str, value: float, unit: str, n: int, note: str
) -> dict[str, Any]:
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(value, 6),
        "unit": unit,
        "n_obs": n,
        "cost_id": COST_ID,
        "code": CODE_HASH,
        "status": "ok",
        "note": note,
    }


def clean_json(obj: Any) -> Any:
    """Recursively make values JSON-safe (NaN -> None, numpy scalars -> Python)."""
    if isinstance(obj, Mapping):
        return {str(k): clean_json(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [clean_json(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return fin(float(obj))
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def main() -> int:
    """Run all six cards and write results.json and trials.jsonl."""
    gsw = load_gsw_curve()
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < pd.Timestamp(SEAL, tz="UTC")]
    guard(gsw["date"], "gsw")
    zn = _daily_stats("ZN")
    sessions = sorted(set(zn.loc[zn["settle_px"].notna(), "session_date"]))
    sessions = [d for d in sessions if d >= date(2010, 6, 1)]
    cal = make_calendar(sessions)
    rule_days = [
        d
        for d in (
            date(2010, 6, 1) + timedelta(days=k)
            for k in range((date(2024, 12, 31) - date(2010, 6, 1)).days + 1)
        )
        if roll2.is_business_day(d)
    ]
    cal_check = {
        "data_not_rule": [d.isoformat() for d in sorted(set(cal.days) - set(rule_days))],
        "rule_not_data": [d.isoformat() for d in sorted(set(rule_days) - set(cal.days))],
    }
    data = {r: load_root(r, cal, gsw) for r in ROOTS}
    costs = order_costs()
    v2 = desk_v2_bp()
    events = load_events()
    eom = {w: eom1_mtm(w) for w in WINDOWS}
    for w, s in eom.items():
        guard(s.index, f"eom1 proxy {w}")

    arms: list[Arm] = []
    diags: dict[str, Any] = {"calendar": cal_check}

    # NBTIME-1
    funding = load_funding()
    nb_sig: dict[str, dict[int, int]] = {}
    diags["NBTIME-1"] = {}
    for r in ("ZT", "ZF", "ZN", "ZB"):
        nb = build_net_basis(r, cal, data[r], funding)
        sig, sk = nbtime_signals(cal, data[r], nb)
        nb_sig[r] = sig
        diags["NBTIME-1"][r] = {
            "skips": sk,
            "signals": len(sig),
            "net_basis": nb_diagnostics(cal, nb),
        }
    w_nb = card_windows("NBTIME-1")
    arms += [
        Arm(
            card="NBTIME-1",
            cid="NBTIME-1/H1/zn-short",
            events=nbtime_events(cal, nb_sig["ZN"], "ZN", -1),
            windows=w_nb,
        ),
        Arm(
            card="NBTIME-1",
            cid="NBTIME-1/S1/zn-long",
            events=nbtime_events(cal, nb_sig["ZN"], "ZN", 1),
            windows=w_nb,
        ),
        Arm(
            card="NBTIME-1",
            cid="NBTIME-1/S2/strip",
            events=[
                e for r in ("ZT", "ZF", "ZN", "ZB") for e in nbtime_events(cal, nb_sig[r], r, -1)
            ],
            windows=w_nb,
        ),
    ]

    # ROLLPRES-1
    rp_h1, rp_s1 = [], []
    diags["ROLLPRES-1"] = {}
    for r in ROOTS:
        rolls = rollpres_rolls(cal, data[r])
        diags["ROLLPRES-1"][r] = {
            "rolls_with_dss": int(rolls["d_ss"].notna().sum()),
            "top": int((rolls["side"] > 0).sum()),
            "bottom": int((rolls["side"] < 0).sum()),
        }
        rp_h1 += rollpres_events(cal, rolls, r, 1)
        rp_s1 += rollpres_events(cal, rolls, r, -1)
    w_all = card_windows("ROLLPRES-1")
    arms += [
        Arm(card="ROLLPRES-1", cid="ROLLPRES-1/H1/pool-short", events=rp_h1, windows=w_all),
        Arm(card="ROLLPRES-1", cid="ROLLPRES-1/S1/pool-long", events=rp_s1, windows=w_all),
    ]

    # OISHOCK-1
    trig: dict[str, dict[int, int]] = {}
    spikes: dict[str, set[int]] = {}
    diags["OISHOCK-1"] = {}
    for r in ("ZF", "ZN", "UB"):
        w8 = load_window830(r, cal)
        t, sk, sp = oishock_triggers(w8, cal, events)
        trig[r], spikes[r] = t, sp
        diags["OISHOCK-1"][r] = {"skips": sk, "triggers": len(t), "spike_flagged": len(sp)}

    def oi_ev(r: str, hold: int) -> list[Event]:
        return [
            make_event(cal, r, i, hold, s, tag="spike" if i in spikes[r] else "clean")
            for i, s in sorted(trig[r].items())
        ]

    arms += [
        Arm(card="OISHOCK-1", cid="OISHOCK-1/H1/zn-3d", events=oi_ev("ZN", 3), windows=w_all),
        Arm(card="OISHOCK-1", cid="OISHOCK-1/S1/zn-1d", events=oi_ev("ZN", 1), windows=w_all),
        Arm(card="OISHOCK-1", cid="OISHOCK-1/S2/zn-5d", events=oi_ev("ZN", 5), windows=w_all),
        Arm(
            card="OISHOCK-1",
            cid="OISHOCK-1/S3/pool",
            events=[e for r in ("ZF", "ZN", "UB") for e in oi_ev(r, 3)],
            windows=w_all,
        ),
    ]
    asym = [make_event(cal, "ZN", i, 5 if s > 0 else 1, s) for i, s in sorted(trig["ZN"].items())]

    # OIACC-1
    oa_h1: dict[str, dict[int, int]] = {}
    oa_s1: dict[str, dict[int, int]] = {}
    diags["OIACC-1"] = {}
    for r in ROOTS:
        h, s, sk = oiacc_signals(cal, data[r], events)
        oa_h1[r], oa_s1[r] = h, s
        diags["OIACC-1"][r] = {"skips": sk, "h1_signals": len(h), "s1_signals": len(s)}
    arms += [
        Arm(
            card="OIACC-1",
            cid="OIACC-1/H1/zn-3d",
            events=[make_event(cal, "ZN", e, 3, s) for e, s in sorted(oa_h1["ZN"].items())],
            windows=w_all,
        ),
        Arm(
            card="OIACC-1",
            cid="OIACC-1/S1/zn-simple",
            events=[make_event(cal, "ZN", e, 1, s) for e, s in sorted(oa_s1["ZN"].items())],
            windows=w_all,
        ),
        Arm(
            card="OIACC-1",
            cid="OIACC-1/S2/pool",
            events=[
                make_event(cal, r, e, 3, s) for r in ROOTS for e, s in sorted(oa_h1[r].items())
            ],
            windows=w_all,
        ),
    ]

    # XRUN8-1
    xr: dict[str, dict[int, int]] = {}
    xr_lit: dict[str, dict[int, int]] = {}
    diags["XRUN8-1"] = {}
    for r in ROOTS:
        xr[r], sk = xrun8_signals(cal, data[r])
        xr_lit[r], _ = xrun8_signals(cal, data[r], literal=True)
        diags["XRUN8-1"][r] = {
            "skips": sk,
            "triggers": len(xr[r]),
            "literal_triggers": len(xr_lit[r]),
        }
    arms += [
        Arm(
            card="XRUN8-1",
            cid="XRUN8-1/H1/pool-trend",
            events=[make_event(cal, r, i, 10, s) for r in ROOTS for i, s in sorted(xr[r].items())],
            windows=w_all,
        ),
        Arm(
            card="XRUN8-1",
            cid="XRUN8-1/S1/pool-fade",
            events=[make_event(cal, r, i, 10, -s) for r in ROOTS for i, s in sorted(xr[r].items())],
            windows=w_all,
        ),
        Arm(
            card="XRUN8-1",
            cid="XRUN8-1/S2/zn-trend",
            events=[make_event(cal, "ZN", i, 10, s) for i, s in sorted(xr["ZN"].items())],
            windows=w_all,
        ),
    ]
    xr_literal = [make_event(cal, r, i, 10, s) for r in ROOTS for i, s in sorted(xr_lit[r].items())]

    # TDM10-1
    arms += [
        Arm(card="TDM10-1", cid="TDM10-1/H1/zn", events=tdm_events(cal, "ZN"), windows=w_all),
        Arm(card="TDM10-1", cid="TDM10-1/S1/zb", events=tdm_events(cal, "ZB"), windows=w_all),
        Arm(
            card="TDM10-1",
            cid="TDM10-1/S2/zn-nonrefund",
            events=tdm_events(cal, "ZN", frozenset({2, 5, 8, 11})),
            windows=w_all,
        ),
    ]

    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": CODE_HASH,
        "cost_id": COST_ID,
        "desk_v2_reported": v2 is not None,
        "rulings": list(RULINGS),
        "cards": {},
    }
    for arm in arms:
        res = summarize(arm, cal, data, costs, {w: eom[w] for w in arm.windows}, v2)
        card = results["cards"].setdefault(arm.card, {"arms": {}})
        if arm.cid.split("/")[1] == "H1":
            st = res["windows"]
            res["admission"] = admission(st, res["pooled_corr_eom1"])
            dly = summarize(
                Arm(
                    card=arm.card, cid=arm.cid, events=delayed(arm.events, cal), windows=arm.windows
                ),
                cal,
                data,
                costs,
                {w: eom[w] for w in arm.windows},
                v2,
            )
            res["delay_one_session"] = {
                w: {"events": s["events"], "net_bp": s.get("net_bp")}
                for w, s in dly["windows"].items()
            }
        res["tags"] = tag_split(res["_booked"])
        card["arms"][arm.cid] = res
    for card in results["cards"].values():
        p = {
            cid: two_sided_p(a["windows"]["development"].get("daily_floored_t"))
            for cid, a in card["arms"].items()
        }
        card["holm_dev"] = holm(p)

    # report-only extras
    def quick(evs: list[Event], card: str) -> dict[str, Any]:
        s = summarize(
            Arm(card=card, cid="diag", events=evs, windows=card_windows(card)),
            cal,
            data,
            costs,
            eom,
            v2,
        )
        return {
            w: {k: v.get(k) for k in ("events", "net_bp", "gross_bp", "event_t", "daily_floored_t")}
            for w, v in s["windows"].items()
        }

    # Added after the first run (post hoc, report only): NB with futures on the cash clock.
    aligned: dict[str, list[Event]] = {}
    for r in ("ZT", "ZF", "ZN", "ZB"):
        nb_al = build_net_basis(r, cal, data[r], funding, aligned=True)
        sig_al, _ = nbtime_signals(cal, data[r], nb_al)
        aligned[r] = nbtime_events(cal, sig_al, r, -1)
        same = [i for i in sig_al if i in nb_sig[r]]
        agree = float(np.mean([sig_al[i] == nb_sig[r][i] for i in same])) if same else math.nan
        diags["NBTIME-1"][r]["aligned_signal_agreement"] = fin(agree)
    diags["NBTIME-1"]["posthoc_aligned_clock_h1"] = quick(aligned["ZN"], "NBTIME-1")
    diags["NBTIME-1"]["posthoc_aligned_clock_s2"] = quick(
        [e for r in ("ZT", "ZF", "ZN", "ZB") for e in aligned[r]], "NBTIME-1"
    )
    diags["OISHOCK-1"]["asymmetric_long5_short1"] = quick(asym, "OISHOCK-1")
    diags["XRUN8-1"]["settlement_trigger_h1"] = quick(xr_literal, "XRUN8-1")
    results["diagnostics"] = diags
    results["loaded_through"] = {k: v.isoformat() for k, v in sorted(LOADED.items())}
    if max(LOADED.values()) >= SEAL:
        msg = "seal breached"
        raise RuntimeError(msg)

    (OUT / "results.json").write_text(
        json.dumps(clean_json(results), indent=1, sort_keys=False) + "\n"
    )
    rows = trial_rows(clean_json(results))
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
