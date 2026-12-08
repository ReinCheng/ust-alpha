# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""L0 batch 33 screen B (Claude, second implementation): SQZ-1 and FOMCSTIR-1 (futures lane).

Binding rules: ``research/signals/L0/batch_2026-12-08_b33_twins.md``, the sections Rank 1 and Rank 3
and section 2 of ``research/ideas/gap_scan_2026-12-08/CARDS_round2.md`` and the common rules of
``research/signals/L0/batch_2026-12-08_b31_clocks.md``. The numbered rulings are ``RULINGS`` below
(also written to ``results.json``); they were fixed before any return was computed. Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b33b/run_b33b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no
trade ledger, no cost parameter). SQZ-1 loads nothing dated 2023-01-01 or later (ROLL-2's protected
holdout); FOMCSTIR-1 loads nothing dated 2025-01-01 or later.
"""

import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from ustalpha.book import ledger
from ustalpha.cashrv.cards import se_floor
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen.marks import stir_outright_order_cost_bp, treasury_marks
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import eom1_booked
from ustalpha.studies import roll2

NY: Final = ZoneInfo("America/New_York")
UTC: Final = ZoneInfo("UTC")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
SEAL: Final = date(2025, 1, 1)
SQZ_SEAL: Final = date(2023, 1, 1)  # ROLL-2's declared, unrun holdout starts here
DECISION_K: Final = desk_cost.DECISION_K
USD_UNIT: Final = DECISION_K * 1_000
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SQZ_SAMPLES: Final = ("development", "validation")
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
VAL_YEARS: Final = 4.0
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MDE_Z: Final = 2.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CORR_MIN_OBS: Final = 250

# SQZ-1
SQZ_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_FIRST_FND: Final = date(2016, 2, 29)
FACE_USD: Final[dict[str, float]] = {r: 200_000.0 if r == "ZT" else 100_000.0 for r in SQZ_ROOTS}
Z_LOOKBACK: Final = 12
Z_MIN: Final = 6
Z_ENTRY: Final = 0.5
SIGNAL_OFFSET: Final = -11
ENTRY_OFFSET: Final = -10
EXIT_OFFSET: Final = -2
SOMA_DAYS: Final = 14
FEE_FIRST: Final = -16
FEE_LAST: Final = -12
BASIS_FROM: Final = date(2018, 1, 1)
#: Card basket table (section 6): (type, max original term in years or None, exact original term,
#: min months left, max months left, max is strict).
BASKET: Final[dict[str, tuple[str, float | None, float | None, int, int | None, bool]]] = {
    "ZT": ("note", 5.25, None, 21, 24, False),
    "ZF": ("note", 5.25, None, 50, None, False),
    "ZN": ("note", 10.0, None, 78, 120, False),
    "TN": ("note", None, 10.0, 113, 120, False),
    "ZB": ("bond", None, None, 180, 300, True),
    "UB": ("bond", None, None, 300, None, False),
}

# FOMCSTIR-1
PACK: Final = (5, 8)
STIR_ROOT: Final[dict[str, str]] = {"development": "GE", "validation": "SR3", "recent": "SR3"}
POINTS_TO_BP: Final = 100.0  # GE, SR3, ZQ: one index point = 100 rate bp
ZT_TREND_N: Final = 20
MARK_HOUR: Final = 14

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, date] = {}

RULINGS: Final = (
    "1 Seal: SQZ-1 reads calendar spreads, outrights, settlements and open interest only from "
    "the ROLL-2 extract (FND < 2023, ROLL-2 holdout absent); security master, auctions, SOMA "
    "lending and basis/v1 filtered < 2023-01-01; guard raises. FOMCSTIR-1 reads nothing >= "
    "2025-01-01 (year partitions and dates filtered before load).",
    "2 Windows: SQZ-1 by FND (dev 2010-06-07..2018-12-31, val 2019-2022; recent unread). "
    "FOMCSTIR-1 by statement day T: dev, val, recent 2023-2024.",
    "3 Units: bp of yield (rate bp for STIR) per USD 3k DV01 unit.",
    "4 Costs: SQZ-1 spread-v1 (roll2.spread_v1_bp); stresses legged tick-v1 and one spread tick "
    "per side; desk view desk-v1 four orders at 3k (never a gate). FOMCSTIR-1 tick-v1 per leg "
    "(stir_outright_order_cost_bp), averaged over equal-DV01 legs; stresses tick-1.5 and one "
    "tick per side. FOMC-1 proxy desk-v1 ZN at 3k per order.",
    "5 Daily ledger: daily MTM from the same marks; entry side of the cost on the entry session, "
    "exit side on the exit session; ledger = CBOT business days in the window, flat days included.",
    "6 Statistics: event t (iid), floored daily t (se_floor: max of iid, NW10, NW21), daily NW t, "
    "by year, long/short, top-5 share, stresses; SQZ-1 also the FND series NW t.",
    "7 L0 (development): floored t >= 2; net > 0 in 2 of 3 sub-periods 2010-12/2013-15/2016-18; "
    "gross >= 3x round trip; validation MDE (2 sd / sqrt(N_val), N_val at the dev rate; SQZ-1 on "
    "FND means) <= dev mean net. Four-gate result and the result with the 100-trade floor both "
    "reported.",
    "8 Admission (batch 16 + batch 31): daily mean > 0 dev and val; dev daily NW t >= 1; mean "
    "ex best 5 days > 0 each window; year share <= 40% dev / 60% val; corr with EOM-1 proxy < 0.3 "
    "(max of MTM and booked, dev+val pooled); FOMCSTIR-1 also recent mean > 0. SQZ-1 cannot be a "
    "book candidate (ROLL-2 holdout protected). FOMCSTIR-1 enters only in FOMC-1's place.",
    "9 Secondaries: the card's two per card, Holm on two-sided p of the dev floored t.",
    "10 SQZ-1 rolls, marks, P&L: ROLL-2 definitions 1-8 via ustalpha.studies.roll2; M(s) = spread "
    "C1 mark else settlement spread; data_quality exclude days have no C1 mark; entry FND-10 and "
    "exit FND-2 moved earlier when unmarked; P&L 1e4 dM / (P_f(e) D); convention check of def. 3; "
    "roots ZT ZF ZN TN ZB UB, TN from 2016-02-29.",
    "11 SQZ-1 signal at 15:00 NY on FND-11; front OI with the latest open_interest_at strictly "
    "before; none -> not traded (listed).",
    "12 CTD proxy: shortest-maturity eligible nominal note/bond (no call date, first auction on or "
    "before the signal day), months left from the delivery month's first day: ZT orig <= 5.25y "
    "21-24m; ZF orig <= 5.25y >= 50m; ZN orig <= 10y 78-120m; TN orig 10y 113-120m; ZB bond "
    "180-<300m; UB bond >= 300m; ties -> larger par. From 2018 the basis/v1 survey ctd_cusip of "
    "the front contract (latest row on or before FND-11, available by the signal); else proxy.",
    "13 Par = sum of total_accepted_usd over the CUSIP's auctions on or before the signal day.",
    "14 R = ln(OI x face / par); z vs the root's previous 12 defined R (>= 6, sd ddof 1); "
    "z >= 0.5 long spread, z <= -0.5 short, else flat.",
    "15 FOMC days: no SQZ-1 roll dropped (fixed eight-session hold); rolls whose hold contains a "
    "scheduled statement day reported apart.",
    "16 S1: par minus CTD soma_holdings_usd from the latest SOMA lending row within 14 days ending "
    "on the signal day (available by the signal); none or float <= 0 -> not traded.",
    "17 S2: mean CTD wavg_fee_bp over operations FND-16..FND-12; none -> flat; same z rule.",
    "18 FOMCSTIR-1 events: scheduled meetings; T-2, T+1 CBOT business days; a leg missing at "
    "entry or exit -> meeting excluded and listed.",
    "19 Red pack: forward_position 5-8 on T-2 (strip), fixed; GE dev, SR3 val/recent; equal DV01; "
    "P&L = mean over legs of minus the rate change.",
    "20 Marks: last 1-minute bar starting 14:00-14:59 NY on the session (by instrument id), else "
    "the strip settlement for that trade date.",
    "21 Cost per leg round trip: tick_px on T-2 in rate bp plus USD 2.50 per contract.",
    "22 S1: ZQ of the calendar month after T's month; same clock; cost one ZQ tick plus USD 2.50.",
    "23 S2 (results-informed): H1 only when the 20 one-day ZT 15:00-mark returns ending with T-2 "
    "sum > 0 (treasury_marks, roll-safe).",
    "24 Month-end overlap: one of T-1, T, T+1 is E-2, E-1 or E (E last business day of a month).",
    "25 FOMC-1 proxies: long ZN 3k DV01 15:00 T-2 to 15:00 T+1 (treasury_marks), desk-v1; H1-ZT "
    "the same under ruling 23's filter. Per-meeting correlation, regression slope and intercept "
    "t, daily correlation.",
    "26 EOM-1 proxy: eom1_mtm daily net; correlation with each daily ledger (all, joint-active).",
)


# ---------------------------------------------------------------------------------------------
# Seal and small helpers
# ---------------------------------------------------------------------------------------------


def as_date(x: Any) -> date:
    """A calendar date from a date, datetime or pandas timestamp (tz-aware -> New York date)."""
    if isinstance(x, pd.Timestamp):
        if x.tzinfo is not None:
            return x.tz_convert(NY).date()
        return x.date()
    if isinstance(x, datetime):
        return x.astimezone(NY).date() if x.tzinfo is not None else x.date()
    if isinstance(x, date):
        return x
    return pd.Timestamp(x).date()


def guard(days: Iterable[Any], what: str, seal: date = SEAL) -> None:
    """Raise if any loaded date is on or after ``seal``; record the latest date per input."""
    values = [as_date(d) for d in days if d is not None and not pd.isna(d)]
    if not values:
        return
    last = max(values)
    if last >= seal:
        msg = f"{what}: a row dated {last} is sealed (>= {seal})"
        raise ValueError(msg)
    LOADED[what] = max(LOADED.get(what, last), last)


def ny_ts(day: date, hh: int, mm: int = 0) -> pd.Timestamp:
    """New York wall-clock time on ``day`` as a tz-aware UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hh, mm), tzinfo=NY)).tz_convert(UTC)


def add_months(day: date, months: int) -> date:
    """``day`` moved by whole calendar months (day of month clipped to the month's length)."""
    y, m0 = divmod(day.year * 12 + day.month - 1 + months, 12)
    nxt = date(y + (m0 + 1) // 12, (m0 + 1) % 12 + 1, 1)
    last = (nxt - timedelta(days=1)).day
    return date(y, m0 + 1, min(day.day, last))


def bdays_between(a: date, b: date) -> list[date]:
    """CBOT business days ``a <= d <= b``."""
    out = []
    d = a
    while d <= b:
        if roll2.is_business_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def window_of(day: date) -> str | None:
    """Sample name of ``day``; None outside every window."""
    for name, (a, b) in WINDOWS.items():
        if a <= day <= b:
            return name
    return None


def zscores(values: Sequence[float | None], n: int = Z_LOOKBACK, min_n: int = Z_MIN) -> list[float]:
    """Causal z of each value against the previous ``n`` defined values (needs ``min_n``).

    A None value has no z (NaN) and does not enter later histories.
    """
    out: list[float] = []
    hist: list[float] = []
    for v in values:
        z = math.nan
        if v is not None and math.isfinite(v):
            prev = hist[-n:]
            if len(prev) >= min_n:
                sd = float(np.std(prev, ddof=1))
                if sd > 0:
                    z = (v - float(np.mean(prev))) / sd
            hist.append(float(v))
        out.append(z)
    return out


def side_of(z: float) -> int:
    """Card position: +1 when z >= +0.5, -1 when z <= -0.5, else 0 (NaN -> 0)."""
    if not math.isfinite(z):
        return 0
    if z >= Z_ENTRY:
        return 1
    if z <= -Z_ENTRY:
        return -1
    return 0


def event_t(x: np.ndarray) -> float:
    """Iid t of the mean of a per-event series."""
    if len(x) < 2:
        return math.nan
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x)) / (sd / math.sqrt(len(x))) if sd > 0 else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN -> 1)."""
    if not math.isfinite(t):
        return 1.0
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def top5_share(net: np.ndarray) -> float:
    """Net of the five best events over the total net (NaN when the total is not positive)."""
    tot = float(net.sum())
    if len(net) == 0 or tot <= 0:
        return math.nan
    return float(np.sort(net)[::-1][:5].sum()) / tot


# ---------------------------------------------------------------------------------------------
# Trades and statistics
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Trade:
    """One trade: P&L in bp per USD 3k DV01 unit, daily path booked by session."""

    key: str
    day: date  # the event date that assigns the window (SQZ-1: FND; FOMCSTIR-1: T)
    side: int
    gross: float
    cost: float
    stresses: dict[str, float]
    daily: dict[date, float]  # net per session, sums to gross - cost
    tags: dict[str, Any] = field(default_factory=dict)

    @property
    def net(self) -> float:
        """Gross minus the decision cost."""
        return self.gross - self.cost


def frame(trades: Sequence[Trade]) -> pd.DataFrame:
    """Per-trade table of one variant."""
    rows = [
        {
            "key": t.key,
            "day": t.day,
            "side": t.side,
            "gross": t.gross,
            "cost": t.cost,
            "net": t.net,
            **{f"stress_{k}": t.gross - v for k, v in t.stresses.items()},
            **t.tags,
        }
        for t in trades
    ]
    return pd.DataFrame(rows)


def daily_ledger(trades: Sequence[Trade], days: Sequence[date]) -> pd.Series:
    """Daily net over ``days`` (flat days zero); must reconcile with the trades."""
    s = pd.Series(0.0, index=pd.Index(list(days), name="session_date"))
    for t in trades:
        for d, v in t.daily.items():
            if d not in s.index:
                msg = f"{t.key}: booked day {d} outside the ledger"
                raise ValueError(msg)
            s.loc[d] += v
    tot = sum(t.net for t in trades)
    if abs(float(s.sum()) - tot) > 1e-6:
        msg = "daily ledger does not reconcile with the trades"
        raise ValueError(msg)
    return s


def summarize(trades: Sequence[Trade], days: Sequence[date]) -> dict[str, Any]:
    """Event-level and daily-ledger statistics of one variant in one window."""
    daily = daily_ledger(trades, days)
    out: dict[str, Any] = {"events": len(trades), "ledger_sessions": len(days), "daily": daily}
    if not trades:
        return out
    ev = frame(trades)
    net = ev["net"].to_numpy(dtype=float)
    gross = ev["gross"].to_numpy(dtype=float)
    fl = se_floor(daily.to_numpy(dtype=float))
    out |= {
        "gross_bp_per_event": float(gross.mean()),
        "cost_bp_per_event": float(ev["cost"].mean()),
        "net_bp_per_event": float(net.mean()),
        "net_sd_bp": float(np.std(net, ddof=1)) if len(net) > 1 else math.nan,
        "median_net_bp": float(np.median(net)),
        "hit_rate": float((net > 0).mean()),
        "event_t": event_t(net),
        "gross_event_t": event_t(gross),
        "daily_mean_bp": fl.mean_bp,
        "daily_floored_t": fl.t,
        "daily_nw_t": ledger.nw_t(daily.to_numpy(dtype=float)),
        "top5_share": top5_share(net),
        "net_ex_best5_bp_per_event": float(np.sort(net)[:-5].mean()) if len(net) > 5 else math.nan,
        "total_net_bp": float(net.sum()),
        "usd_per_event_at_3k": float(net.mean()) * USD_UNIT,
        "stress_net_bp_per_event": {
            c.removeprefix("stress_"): float(ev[c].mean())
            for c in ev.columns
            if c.startswith("stress_")
        },
    }
    years: dict[str, Any] = {}
    for y, g in ev.groupby([d.year for d in ev["day"]]):
        years[str(y)] = {
            "events": len(g),
            "net_bp_per_event": float(g["net"].mean()),
            "gross_bp_per_event": float(g["gross"].mean()),
        }
    out["by_year"] = years
    sides: dict[str, Any] = {}
    for label, sel in (("long", ev["side"] > 0), ("short", ev["side"] < 0)):
        g = ev.loc[sel]
        sides[label] = {
            "events": len(g),
            "gross_bp_per_event": float(g["gross"].mean()) if len(g) else math.nan,
            "net_bp_per_event": float(g["net"].mean()) if len(g) else math.nan,
            "event_t": event_t(g["net"].to_numpy(dtype=float)),
        }
    out["long_short"] = sides
    return out


def l0_gates(
    dev: Mapping[str, Any], trades: Sequence[Trade], mde_series: np.ndarray, n_val: float
) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 7)."""
    n = int(dev["events"])
    if n == 0:
        return {"l0_gates_pass": False, "l0_pass": False, "reason": "no development events"}
    signs: dict[str, float] = {}
    for name, (a, b) in SUBPERIODS.items():
        g = [t.net for t in trades if a <= t.day <= b]
        signs[name] = float(np.mean(g)) if g else math.nan
    n_pos = sum(1 for v in signs.values() if math.isfinite(v) and v > 0)
    sd = float(np.std(mde_series, ddof=1)) if len(mde_series) > 1 else math.nan
    mde = MDE_Z * sd / math.sqrt(n_val) if n_val > 0 else math.nan
    rt = float(dev["cost_bp_per_event"])
    checks = {
        "floored_t_ge_2": (dev["daily_floored_t"], dev["daily_floored_t"] >= T_GATE),
        "sign_2_of_3": (n_pos, n_pos >= 2),
        "gross_ge_3x_rt": (
            dev["gross_bp_per_event"] / rt if rt > 0 else math.nan,
            dev["gross_bp_per_event"] >= GROSS_MULTIPLE * rt,
        ),
        "val_mde_le_dev_mean": (mde, mde <= dev["net_bp_per_event"]),
    }
    gates = all(bool(ok) for _, ok in checks.values())
    return {
        "l0_gates_pass": gates,
        "underpowered_lt_100": n < UNDERPOWERED_N,
        "l0_pass": bool(gates and n >= UNDERPOWERED_N),
        "checks": {k: {"value": float(v), "pass": bool(ok)} for k, (v, ok) in checks.items()},
        "subperiod_net_bp_per_event": signs,
        "val_mde_bp": mde,
        "val_mde_n": n_val,
    }


def corr(a: pd.Series, b: pd.Series, min_obs: int = CORR_MIN_OBS) -> float:
    """Pearson correlation on the common index (NaN under ``min_obs``)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def active_corr(a: pd.Series, b: pd.Series) -> tuple[float, int]:
    """Correlation on days both are non-zero, and that count."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    j = j.loc[(j["a"] != 0) & (j["b"] != 0)]
    if len(j) < 10 or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan, len(j)
    return float(j["a"].corr(j["b"])), len(j)


def ex_best5(daily: pd.Series) -> float:
    """Mean daily net without the five best days."""
    v = np.sort(daily.to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def admission(
    res: Mapping[str, Mapping[str, Any]],
    eom_mtm: pd.Series,
    eom_book: pd.Series,
    *,
    recent: bool,
    protected: bool,
) -> dict[str, Any]:
    """Batch-16 book admission on development and validation, plus recent net > 0 (ruling 8)."""
    dn, vn = res["development"]["daily"], res["validation"]["daily"]
    pooled = pd.concat([dn, vn])
    dev_share, _ = ledger.year_share(dn)
    val_share, _ = ledger.year_share(vn)
    dev_t = ledger.nw_t(dn.to_numpy(dtype=float))
    c_mtm = corr(pooled, eom_mtm)
    c_book = corr(pooled, eom_book)
    finite = [c for c in (c_mtm, c_book) if math.isfinite(c)]
    c_max = max(finite) if finite else math.nan
    act, act_n = active_corr(pooled, eom_mtm)
    checks = {
        "dev_mean_net_gt_0": (float(dn.mean()), float(dn.mean()) > 0),
        "val_mean_net_gt_0": (float(vn.mean()), float(vn.mean()) > 0),
        "dev_nw_t_ge_1": (dev_t, dev_t >= ADMIT_T),
        "dev_ex_best5_gt_0": (ex_best5(dn), ex_best5(dn) > 0),
        "val_ex_best5_gt_0": (ex_best5(vn), ex_best5(vn) > 0),
        "dev_year_share_le_40pct": (dev_share, dev_share <= ADMIT_DEV_SHARE),
        "val_year_share_le_60pct": (val_share, val_share <= ADMIT_VAL_SHARE),
        "corr_eom1_lt_0.3": (c_max, c_max < ADMIT_CORR),
    }
    dev_val = all(bool(ok) for _, ok in checks.values())
    out: dict[str, Any] = {
        "book_candidate_dev_val": dev_val,
        "checks": {k: {"value": float(v), "pass": bool(ok)} for k, (v, ok) in checks.items()},
        "corr_eom1_mtm": c_mtm,
        "corr_eom1_booked": c_book,
        "corr_eom1_mtm_joint_active": act,
        "joint_active_days": act_n,
    }
    if recent:
        rmean = float(res["recent"]["daily"].mean())
        out["recent_net_gt_0"] = bool(rmean > 0)
        out["book_candidate"] = bool(dev_val and rmean > 0 and not protected)
    else:
        out["recent_net_gt_0"] = "not read (ROLL-2 holdout protected)"
        out["book_candidate"] = False
    if protected:
        out["book_candidate_note"] = "not admissible until ROLL-2's holdout is resolved"
    return out


# ---------------------------------------------------------------------------------------------
# SQZ-1 inputs (all sealed at 2023-01-01)
# ---------------------------------------------------------------------------------------------


def quality_excluded(root: str) -> frozenset[date]:
    """Days with action ``exclude`` for ``root`` and the 1-minute schema (no C1 mark there)."""
    q = pd.read_csv(REPO_ROOT / "configs" / "data_quality.csv")
    q = q.loc[
        q["action"].eq("exclude")
        & q["root"].isin(["*", root])
        & q["schema"].isin(["*", "ohlcv-1m"])
    ]
    out: set[date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        d = date.fromisoformat(str(a))
        while d <= date.fromisoformat(str(b)):
            out.add(d)
            d += timedelta(days=1)
    return frozenset(out)


def sqz_rolls() -> pd.DataFrame:
    """ROLL-2 roll schedule of the six roots (TN from 2016-02-29), FND < 2023 (guarded)."""
    r = roll2.rolls()
    r = r.loc[r["root"].isin(SQZ_ROOTS)].copy()
    for c in ("fnd", "prev_fnd", "start_session", "end_session", "delivery"):
        r[c] = [as_date(x) for x in r[c]]
    r = r.loc[(r["root"] != "TN") | (r["fnd"] >= TN_FIRST_FND)]
    r = r.loc[r["fnd"] >= WINDOWS["development"][0]]
    guard(r["end_session"], "roll2.rolls", SQZ_SEAL)
    return r.sort_values(["root", "fnd"], ignore_index=True)


@dataclass(slots=True, kw_only=True)
class RootTape:
    """C1 marks and settlements of one root's instruments keyed by (instrument id, session)."""

    c1: dict[tuple[int, date], float]
    settle: dict[tuple[int, date], float]
    oi: pd.DataFrame  # instrument_id, open_interest, open_interest_at


def root_tape(root: str) -> RootTape:
    """Read one root from the ROLL-2 extract (guarded at 2023-01-01)."""
    bars = roll2.bars_1m(root)
    bars = bars.assign(session_date=[as_date(x) for x in bars["session_date"]])
    guard(bars["session_date"], "roll2.bars_1m", SQZ_SEAL)
    marks = roll2.c1_marks(bars)
    excl = quality_excluded(root)
    marks = marks.loc[[d not in excl for d in marks["session_date"]]]
    c1 = {
        (int(i), as_date(d)): float(m)
        for i, d, m in zip(
            marks["instrument_id"], marks["session_date"], marks["mark"], strict=True
        )
    }
    st = roll2.settlements(root)
    st = st.assign(trade_date=[as_date(x) for x in st["trade_date"]])
    guard(st["trade_date"], "roll2.settlements", SQZ_SEAL)
    s = st.dropna(subset=["settle_px"]).drop_duplicates(["instrument_id", "trade_date"])
    settle = {
        (int(i), d): float(p)
        for i, d, p in zip(s["instrument_id"], s["trade_date"], s["settle_px"], strict=True)
    }
    oi = st.dropna(subset=["open_interest", "open_interest_at"])[
        ["instrument_id", "open_interest", "open_interest_at"]
    ].drop_duplicates()
    return RootTape(c1=c1, settle=settle, oi=oi)


def spread_mark(tape: RootTape, roll: Mapping[str, Any], day: date) -> tuple[float, str] | None:
    """M(day): the listed spread's C1 mark, else the settlement spread (ruling 10)."""
    m = tape.c1.get((int(roll["spread_id"]), day))
    if m is not None:
        return m, "c1"
    f = tape.settle.get((int(roll["front_id"]), day))
    n = tape.settle.get((int(roll["next_id"]), day))
    if f is not None and n is not None:
        return f - n, "settle"
    return None


def front_open_interest(tape: RootTape, front_id: int, signal: pd.Timestamp) -> float | None:
    """Front OI with the latest publication strictly before the signal."""
    o = tape.oi.loc[(tape.oi["instrument_id"] == front_id) & (tape.oi["open_interest_at"] < signal)]
    if o.empty:
        return None
    return float(o.sort_values("open_interest_at")["open_interest"].iloc[-1])


@dataclass(slots=True, kw_only=True)
class CashRef:
    """Security master, cumulative par by auction, survey CTDs and SOMA lending rows (< 2023)."""

    securities: pd.DataFrame
    auctions: pd.DataFrame
    basis: pd.DataFrame
    soma: pd.DataFrame


def cash_ref() -> CashRef:
    """Read and seal the cash inputs of SQZ-1 (all rows dated before 2023-01-01)."""
    base = DATA_DIR / "cash" / "securities"
    s = pd.read_parquet(base / "securities.parquet")
    s = s.loc[s["security_type"].isin(["note", "bond"]) & s["call_date"].isna()]
    s = s.loc[s["first_auction_date"] < pd.Timestamp(SQZ_SEAL)].copy()
    guard(s["first_auction_date"], "securities.first_auction_date", SQZ_SEAL)
    s["maturity_d"] = [as_date(x) for x in s["maturity"]]
    s["first_auction_d"] = [as_date(x) for x in s["first_auction_date"]]
    a = pd.read_parquet(
        base / "auctions.parquet", columns=["cusip", "auction_date", "total_accepted_usd"]
    )
    a = (
        a.loc[a["auction_date"] < pd.Timestamp(SQZ_SEAL)]
        .dropna(subset=["total_accepted_usd"])
        .copy()
    )
    guard(a["auction_date"], "auctions", SQZ_SEAL)
    a["auction_d"] = [as_date(x) for x in a["auction_date"]]
    bset = ds.dataset(DATA_DIR / "derived" / "basis" / "v1", format="parquet", partitioning="hive")
    b = bset.to_table(
        filter=(ds.field("year") >= BASIS_FROM.year)
        & (ds.field("year") < SQZ_SEAL.year)
        & (ds.field("snapshot") == "survey"),
        columns=["root", "session_date", "symbol", "ctd_cusip", "available_at"],
    ).to_pandas()
    b = b.dropna(subset=["ctd_cusip"]).drop_duplicates(["root", "session_date", "symbol"])
    b["session_d"] = [as_date(x) for x in b["session_date"]]
    b = b.loc[[d < SQZ_SEAL for d in b["session_d"]]]
    guard(b["session_d"], "basis.v1.survey", SQZ_SEAL)
    lset = ds.dataset(
        DATA_DIR / "funding" / "nyfed_seclending" / "details", format="parquet", partitioning="hive"
    )
    lend = lset.to_table(
        filter=(ds.field("year") >= 2009) & (ds.field("year") < SQZ_SEAL.year),
        columns=["cusip", "operation_date", "soma_holdings_usd", "wavg_fee_bp", "available_at"],
    ).to_pandas()
    lend["op_d"] = [as_date(x) for x in lend["operation_date"]]
    lend = lend.loc[[d < SQZ_SEAL for d in lend["op_d"]]]
    lend = lend.loc[lend["available_at"] < ny_ts(SQZ_SEAL, 0)]
    guard(lend["op_d"], "nyfed_seclending.details", SQZ_SEAL)
    guard(lend["available_at"], "nyfed_seclending.available_at", SQZ_SEAL)
    return CashRef(securities=s, auctions=a, basis=b, soma=lend)


def outstanding(ref: CashRef, cusip: str, day: date) -> float:
    """Sum of accepted par of the CUSIP's auctions on or before ``day`` (ruling 13)."""
    a = ref.auctions.loc[(ref.auctions["cusip"] == cusip) & (ref.auctions["auction_d"] <= day)]
    return float(a["total_accepted_usd"].sum())


def proxy_ctd(ref: CashRef, root: str, delivery: date, signal_day: date) -> str | None:
    """Shortest-maturity eligible issue under the card's basket table (ruling 12)."""
    kind, max_term, exact_term, lo, hi, strict = BASKET[root]
    s = ref.securities
    s = s.loc[(s["security_type"] == kind) & (s["first_auction_d"] <= signal_day)]
    if max_term is not None:
        s = s.loc[s["term_years"] <= max_term + 1e-9]
    if exact_term is not None:
        s = s.loc[(s["term_years"] - exact_term).abs() < 1e-9]
    s = s.loc[s["maturity_d"] >= add_months(delivery, lo)]
    if hi is not None:
        top = add_months(delivery, hi)
        s = s.loc[s["maturity_d"] < top] if strict else s.loc[s["maturity_d"] <= top]
    if s.empty:
        return None
    s = s.loc[s["maturity_d"] == s["maturity_d"].min()]
    s = s.assign(par=[outstanding(ref, c, signal_day) for c in s["cusip"]])
    s = s.sort_values(["maturity_d", "par"], ascending=[True, False])
    return str(s["cusip"].iloc[0])


def survey_ctd(
    ref: CashRef, root: str, symbol: str, signal_day: date, signal: pd.Timestamp
) -> str | None:
    """basis/v1 survey CTD of ``symbol`` on or before the signal day, available by the signal."""
    b = ref.basis
    b = b.loc[
        (b["root"] == root)
        & (b["symbol"] == symbol)
        & (b["session_d"] <= signal_day)
        & (b["session_d"] >= signal_day - timedelta(days=7))
        & (b["available_at"] <= signal)
    ]
    if b.empty:
        return None
    return str(b.sort_values("session_d")["ctd_cusip"].iloc[-1])


def soma_holdings(ref: CashRef, cusip: str, signal_day: date, signal: pd.Timestamp) -> float | None:
    """SOMA holdings of the CUSIP from its latest lending row within 14 days (ruling 16)."""
    lend = ref.soma
    r = lend.loc[
        (lend["cusip"] == cusip)
        & (lend["op_d"] <= signal_day)
        & (lend["op_d"] >= signal_day - timedelta(days=SOMA_DAYS))
        & (lend["available_at"] <= signal)
    ].dropna(subset=["soma_holdings_usd"])
    if r.empty:
        return None
    return float(r.sort_values(["op_d", "available_at"])["soma_holdings_usd"].iloc[-1])


def soma_fee(ref: CashRef, cusip: str, fnd: date) -> float | None:
    """Mean lending fee of the CUSIP over operations FND-16..FND-12 (ruling 17)."""
    lo, hi = roll2.add_business_days(fnd, FEE_FIRST), roll2.add_business_days(fnd, FEE_LAST)
    lend = ref.soma
    r = lend.loc[(lend["cusip"] == cusip) & (lend["op_d"] >= lo) & (lend["op_d"] <= hi)]
    r = r.dropna(subset=["wavg_fee_bp"])
    if r.empty:
        return None
    return float(r["wavg_fee_bp"].mean())


# ---------------------------------------------------------------------------------------------
# SQZ-1 run
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class RollOutcome:
    """Long-spread outcome of one root-roll (one unit), before the sign of the card."""

    root: str
    fnd: date
    entry: date
    exit: date
    long_gross: float
    cost: float
    stresses: dict[str, float]
    long_path: dict[date, float]  # gross long-spread P&L by session in (entry, exit]
    levels: tuple[str, str]
    fomc_in_hold: bool


def roll_outcome(
    tape: RootTape,
    roll: Mapping[str, Any],
    desk: Mapping[str, desk_cost.DeskCost],
    fomc: frozenset[date],
) -> RollOutcome | str:
    """Marks, P&L path and costs of one root-roll; a string names why it is dropped."""
    root, fnd = str(roll["root"]), roll["fnd"]
    e = roll2.add_business_days(fnd, ENTRY_OFFSET)
    lo = roll["prev_fnd"]
    me = spread_mark(tape, roll, e)
    while me is None and e > lo:
        e = roll2.add_business_days(e, -1)
        me = spread_mark(tape, roll, e)
    if me is None:
        return "no entry mark"
    x = roll2.add_business_days(fnd, EXIT_OFFSET)
    mx = spread_mark(tape, roll, x)
    while mx is None and x > e:
        x = roll2.add_business_days(x, -1)
        mx = spread_mark(tape, roll, x) if x > e else None
    if mx is None or x <= e:
        return "no exit mark after entry"
    pf = tape.c1.get((int(roll["front_id"]), e)) or tape.settle.get((int(roll["front_id"]), e))
    if pf is None:
        return "no front price at entry"
    scale = 1e4 / (pf * roll2.DURATION[root])
    path: dict[date, float] = {}
    prev = me[0]
    for d in bdays_between(roll2.add_business_days(e, 1), x):
        m = spread_mark(tape, roll, d)
        if m is None:
            continue
        path[d] = (m[0] - prev) * scale
        prev = m[0]
    gross = (mx[0] - me[0]) * scale
    if abs(sum(path.values()) - gross) > 1e-9:
        msg = f"{root} {fnd}: path does not sum to the trade"
        raise ValueError(msg)
    cost = float(roll2.spread_v1_bp(roll["spread_tick"], pf, root))
    stresses = {
        "tick_v1_legged": float(
            roll2.tick_v1_legs_bp(roll["front_tick"], roll["next_tick"], pf, root)
        ),
        "spread_tick_per_side": float(roll2.spread_v1_bp(2 * roll["spread_tick"], pf, root)),
        "desk_v1_4_orders": 4 * desk[root].order_cost_bp(DECISION_K),
    }
    hold = set(bdays_between(roll2.add_business_days(e, 1), x))
    return RollOutcome(
        root=root,
        fnd=fnd,
        entry=e,
        exit=x,
        long_gross=gross,
        cost=cost,
        stresses=stresses,
        long_path=path,
        levels=(me[1], mx[1]),
        fomc_in_hold=bool(hold & fomc),
    )


def to_trade(o: RollOutcome, side: int, variant: str) -> Trade:
    """Signed trade of one root-roll with the cost split between entry and exit sessions."""
    daily = {d: side * v for d, v in o.long_path.items()}
    daily[o.entry] = daily.get(o.entry, 0.0) - o.cost / 2
    daily[o.exit] = daily.get(o.exit, 0.0) - o.cost / 2
    return Trade(
        key=f"{variant}:{o.root}:{o.fnd}",
        day=o.fnd,
        side=side,
        gross=side * o.long_gross,
        cost=o.cost,
        stresses=dict(o.stresses),
        daily=daily,
        tags={"root": o.root, "fomc_in_hold": o.fomc_in_hold},
    )


def unconditional_diag(outs: Sequence[RollOutcome]) -> dict[str, Any]:
    """Every root-roll unconditionally: mean long-spread gross, and ROLL-2's short-all net.

    A reproduction check of the marks and units against ROLL-2 (short ZN, ZB, UB from FND-10 to
    FND-2 at spread-v1), never a variant of SQZ-1.
    """
    out: dict[str, Any] = {}
    for s in SQZ_SAMPLES:
        a, b = WINDOWS[s]
        w = [o for o in outs if a <= o.fnd <= b]
        core = [o for o in w if o.root in roll2.PRIMARY_ROOTS]
        out[s] = {
            "root_rolls": len(w),
            "long_spread_gross_bp_all_roots": float(np.mean([o.long_gross for o in w]))
            if w
            else math.nan,
            "roll2_short_net_bp_zn_zb_ub": float(np.mean([-o.long_gross - o.cost for o in core]))
            if core
            else math.nan,
            "roll2_contract_rolls": len(core),
        }
    return out


def fomc_days(scheduled_only: bool = True) -> frozenset[date]:
    """FOMC statement days (scheduled by default) before the 2025 seal."""
    f = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    if scheduled_only:
        f = f.loc[f["scheduled"].astype(int) == 1]
    return frozenset(d for d in (date.fromisoformat(str(x)) for x in f["date"]) if d < SEAL)


def run_sqz(eom_mtm: pd.Series, eom_book: pd.Series) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """SQZ-1: H1, S1 and S2 on development and validation (ROLL-2 holdout unread)."""
    rolls = sqz_rolls()
    ref = cash_ref()
    desk = desk_cost.load(roll2.study_dir() / "desk_cost.toml")
    fomc = fomc_days()
    info: dict[str, Any] = {"dropped": {}, "coverage": {}}
    conv: list[float] = []
    variants: dict[str, list[Trade]] = {"H1": [], "S1": [], "S2": []}
    agree = {"both": 0, "same": 0}
    level_counts: dict[str, int] = {}
    uncond: list[RollOutcome] = []
    for root in SQZ_ROOTS:
        tape = root_tape(root)
        rr = rolls.loc[rolls["root"] == root].to_dict("records")
        recs: list[dict[str, Any]] = []
        for roll in rr:
            fnd = roll["fnd"]
            sday = roll2.add_business_days(fnd, SIGNAL_OFFSET)
            signal = ny_ts(sday, 15)
            rec: dict[str, Any] = {"roll": roll, "r": None, "r_float": None, "fee": None}
            oi = front_open_interest(tape, int(roll["front_id"]), signal)
            px = proxy_ctd(ref, root, roll["delivery"], sday)
            sv = (
                survey_ctd(ref, root, str(roll["front_symbol"]), sday, signal)
                if sday >= BASIS_FROM
                else None
            )
            if sv is not None and px is not None:
                agree["both"] += 1
                agree["same"] += int(sv == px)
            ctd = sv if sv is not None else px
            rec["ctd_source"] = "survey" if sv is not None else ("proxy" if px else "none")
            if ctd is not None:
                par = outstanding(ref, ctd, sday)
                if oi is not None and oi > 0 and par > 0:
                    rec["r"] = math.log(oi * FACE_USD[root] / par)
                    soma = soma_holdings(ref, ctd, sday, signal)
                    if soma is not None and par - soma > 0:
                        rec["r_float"] = math.log(oi * FACE_USD[root] / (par - soma))
                rec["fee"] = soma_fee(ref, ctd, fnd)
            if oi is None:
                info["dropped"][f"{root}:{fnd}"] = "no front open interest before the signal"
            recs.append(rec)
        zs = {
            "H1": zscores([r["r"] for r in recs]),
            "S1": zscores([r["r_float"] for r in recs]),
            "S2": zscores([r["fee"] for r in recs]),
        }
        cov = {
            "rolls": len(recs),
            "r_defined": sum(r["r"] is not None for r in recs),
            "r_float_defined": sum(r["r_float"] is not None for r in recs),
            "fee_defined": sum(r["fee"] is not None for r in recs),
            "ctd_source": {
                k: sum(r["ctd_source"] == k for r in recs) for k in ("survey", "proxy", "none")
            },
        }
        info["coverage"][root] = cov
        for i, rec in enumerate(recs):
            roll = rec["roll"]
            sides = {k: side_of(z[i]) for k, z in zs.items()}
            o = roll_outcome(tape, roll, desk, fomc)
            if isinstance(o, str):
                info["dropped"][f"{root}:{roll['fnd']}"] = o
                continue
            uncond.append(o)
            if not any(sides.values()):
                continue
            for lv in o.levels:
                level_counts[lv] = level_counts.get(lv, 0) + 1
            for k, sd in sides.items():
                if sd != 0:
                    variants[k].append(to_trade(o, sd, k))
        # ROLL-2 definition 3: listed C1 minus settlement spread on development sessions
        for roll in rr:
            if roll["fnd"] > WINDOWS["development"][1]:
                continue
            for d in bdays_between(roll2.add_business_days(roll["fnd"], -15), roll["fnd"]):
                m = tape.c1.get((int(roll["spread_id"]), d))
                f = tape.settle.get((int(roll["front_id"]), d))
                n = tape.settle.get((int(roll["next_id"]), d))
                if m is not None and f is not None and n is not None:
                    conv.append((m - (f - n)) / float(roll["front_tick"]))
    info["price_convention_median_ticks"] = float(np.median(conv)) if conv else math.nan
    info["price_convention_ok"] = bool(conv and abs(float(np.median(conv))) <= 1.0)
    info["mark_levels_entry_exit"] = level_counts
    info["survey_vs_proxy_ctd"] = agree
    info["unconditional_diagnostic"] = unconditional_diag(uncond)
    out: dict[str, Any] = {"info": info, "variants": {}}
    rows: list[dict[str, Any]] = []
    pv: dict[str, float] = {}
    for k, trades in variants.items():
        per = {
            s: [t for t in trades if WINDOWS[s][0] <= t.day <= WINDOWS[s][1]] for s in SQZ_SAMPLES
        }
        res: dict[str, Any] = {}
        for s in SQZ_SAMPLES:
            days = bdays_between(*WINDOWS[s])
            st = summarize(per[s], days)
            fr = frame(per[s]) if per[s] else pd.DataFrame()
            if len(fr):
                by_fnd = fr.groupby("day")["net"].mean()
                st["roll_dates"] = len(by_fnd)
                st["fnd_series_nw_t"] = ledger.nw_t(by_fnd.to_numpy(dtype=float))
                st["fnd_series_mean_bp"] = float(by_fnd.mean())
                st["by_root"] = {
                    r: {
                        "events": len(g),
                        "net_bp_per_event": float(g["net"].mean()),
                        "gross_bp_per_event": float(g["gross"].mean()),
                    }
                    for r, g in fr.groupby("root")
                }
                st["fomc_in_hold"] = {
                    str(f): {"events": len(g), "net_bp_per_event": float(g["net"].mean())}
                    for f, g in fr.groupby("fomc_in_hold")
                }
            res[s] = st
        dev_tr = per["development"]
        dev_fr = frame(dev_tr) if dev_tr else pd.DataFrame()
        fnd_means = (
            dev_fr.groupby("day")["net"].mean().to_numpy(dtype=float)
            if len(dev_fr)
            else np.array([])
        )
        n_val = (
            len({t.day for t in dev_tr})
            / (((WINDOWS["development"][1] - WINDOWS["development"][0]).days + 1) / 365.25)
            * VAL_YEARS
        )
        gates = (
            l0_gates(res["development"], dev_tr, fnd_means, n_val) if dev_tr else {"l0_pass": False}
        )
        if dev_tr:
            ev_mde = (
                MDE_Z
                * res["development"]["net_sd_bp"]
                / math.sqrt(
                    len(dev_tr)
                    / (((WINDOWS["development"][1] - WINDOWS["development"][0]).days + 1) / 365.25)
                    * VAL_YEARS
                )
            )
            gates["val_mde_per_event_bp"] = ev_mde
        adm = admission(res, eom_mtm, eom_book, recent=False, protected=True) if dev_tr else {}
        out["variants"][k] = {"windows": res, "l0": gates, "admission": adm}
        if k != "H1":
            pv[k] = p_two(res["development"].get("daily_floored_t", math.nan))
        rows += trial_rows("SQZ-1", k, "spread-v1", res, gates, adm)
    out["holm_dev_floored_t"] = holm(pv)
    return out, rows


# ---------------------------------------------------------------------------------------------
# FOMCSTIR-1 inputs (sealed at 2025-01-01)
# ---------------------------------------------------------------------------------------------


def read_strip(root: str, start: date, end_excl: date) -> pd.DataFrame:
    """Strip rows of ``root`` with trade dates in ``[start, end_excl)`` (end before the seal)."""
    if end_excl > SEAL:
        msg = f"strip read past the seal: {end_excl}"
        raise ValueError(msg)
    s = read_stir_strip(root, start, end_excl)
    s = s.assign(
        trade_d=[as_date(x) for x in s["trade_date"]],
        month_d=[None if pd.isna(x) else as_date(x) for x in s["contract_month"]],
    )
    s = s.loc[[d < end_excl for d in s["trade_d"]]]
    guard(s["trade_d"], f"stir_strip.{root}")
    return s


def read_bars_1m(root: str, keys: Iterable[tuple[int, date]]) -> pd.DataFrame:
    """1-minute bars of the given (instrument id, session) pairs starting 14:00-14:59 New York."""
    keys = sorted(set(keys))
    if not keys:
        return pd.DataFrame(columns=["instrument_id", "session_date", "ts_event", "close"])
    parts = []
    for y in sorted({d.year for _, d in keys}):
        if y >= SEAL.year:
            msg = f"bars read past the seal: {y}"
            raise ValueError(msg)
        ids = sorted({i for i, d in keys if d.year == y})
        days = sorted({d for _, d in keys if d.year == y})
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / f"year={y}"
        t = ds.dataset(path, format="parquet").to_table(
            filter=ds.field("instrument_id").isin(ids)
            & ds.field("session_date").isin(days)
            & (ds.field("volume") > 0),
            columns=["instrument_id", "session_date", "ts_event", "close"],
        )
        parts.append(t.to_pandas())
    b = pd.concat(parts, ignore_index=True)
    b = b.assign(session_date=[as_date(x) for x in b["session_date"]])
    guard(b["session_date"], f"ohlcv-1m.{root}")
    local = b["ts_event"].dt.tz_convert(NY)
    return b.loc[
        (local.dt.hour == MARK_HOUR) & ([as_date(x) for x in b["ts_event"]] == b["session_date"])
    ]


def mark_table(
    bars: pd.DataFrame, strip: pd.DataFrame
) -> tuple[dict[tuple[int, date], float], dict[tuple[int, date], float]]:
    """Last 14:xx bar close per (instrument, session) and settlement per (instrument, date)."""
    last = bars.sort_values("ts_event").groupby(["instrument_id", "session_date"]).tail(1)
    c1 = {
        (int(i), d): float(c)
        for i, d, c in zip(last["instrument_id"], last["session_date"], last["close"], strict=True)
    }
    st = strip.dropna(subset=["settle_px"])
    settle = {
        (int(i), d): float(p)
        for i, d, p in zip(st["instrument_id"], st["trade_d"], st["settle_px"], strict=True)
    }
    return c1, settle


def contract_mark(
    c1: Mapping[tuple[int, date], float],
    settle: Mapping[tuple[int, date], float],
    iid: int,
    day: date,
) -> tuple[float, str] | None:
    """Ruling 20: the 14:xx bar close, else the settlement, else None."""
    v = c1.get((iid, day))
    if v is not None:
        return v, "c1"
    v = settle.get((iid, day))
    if v is not None:
        return v, "settle"
    return None


@dataclass(slots=True, kw_only=True)
class Meeting:
    """One scheduled meeting and its sessions."""

    t: date
    sample: str
    t_m2: date
    t_m1: date
    t_p1: date
    month_end_overlap: bool


def meetings() -> list[Meeting]:
    """Scheduled meetings with T inside a window (ruling 18) and their month-end flag."""
    out = []
    for t in sorted(fomc_days()):
        s = window_of(t)
        if s is None:
            continue
        if not roll2.is_business_day(t):
            msg = f"statement day {t} is not a CBOT business day"
            raise ValueError(msg)
        m2, m1, p1 = (roll2.add_business_days(t, k) for k in (-2, -1, 1))
        held = {m1, t, p1}
        ends: set[date] = set()
        for d in held:
            e = roll2.last_business_day(d.year, d.month)
            ends |= {e, roll2.add_business_days(e, -1), roll2.add_business_days(e, -2)}
        out.append(
            Meeting(t=t, sample=s, t_m2=m2, t_m1=m1, t_p1=p1, month_end_overlap=bool(held & ends))
        )
    return out


def pack_trade(
    legs: Sequence[tuple[int, float]],
    root: str,
    m: Meeting,
    c1: Mapping[tuple[int, date], float],
    settle: Mapping[tuple[int, date], float],
    levels: dict[str, int],
    key: str,
) -> Trade | str:
    """Long equal-DV01 legs (instrument id, tick in points) from T-2 to T+1 at 15:00 marks."""
    sessions = [m.t_m2, m.t_m1, m.t, m.t_p1]
    paths: list[dict[date, float]] = []
    for iid, _tick in legs:
        e = contract_mark(c1, settle, iid, m.t_m2)
        x = contract_mark(c1, settle, iid, m.t_p1)
        if e is None or x is None:
            return "leg without entry or exit mark"
        levels[e[1]] = levels.get(e[1], 0) + 1
        levels[x[1]] = levels.get(x[1], 0) + 1
        prev = e[0]
        p: dict[date, float] = {}
        for d in sessions[1:]:
            mk = contract_mark(c1, settle, iid, d)
            if mk is None:
                continue
            p[d] = (mk[0] - prev) * POINTS_TO_BP  # long futures: price up = rate down = gain
            prev = mk[0]
        paths.append(p)
    n = len(legs)
    daily: dict[date, float] = {}
    for p in paths:
        for d, v in p.items():
            daily[d] = daily.get(d, 0.0) + v / n
    gross = float(sum(daily.values()))

    def rt(mult: float) -> float:
        return float(
            np.mean(
                [
                    2 * stir_outright_order_cost_bp(root, tk * POINTS_TO_BP, tick_multiple=mult)
                    for _, tk in legs
                ]
            )
        )

    cost = rt(1.0)
    daily[m.t_m2] = daily.get(m.t_m2, 0.0) - cost / 2
    daily[m.t_p1] = daily.get(m.t_p1, 0.0) - cost / 2
    return Trade(
        key=key,
        day=m.t,
        side=1,
        gross=gross,
        cost=cost,
        stresses={"tick_1_5": rt(1.5), "one_tick_per_side": rt(2.0)},
        daily=daily,
        tags={"month_end_overlap": m.month_end_overlap},
    )


def zt_trend(marks: pd.DataFrame, day: date) -> float:
    """Sum of the 20 one-day ZT long returns (yield bp) ending with the mark of ``day``."""
    s = marks.loc[marks["session_date"] <= day].tail(ZT_TREND_N)
    if len(s) < ZT_TREND_N:
        return math.nan
    return float(np.nansum(s["long_ret_bp"].to_numpy(dtype=float)))


def fomc1_proxy(zn: pd.DataFrame, m: Meeting, desk_zn: float, key: str) -> Trade:
    """FOMC-1 H1 proxy: long ZN from the T-2 mark to the T+1 mark (ruling 25)."""
    held = zn.loc[(zn["session_date"] > m.t_m2) & (zn["session_date"] <= m.t_p1)]
    daily = {
        as_date(d): float(v)
        for d, v in zip(
            held["session_date"],
            np.nan_to_num(held["long_ret_bp"].to_numpy(dtype=float)),
            strict=True,
        )
    }
    gross = float(sum(daily.values()))
    daily[m.t_m2] = daily.get(m.t_m2, 0.0) - desk_zn
    daily[m.t_p1] = daily.get(m.t_p1, 0.0) - desk_zn
    return Trade(key=key, day=m.t, side=1, gross=gross, cost=2 * desk_zn, stresses={}, daily=daily)


def regress(y: np.ndarray, x: np.ndarray) -> dict[str, float]:
    """OLS y = a + b x: slope, its t, intercept (residual mean) and its t (iid)."""
    n = len(y)
    if n < 5 or np.std(x) == 0:
        return {
            "n": n,
            "slope": math.nan,
            "slope_t": math.nan,
            "intercept_bp": math.nan,
            "intercept_t": math.nan,
        }
    xm = np.column_stack([np.ones(n), x])
    beta, *_ = np.linalg.lstsq(xm, y, rcond=None)
    resid = y - xm @ beta
    s2 = float(resid @ resid) / (n - 2)
    cov = s2 * np.linalg.inv(xm.T @ xm)
    return {
        "n": n,
        "corr": float(np.corrcoef(x, y)[0, 1]),
        "slope": float(beta[1]),
        "slope_t": float(beta[1] / math.sqrt(cov[1, 1])),
        "intercept_bp": float(beta[0]),
        "intercept_t": float(beta[0] / math.sqrt(cov[0, 0])),
    }


def run_fomcstir(
    eom_mtm: pd.Series, eom_book: pd.Series
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """FOMCSTIR-1: H1, S1 (ZQ) and S2 (ZT trend) on development, validation and recent."""
    ms = meetings()
    info: dict[str, Any] = {
        "excluded": {},
        "meetings": {s: sum(m.sample == s for m in ms) for s in WINDOWS},
    }
    strips = {
        "GE": read_strip("GE", date(2010, 5, 1), date(2019, 1, 1)),
        "SR3": read_strip("SR3", date(2018, 12, 1), SEAL),
        "ZQ": read_strip("ZQ", date(2010, 5, 1), SEAL),
    }
    plans: list[tuple[Meeting, str, list[tuple[int, float]], tuple[int, float] | None]] = []
    keys: dict[str, set[tuple[int, date]]] = {"GE": set(), "SR3": set(), "ZQ": set()}
    for m in ms:
        root = STIR_ROOT[m.sample]
        s = strips[root]
        q = s.loc[
            (s["trade_d"] == m.t_m2)
            & s["family"].eq("quarterly")
            & s["forward_position"].between(*PACK)
            & s["rate_pct"].notna()
        ].sort_values("forward_position")
        legs = [(int(i), float(tk)) for i, tk in zip(q["instrument_id"], q["tick_px"], strict=True)]
        if len(legs) != PACK[1] - PACK[0] + 1:
            info["excluded"][str(m.t)] = "red pack incomplete on T-2"
            legs = []
        zq_month = add_months(date(m.t.year, m.t.month, 1), 1)
        z = strips["ZQ"]
        zr = z.loc[(z["trade_d"] == m.t_m2) & (z["month_d"] == zq_month)]
        zq = (int(zr["instrument_id"].iloc[0]), float(zr["tick_px"].iloc[0])) if len(zr) else None
        plans.append((m, root, legs, zq))
        for iid, _ in legs:
            keys[root] |= {(iid, d) for d in (m.t_m2, m.t_m1, m.t, m.t_p1)}
        if zq is not None:
            keys["ZQ"] |= {(zq[0], d) for d in (m.t_m2, m.t_m1, m.t, m.t_p1)}
    tabs = {r: mark_table(read_bars_1m(r, keys[r]), strips[r]) for r in keys}
    tm = {s: treasury_marks(["ZN", "ZT"], date(2010, 1, 1), sample=s) for s in WINDOWS}
    for s, t in tm.items():
        guard(t["session_date"], f"treasury_marks.{s}")
    desk_zn = desk_cost.load()["ZN"].order_cost_bp(DECISION_K)
    variants: dict[str, list[Trade]] = {
        "H1": [],
        "S1": [],
        "S2": [],
        "FOMC1_H1": [],
        "FOMC1_H1ZT": [],
    }
    levels: dict[str, dict[str, int]] = {"H1": {}, "S1": {}}
    for m, root, legs, zq in plans:
        marks_s = tm[m.sample]
        zn = marks_s.loc[marks_s["root"] == "ZN"]
        zt = marks_s.loc[marks_s["root"] == "ZT"]
        trend = zt_trend(zt, m.t_m2)
        prox = fomc1_proxy(zn, m, desk_zn, f"FOMC1:{m.t}")
        variants["FOMC1_H1"].append(prox)
        if math.isfinite(trend) and trend > 0:
            variants["FOMC1_H1ZT"].append(fomc1_proxy(zn, m, desk_zn, f"FOMC1ZT:{m.t}"))
        if legs:
            c1, st = tabs[root]
            tr = pack_trade(legs, root, m, c1, st, levels["H1"], f"H1:{m.t}")
            if isinstance(tr, str):
                info["excluded"][str(m.t)] = tr
            else:
                tr.tags["zt_trend_on"] = bool(math.isfinite(trend) and trend > 0)
                variants["H1"].append(tr)
                if tr.tags["zt_trend_on"]:
                    s2 = pack_trade(legs, root, m, c1, st, {}, f"S2:{m.t}")
                    if isinstance(s2, Trade):
                        variants["S2"].append(s2)
        if zq is None:
            info["excluded"][f"S1:{m.t}"] = "no ZQ contract for the month after T"
        else:
            c1, st = tabs["ZQ"]
            tr = pack_trade([zq], "ZQ", m, c1, st, levels["S1"], f"S1:{m.t}")
            if isinstance(tr, str):
                info["excluded"][f"S1:{m.t}"] = tr
            else:
                variants["S1"].append(tr)
    info["mark_levels_entry_exit"] = levels
    out: dict[str, Any] = {"info": info, "variants": {}}
    rows: list[dict[str, Any]] = []
    pv: dict[str, float] = {}
    days = {s: bdays_between(*WINDOWS[s]) for s in WINDOWS}
    proxies = {
        k: {
            s: summarize(
                [t for t in variants[k] if WINDOWS[s][0] <= t.day <= WINDOWS[s][1]], days[s]
            )
            for s in WINDOWS
        }
        for k in ("FOMC1_H1", "FOMC1_H1ZT")
    }
    out["fomc1_proxies"] = {
        k: {
            s: {
                kk: vv
                for kk, vv in v.items()
                if kk
                in (
                    "events",
                    "gross_bp_per_event",
                    "net_bp_per_event",
                    "event_t",
                    "daily_floored_t",
                )
            }
            for s, v in w.items()
        }
        for k, w in proxies.items()
    }
    for k in ("H1", "S1", "S2"):
        trades = variants[k]
        per = {s: [t for t in trades if WINDOWS[s][0] <= t.day <= WINDOWS[s][1]] for s in WINDOWS}
        res: dict[str, Any] = {}
        for s in WINDOWS:
            st = summarize(per[s], days[s])
            fr = frame(per[s]) if per[s] else pd.DataFrame()
            if len(fr):
                st["month_end_overlap"] = {
                    str(f): {"events": len(g), "net_bp_per_event": float(g["net"].mean())}
                    for f, g in fr.groupby("month_end_overlap")
                }
                # FOMC-1 correlations per meeting and daily
                cors: dict[str, Any] = {}
                for pk in ("FOMC1_H1", "FOMC1_H1ZT"):
                    pm = {t.day: t.net for t in variants[pk]}
                    y = fr["net"].to_numpy(dtype=float)
                    x = np.array([pm.get(d, 0.0) for d in fr["day"]])
                    cors[pk] = {
                        "per_meeting": regress(y, x),
                        "daily_corr": corr(st["daily"], proxies[pk][s]["daily"], min_obs=100),
                        "daily_corr_joint_active": active_corr(
                            st["daily"], proxies[pk][s]["daily"]
                        )[0],
                    }
                st["fomc1_correlation"] = cors
                em = eom_mtm.loc[[WINDOWS[s][0] <= d <= WINDOWS[s][1] for d in eom_mtm.index]]
                st["eom1_corr_daily"] = corr(st["daily"], em, min_obs=100)
                st["eom1_corr_joint_active"] = active_corr(st["daily"], em)[0]
            res[s] = st
        dev_tr = per["development"]
        dev_net = np.array([t.net for t in dev_tr])
        n_val = (
            len(dev_tr)
            / (((WINDOWS["development"][1] - WINDOWS["development"][0]).days + 1) / 365.25)
            * VAL_YEARS
        )
        gates = (
            l0_gates(res["development"], dev_tr, dev_net, n_val) if dev_tr else {"l0_pass": False}
        )
        adm = admission(res, eom_mtm, eom_book, recent=True, protected=False) if dev_tr else {}
        # pooled per-meeting regression on FOMC-1 (dev + val) for the book decision note
        pooled: dict[str, Any] = {}
        for pk in ("FOMC1_H1", "FOMC1_H1ZT"):
            pm = {t.day: t.net for t in variants[pk]}
            sel = [t for t in trades if t.day <= WINDOWS["validation"][1]]
            pooled[pk] = regress(
                np.array([t.net for t in sel]), np.array([pm.get(t.day, 0.0) for t in sel])
            )
            dl = pd.concat([res["development"]["daily"], res["validation"]["daily"]])
            pl = pd.concat(
                [proxies[pk]["development"]["daily"], proxies[pk]["validation"]["daily"]]
            )
            pooled[pk]["daily_corr_dev_val"] = corr(dl, pl)
        out["variants"][k] = {
            "windows": res,
            "l0": gates,
            "admission": adm,
            "fomc1_dev_val": pooled,
        }
        if k != "H1":
            pv[k] = p_two(res["development"].get("daily_floored_t", math.nan))
        rows += trial_rows("FOMCSTIR-1", k, "tick-v1", res, gates, adm)
    out["holm_dev_floored_t"] = holm(pv)
    return out, rows


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


def _row(
    cid: str, sample: str, metric: str, value: float, unit: str, n: int, cost_id: str
) -> dict[str, Any] | None:
    if value is None or not math.isfinite(float(value)):
        return None
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(float(value), 6),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": cost_id,
        "code": CODE_HASH,
        "status": "ok",
        "note": "L0 batch 33 screen B (Claude); rulings in L0/claude/b33b/run_b33b.py RULINGS",
    }


def trial_rows(
    card: str,
    variant: str,
    cost_id: str,
    res: Mapping[str, Mapping[str, Any]],
    gates: Mapping[str, Any],
    adm: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """trials.jsonl rows of one variant (no nulls)."""
    cid = f"{card}/{variant}/b33"
    rows: list[dict[str, Any] | None] = []
    metrics = (
        ("gross_bp_per_event", "bp"),
        ("cost_bp_per_event", "bp"),
        ("net_bp_per_event", "bp"),
        ("event_t", "t"),
        ("gross_event_t", "t"),
        ("daily_floored_t", "t"),
        ("daily_nw_t", "t"),
        ("top5_share", "ratio"),
        ("hit_rate", "ratio"),
    )
    for s, st in res.items():
        n = int(st.get("events", 0))
        rows.append(_row(cid, s, "events", n, "count", n, cost_id))
        if n == 0:
            continue
        for m, u in metrics:
            rows.append(_row(cid, s, m, st[m], u, n, cost_id))
        for k, v in st["stress_net_bp_per_event"].items():
            rows.append(_row(cid, s, f"stress_net_bp_per_event_{k}", v, "bp", n, cost_id))
        if "fnd_series_nw_t" in st:
            rows.append(
                _row(
                    cid, s, "fnd_series_nw_t", st["fnd_series_nw_t"], "t", st["roll_dates"], cost_id
                )
            )
    if "l0_pass" in gates:
        n_dev = int(res["development"].get("events", 0))
        rows.append(
            _row(
                cid, "development", "l0_pass", float(bool(gates["l0_pass"])), "pass", n_dev, cost_id
            )
        )
        if "l0_gates_pass" in gates:
            rows.append(
                _row(
                    cid,
                    "development",
                    "l0_gates_pass",
                    float(bool(gates["l0_gates_pass"])),
                    "pass",
                    n_dev,
                    cost_id,
                )
            )
    if adm:
        n_val = int(res["validation"].get("events", 0))
        rows.append(
            _row(
                cid,
                "validation",
                "book_candidate",
                float(bool(adm["book_candidate"])),
                "pass",
                n_val,
                cost_id,
            )
        )
        rows.append(
            _row(
                cid,
                "validation",
                "book_candidate_dev_val",
                float(bool(adm["book_candidate_dev_val"])),
                "pass",
                n_val,
                cost_id,
            )
        )
        rows.append(
            _row(cid, "validation", "corr_eom1_mtm", adm["corr_eom1_mtm"], "corr", n_val, cost_id)
        )
        if "recent" in res and isinstance(adm.get("recent_net_gt_0"), bool):
            n_rec = int(res["recent"].get("events", 0))
            rows.append(
                _row(
                    cid,
                    "recent",
                    "recent_net_gt_0",
                    float(adm["recent_net_gt_0"]),
                    "pass",
                    n_rec,
                    cost_id,
                )
            )
    return [r for r in rows if r is not None]


def jsonable(o: Any) -> Any:
    """Make results JSON-safe; daily ledgers are dropped (aggregates only)."""
    if isinstance(o, Mapping):
        return {str(k): jsonable(v) for k, v in o.items() if k != "daily"}
    if isinstance(o, (list, tuple)):
        return [jsonable(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not math.isfinite(float(o)) else round(float(o), 6)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, date):
        return o.isoformat()
    return o


def main() -> int:
    """Run both cards and write results.json and trials.jsonl."""
    eom_mtm_dv = pd.concat([eom1_mtm(s) for s in SQZ_SAMPLES])
    eom_book_dv = pd.concat([eom1_booked(s) for s in SQZ_SAMPLES])
    guard(eom_mtm_dv.index, "eom1_mtm_dev_val", SQZ_SEAL)
    sqz, rows_a = run_sqz(eom_mtm_dv, eom_book_dv)
    sqz_loaded = dict(LOADED)
    if any(v >= SQZ_SEAL for v in sqz_loaded.values()):
        msg = "SQZ-1 loaded a row on or after 2023-01-01"
        raise AssertionError(msg)
    eom_mtm_all = pd.concat([eom_mtm_dv, eom1_mtm("recent")])
    eom_book_all = pd.concat([eom_book_dv, eom1_booked("recent")])
    guard(eom_mtm_all.index, "eom1_mtm")
    fs, rows_b = run_fomcstir(eom_mtm_all, eom_book_all)
    results = {
        "run_id": RUN_ID,
        "code_sha256": CODE_HASH,
        "rulings": list(RULINGS),
        "cost_ids": {"SQZ-1": "spread-v1", "FOMCSTIR-1": "tick-v1", "FOMC-1 proxy": "desk-v1"},
        "SQZ-1": sqz,
        "FOMCSTIR-1": fs,
        "latest_date_loaded_sqz": {k: v.isoformat() for k, v in sorted(sqz_loaded.items())},
        "latest_date_loaded": {k: v.isoformat() for k, v in sorted(LOADED.items())},
    }
    if any(v >= SEAL for v in LOADED.values()):
        msg = "sealed data was loaded"
        raise AssertionError(msg)
    (OUT / "results.json").write_text(json.dumps(jsonable(results), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        for r in rows_a + rows_b:
            fh.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
