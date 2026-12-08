"""L0 batch 25, card K2 FLYCASH-1: cash-fitted butterflies executed in futures (Claude agent).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b25_new.md`` (card K2) with the NSS fit
and cash clocks of batch 18b and the shared cash-lane gates of batch 20. Development
2018-01-02..2020-12-31 decides L0; validation 2021-2022 and recent 2023-2024 are each read once,
only if development passes every L0 gate. Nothing from 2025 on is read. Costs are desk-v1 through
``ustalpha.eval.desk_cost``; the parameters are never printed or written. The rulings below were
written before any return was computed and are saved to ``results.json`` before the first
simulation.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b25k2/screen_b25k2.py
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from math import fsum, isclose, isfinite, sqrt
from pathlib import Path
from runpy import run_path
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import NDArray
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.cashrv import cards, curve, marks, pnl, windows
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import basis
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
H1_ID: Final = "FLYCASH-1/H1/z2"
UNIT_K: Final = desk_cost.DECISION_K  # USD 3k DV01 per wing (one unit)
UNIT_USD: Final = UNIT_K * 1_000
TENORS: Final = (2, 5, 10, 30)
Z_WINDOW: Final = 60
Z_MIN_OBS: Final = 50
Z_ENTRY: Final = 2.0
Z_EXIT: Final = 0.5
HOLD: Final = 10
MIN_TRADES: Final = 100
SPRING_2020: Final = (date(2020, 3, 1), date(2020, 4, 30))
OUTSIDE: Final = "time exit outside the window"
LAST_READABLE: Final = date(2024, 12, 31)
type FloatArray = NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Fly:
    """A futures butterfly: wings and body roots, and the cash par tenors (years) behind it."""

    name: str
    tenors: tuple[int, int, int]  # short wing, body, long wing
    roots: tuple[str, str, str]  # short wing, body, long wing


FLIES: Final = (
    Fly(name="2s5s10s", tenors=(2, 5, 10), roots=("ZT", "ZF", "ZN")),
    Fly(name="5s10s30s", tenors=(5, 10, 30), roots=("ZF", "ZN", "UB")),
)
# Signed DV01 units of a long-fly-yield position (earns when 2 x body - wings rises).
LEG_UNITS: Final = (1.0, -2.0, 1.0)

RULINGS: Final = (
    "R1 Data and windows. Cash-lane windows from ustalpha.cashrv.windows: development "
    "2018-01-02..2020-12-31 decides L0. Validation 2021-01-01..2022-12-31 and recent "
    "2023-01-01..2024-12-31 are read once each, only if every development L0 gate passes "
    "(a book-track flag alone does not open them). Every window is computed on its own, "
    "with no warm-up from an earlier window; basis partitions after 2024 and EOM-1 rows "
    "after 2024-12-31 are never read.",
    "R2 Curve. Each survey date's NSS dirty-price fit exactly as batch 18b "
    "(ustalpha.cashrv.curve.survey_universe + fit_surveys: 11:30 buy_px released by 13:00 New "
    "York, nominal fixed-coupon non-callable notes and bonds with 1.5-30 years, on-the-run, "
    "first off-the-run and when-issued issues out, stale quotes out, 1/duration^2 weights "
    "renormalised by hedge bucket, tau pairs with tau2 >= 2 x tau1). Settlement T+1 on the "
    "bond calendar: development uses the library's development holidays; validation and "
    "recent use the same rule (ust_micro bond_holidays plus federal October-November "
    "holidays), checked against FedInvest's missing weekdays.",
    "R3 Par yields. From the fitted continuously compounded NSS zero curve z(t) (percent), "
    "discount D(t) = exp(-z(t) t / 100); par yield at maturity T (years, from settlement) = "
    "200 x (1 - D(T)) / sum_{i=1..2T} D(i/2), percent, semiannual bond-equivalent (the GSW "
    "par definition, full coupon periods, no accrued). T = 2, 5, 10 and 30.",
    "R4 Flies (bp of yield). 2s5s10s = 2 x y5 - y2 - y10; 5s10s30s = 2 x y10 - y5 - y30; "
    "value known at 13:00 New York on the survey date.",
    "R5 z-score. z_t = (fly_t - mean) / sd over the fly values of the previous 60 survey "
    "sessions t-60..t-1 (day t excluded, house convention of 18b and batch 20), sample sd, "
    "needing at least 50 defined values; otherwise undefined (no entry, no z exit).",
    "R6 Direction. z_t > +2 (fly high: body cheap to the wings) sells the fly yield: long the "
    "body future, short both wing futures. z_t < -2 buys the fly yield: short the body, long "
    "the wings. 'Long fly' below means long fly yield (z < -2).",
    "R7 Sizes. One unit = USD 3k DV01 per wing: each wing order 3k, the body one order of 6k "
    "(2x). Both 3k and 6k are inside desk-v1's fitted range for ZT, ZF, ZN and UB. Contract "
    "DV01 = the basis v1 CTD futures DV01 (USD per contract) of the contract held into the next "
    "session, taken from the latest basis row of that dated contract whose available_at is at "
    "or before 15:30 New York on the session (in practice the same day's 11:30 survey row, "
    "released 13:00); the EOD row of the same day is released the next day and is never used "
    "for that day. Converted to price bp per 100 par: USD / contract face x 10,000. Each leg's "
    "contract count is fixed at entry (cashrv.pnl.futures_path: yield-bp P&L = 100 x same-"
    "contract price change / entry DV01); across a roll the count carries to the next "
    "contract and the roll costs two orders of that leg.",
    "R8 Trading clock. Decisions at 13:00 on survey dates; fills at that day's 15:30 futures "
    "marks (last 1-minute close 15:00-15:30 New York, both contracts marked on roll sessions, "
    "cashrv.marks). A 'full session' is a survey date that is not a SIFMA early close and "
    "has a 15:30 mark and a causal CTD DV01 for all three legs. No entry on other days.",
    "R9 Entry. One open trade per fly. A flat fly enters on a full session t with |z_t| > 2, "
    "except on the session of its previous exit (no same-day re-entry). It needs its 10-session "
    "time exit inside the window; otherwise it is not entered (logged).",
    "R10 Exit. Every survey session s after entry: if z_s is defined and |z_s| <= 0.5, or z_s "
    "has the opposite sign to the entry z (the fly crossed its mean between two surveys; "
    "counted), an exit is due at s. The time exit is due on the 10th survey session after "
    "entry. A due exit fills at the first full session on or after it.",
    "R11 Costs. desk-v1 per order through ustalpha.eval.desk_cost at the leg's own size "
    "(wings 3k, body 6k), in bp per unit: wing order = c(3k), body order = 2 x c(6k). Entry "
    "and exit orders, plus two orders per leg on each interior roll session. Round trips are "
    "stated before any return. Cost stress (gate 5): every order cost doubled on all dates "
    "(no funding leg: the trade is futures only).",
    "R12 P&L and units. Daily mark-to-market in fly bp per unit (USD 3k per bp); USD per day = "
    "daily bp x 3,000. Entry and exit costs are booked on the entry and exit sessions, roll "
    "costs on the roll session. Daily and trade sums must agree to 1e-9. Pooled H1 = the sum "
    "of the two flies' daily P&L (both flies trade at once when both signal).",
    "R13 Decision. H1 FLYCASH-1/H1/z2 is the pooled two-fly book; each fly alone is a "
    "diagnostic. Gates on development (batch 20 shared cash gates): (1) daily net mean > 0 "
    "and floored t >= 2.0, SE = max(iid, Newey-West lag 10, lag 21) over every survey session "
    "including flat days; (2) net positive in at least two of 2018, 2019, 2020 and positive "
    "without March-April 2020; (3) mean gross per trade >= 3x mean realised round trip "
    "(orders plus rolls); (4) delay: the same trades shifted one session (entry and exit each "
    "to the next full session, same side, sizes re-taken at the shifted entry; a trade that "
    "cannot shift inside the window counts zero) keep a positive mean gross per original "
    "trade, and the mean session-one gross is at most 50% of the mean full-hold gross "
    "(undefined, so failed, when that gross is not positive); (5) stressed daily net mean > "
    "0. Under 100 trades: 'underpowered', cannot pass on t alone.",
    "R14 Book track (batch 20): flag when gate 1 fails only on t, t >= 1.0, gates 2-5 pass "
    "and |corr(daily net, EOM-1 daily net)| < 0.3 (EOM-1 = book ledger sleeve EOM-1; missing "
    "rows on a survey session count 0). Validation is not read on a flag alone.",
    "R15 Validation and recent (only after a development pass): net > 0 and net without the "
    "best 5 days > 0, each window alone; reported with the development statistics.",
    "R16 Diagnostics (no gate): per fly and pooled; by year; long vs short fly; exit reasons; "
    "event path of the cash fitted fly and the futures fly in trade direction; exposure of "
    "the daily gross to the level (ZN futures yield change) and slope (ZT minus ZN futures "
    "yield change); correlation of daily changes of the cash fly and the futures fly; best "
    "day share; net without the best 1% of trades.",
)


# ------------------------------------------------------------------------------ pure curve


def discount_factors(fit: curve.NSS, times: FloatArray) -> FloatArray:
    """Discount factors per 1 at ``times`` (years) from a continuously compounded NSS fit."""
    t = np.asarray(times, dtype=np.float64).reshape(-1, 1)
    out: FloatArray = np.asarray(fit.prices(t, np.ones_like(t)), dtype=np.float64)
    return out


def par_yield_pct(fit: curve.NSS, maturity_years: float) -> float:
    """Semiannual bond-equivalent par yield (percent) at an integer or half-year maturity (R3)."""
    periods = round(2 * maturity_years)
    if periods < 1 or not isclose(periods, 2 * maturity_years):
        msg = "par maturity must be a positive multiple of half a year"
        raise ValueError(msg)
    disc = discount_factors(fit, np.arange(1, periods + 1) / 2)
    return float(200 * (1 - disc[-1]) / disc.sum())


def par_curve(fits: Mapping[date, curve.NSS], sessions: Sequence[date]) -> pd.DataFrame:
    """Par yields (percent) at ``TENORS`` per survey session; NaN where no fit exists."""
    rows = {
        day: [par_yield_pct(fits[day], float(t)) for t in TENORS] if day in fits else [np.nan] * 4
        for day in sessions
    }
    return pd.DataFrame.from_dict(rows, orient="index", columns=[f"y{t}" for t in TENORS])


def fly_bp(par: pd.DataFrame, fly: Fly) -> pd.Series:
    """Fly in yield bp: 2 x body - short wing - long wing (R4)."""
    a, b, c = (par[f"y{t}"] for t in fly.tenors)
    return (100 * (2 * b - a - c)).rename(fly.name)


def rolling_z(values: pd.Series, window: int = Z_WINDOW, min_obs: int = Z_MIN_OBS) -> pd.Series:
    """Z-score against the previous ``window`` values, the current value excluded (R5)."""
    history = values.shift(1).rolling(window, min_periods=min_obs)
    sd = history.std(ddof=1)
    return ((values - history.mean()) / sd.where(sd.gt(0))).rename("z")


def leg_dv01_usd(side: int) -> FloatArray:
    """Signed yield DV01 (USD per bp) of short wing, body, long wing for one unit (R6-R7).

    A long-fly-yield position (side +1) earns when the body yield rises and the wing yields
    fall: P&L = 3k x (2 dy_body - dy_wing1 - dy_wing2), so -3k on each wing and +6k on the
    body; the three sum to zero (DV01-neutral). ``LEG_UNITS`` are long-future units, the
    opposite sign.
    """
    out: FloatArray = -side * np.asarray(LEG_UNITS, dtype=np.float64) * UNIT_USD
    return out


def contracts(side: int, futures_dv01_usd: Sequence[float]) -> FloatArray:
    """Signed contract counts (positive = long futures) of the three legs for one unit (R7).

    A long future earns ``-DV01 x dy``, so a position that earns ``+D x dy`` on a leg's yield
    holds ``-D / contract DV01`` contracts.
    """
    return -leg_dv01_usd(side) / np.asarray(futures_dv01_usd, dtype=np.float64)


# ------------------------------------------------------------------------------ marks and DV01


def futures_dv01_bp(usd: FloatArray, root: str) -> FloatArray:
    """Convert one contract's USD DV01 to price bp per 100 par per yield bp."""
    return np.asarray(usd / basis.CONTRACT_FACE_USD[root] * 10_000, dtype=np.float64)


def causal_ctd_dv01(frame: pd.DataFrame, table: pd.DataFrame, root: str) -> pd.Series:
    """CTD futures DV01 (price bp) of the contract held into the next session, known by 15:30.

    Args:
        frame: one root's 15:30 marks indexed by session date (``date``) with ``symbol``,
            ``roll_out`` and ``next_symbol``.
        table: basis rows with ``root``, ``symbol``, ``session_date``, ``available_at`` (UTC)
            and ``futures_dv01_usd``.
        root: CME root.

    Returns:
        DV01 per session from the latest row of the held contract with ``available_at`` at or
        before 15:30 New York on the session (R7; on a release-time tie the later session's row,
        i.e. day t's survey row over day t-1's EOD row); NaN when none exists.
    """
    held = frame["next_symbol"].where(frame["roll_out"], frame["symbol"]).astype(str)
    left = pd.DataFrame(
        {
            "session": list(frame.index),
            "symbol": held.to_numpy(),
            "decision_at": windows.ny_clock(list(frame.index), 15, 30).as_unit("ns"),
        }
    ).sort_values("decision_at")
    right = (
        table.loc[table["root"].eq(root) & table["futures_dv01_usd"].notna()]
        .loc[:, ["symbol", "available_at", "session_date", "futures_dv01_usd"]]
        .sort_values(["available_at", "session_date"], kind="stable")
        .assign(available_at=lambda f: pd.DatetimeIndex(f["available_at"]).as_unit("ns"))
    )
    joined = pd.merge_asof(
        left,
        right,
        left_on="decision_at",
        right_on="available_at",
        by="symbol",
        direction="backward",
        tolerance=pd.Timedelta(days=10),
    ).set_index("session")
    usd = joined["futures_dv01_usd"].reindex(list(frame.index)).to_numpy(dtype=float)
    return pd.Series(futures_dv01_bp(usd, root), index=frame.index, name="dv01_bp")


def daily_leg_bp(frame: pd.DataFrame) -> pd.Series:
    """Long-future P&L in yield bp per session for one unit of DV01 held from the prior mark."""
    dv01 = frame["dv01_bp"].shift(1)
    return (100 * (frame["mark_px"] - frame["prev_px"]) / dv01).rename("leg_bp")


def futures_fly_change(
    fly: Fly, futures: Mapping[str, pd.DataFrame], sessions: Sequence[date]
) -> pd.Series:
    """Daily change of the futures fly in yield bp (2 x body - wings), same-contract moves."""
    a, b, c = (daily_leg_bp(futures[r]).reindex(list(sessions)) for r in fly.roots)
    # long-future bp = -dy, so units (1, -2, 1) x long-future bp = 2 dy_b - dy_w1 - dy_w2
    return (LEG_UNITS[0] * a + LEG_UNITS[1] * b + LEG_UNITS[2] * c).rename(fly.name)


# ------------------------------------------------------------------------------ engine


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRecord:
    """One fly trade: dates, side, reason, and its daily P&L frame (bp per unit)."""

    fly: str
    entry: date
    exit: date
    side: int
    entry_z: float
    reason: str
    daily: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Trades and daily P&L (bp per unit) of one fly on one window's survey sessions."""

    trades: tuple[TradeRecord, ...]
    daily: pd.DataFrame
    skipped: dict[str, int]


DAILY_COLUMNS: Final = ("gross_bp", "order_bp", "roll_bp", "cost_bp", "net_bp", "stress_net_bp")


def order_cost_units(fly: Fly, costs: Mapping[str, desk_cost.DeskCost]) -> FloatArray:
    """Per-order cost of each leg in bp per unit (wing c(3k), body 2 x c(6k)) (R11)."""
    return np.asarray(
        [
            abs(u) * costs[root].order_cost_bp(abs(u) * UNIT_K)
            for u, root in zip(LEG_UNITS, fly.roots, strict=True)
        ],
        dtype=np.float64,
    )


def trade_daily(
    fly: Fly,
    futures: Mapping[str, pd.DataFrame],
    days: pd.Index,
    side: int,
    leg_costs: FloatArray,
) -> pd.DataFrame:
    """Daily gross, costs and net of one trade over ``days`` (entry..exit, survey sessions)."""
    gross = np.zeros(len(days))
    order = np.zeros(len(days))
    roll = np.zeros(len(days))
    for unit, root, cost in zip(LEG_UNITS, fly.roots, leg_costs, strict=True):
        gross += side * unit * pnl.futures_path(futures[root], days)
        order[[0, -1]] += cost
        during = futures[root].loc[days[0] : days[-1]]
        switches = during.iloc[1:-1].loc[during["roll_out"].iloc[1:-1].astype(bool)].index
        np.add.at(roll, days.searchsorted(switches), 2 * cost)
    cost_bp = order + roll
    return pd.DataFrame(
        {
            "gross_bp": gross,
            "order_bp": order,
            "roll_bp": roll,
            "cost_bp": cost_bp,
            "net_bp": gross - cost_bp,
            "stress_net_bp": gross - 2 * cost_bp,
        },
        index=days,
    )


def _first_full(full: Sequence[date], day: date) -> date | None:
    later = [d for d in full if d >= day]
    return later[0] if later else None


def exit_reason(value: float, entry_z: float, day: date, due: date) -> str:
    """Reason an exit is due on ``day`` from its 13:00 z (R10), or '' when none is."""
    if isfinite(value) and abs(value) <= Z_EXIT:
        return "band"
    if isfinite(value) and np.sign(value) != np.sign(entry_z):
        return "crossed"
    return "time" if day >= due else ""


def time_exit(pos: int, sessions: Sequence[date], full: Sequence[date]) -> date | None:
    """Full session on or after the 10th survey session after ``pos``; None outside the window."""
    return _first_full(full, sessions[pos + HOLD]) if pos + HOLD < len(sessions) else None


def run_fly(
    fly: Fly,
    z: pd.Series,
    *,
    sessions: Sequence[date],
    full: Sequence[date],
    futures: Mapping[str, pd.DataFrame],
    leg_costs: FloatArray,
) -> Book:
    """Simulate the registered entry and exit rules for one fly (R6-R12).

    ``z`` is indexed by survey session and known at 13:00 of its date; fills are at the same
    day's 15:30 marks. No value after a decision date is used to take that decision.
    """
    full_set = frozenset(full)
    zs = z.reindex(list(sessions))
    trades: list[TradeRecord] = []
    skipped: dict[str, int] = {}
    open_entry: tuple[int, int, float, date] | None = None  # position, side, entry z, due
    pending: tuple[date, str] | None = None
    last_exit: date | None = None
    for pos, day in enumerate(sessions):
        value = float(zs.iloc[pos])
        if open_entry is not None:
            start, side, z0, due = open_entry
            if pending is None and (reason := exit_reason(value, z0, day, due)):
                pending = (day, reason)
            if pending is not None and day in full_set:
                days = pd.Index(sessions[start : pos + 1])
                daily = trade_daily(fly, futures, days, side, leg_costs)
                trades.append(
                    TradeRecord(
                        fly=fly.name,
                        entry=sessions[start],
                        exit=day,
                        side=side,
                        entry_z=z0,
                        reason=pending[1],
                        daily=daily,
                    )
                )
                open_entry, pending, last_exit = None, None, day
            continue
        if day not in full_set or not isfinite(value) or abs(value) <= Z_ENTRY or day == last_exit:
            continue
        scheduled = time_exit(pos, sessions, full)
        if scheduled is None:
            skipped[OUTSIDE] = skipped.get(OUTSIDE, 0) + 1
            continue
        open_entry, pending = (pos, -int(np.sign(value)), value, scheduled), None
    daily = pd.DataFrame(0.0, index=pd.Index(list(sessions)), columns=list(DAILY_COLUMNS))
    for trade in trades:
        daily.loc[trade.daily.index] += trade.daily.to_numpy()
    for column in DAILY_COLUMNS:
        total = fsum(fsum(t.daily[column]) for t in trades)
        if not isclose(fsum(daily[column]), total, rel_tol=0, abs_tol=1e-9):
            msg = f"daily and trade P&L do not conserve in {column}"
            raise AssertionError(msg)
    return Book(trades=tuple(trades), daily=daily, skipped=skipped)


def shifted_gross(
    fly: Fly,
    book: Book,
    *,
    sessions: Sequence[date],
    full: Sequence[date],
    futures: Mapping[str, pd.DataFrame],
    leg_costs: FloatArray,
) -> tuple[float, int]:
    """Total gross of the same trades with entry and exit each one full session later (gate 4)."""
    total, filled = 0.0, 0
    for trade in book.trades:
        entry = _first_full(full, _next_session(sessions, trade.entry))
        exit_ = _first_full(full, _next_session(sessions, trade.exit))
        if entry is None or exit_ is None or entry >= exit_:
            continue
        i, j = sessions.index(entry), sessions.index(exit_)
        days = pd.Index(sessions[i : j + 1])
        total += float(trade_daily(fly, futures, days, trade.side, leg_costs)["gross_bp"].sum())
        filled += 1
    return total, filled


def _next_session(sessions: Sequence[date], day: date) -> date:
    i = sessions.index(day) + 1
    return sessions[i] if i < len(sessions) else date.max


# ------------------------------------------------------------------------------ statistics


def trade_table(trades: Sequence[TradeRecord]) -> pd.DataFrame:
    """One row per trade: dates, side, reason and summed bp per unit."""
    cols = ["fly", "entry", "exit", "side", "entry_z", "reason", "sessions", *DAILY_COLUMNS]
    if not trades:
        return pd.DataFrame(columns=cols)
    rows = [
        {
            "fly": t.fly,
            "entry": t.entry,
            "exit": t.exit,
            "side": t.side,
            "entry_z": t.entry_z,
            "reason": t.reason,
            "sessions": len(t.daily) - 1,
            **{c: float(t.daily[c].sum()) for c in DAILY_COLUMNS},
            "session1_gross_bp": float(t.daily["gross_bp"].iloc[1]),
        }
        for t in trades
    ]
    return pd.DataFrame(rows)


def summarize(
    daily: pd.DataFrame, table: pd.DataFrame, shifted: tuple[float, int], eom: pd.Series
) -> dict[str, Any]:
    """Registered metrics and the five development gates (R13) for a daily book and its trades."""
    net = daily["net_bp"]
    info = cards.se_floor(net.to_numpy(dtype=float))
    gross_info = cards.se_floor(daily["gross_bp"].to_numpy(dtype=float))
    idx = pd.DatetimeIndex(list(daily.index))
    spring = (idx >= pd.Timestamp(SPRING_2020[0])) & (idx <= pd.Timestamp(SPRING_2020[1]))
    yearly = net.groupby(idx.year).sum()
    by_year = {int(y): float(v) for y, v in zip(yearly.index, yearly.to_numpy(), strict=True)}
    n = len(table)
    gross = float(table["gross_bp"].mean()) if n else np.nan
    rt = float(table["cost_bp"].mean()) if n else np.nan
    session1 = float(table["session1_gross_bp"].mean()) if n else np.nan
    share = session1 / gross if n and gross > 0 else np.nan
    shifted_mean = shifted[0] / n if n else np.nan
    stressed = float(daily["stress_net_bp"].mean())
    sd = float(net.std(ddof=1))
    corr = float(
        np.corrcoef(net.to_numpy(), eom.reindex(daily.index, fill_value=0).to_numpy())[0, 1]
    )
    years_dev = [by_year.get(y, 0.0) for y in (2018, 2019, 2020)]
    gates = {
        "net_and_t": bool(info.mean_bp > 0 and info.t >= 2.0),
        "regime": bool(sum(v > 0 for v in years_dev) >= 2 and float(net[~spring].sum()) > 0),
        "gross_cost": bool(n > 0 and gross >= 3 * rt),
        "delay_and_session_one": bool(shifted_mean > 0 and isfinite(share) and share <= 0.5),
        "stressed_cost": bool(stressed > 0),
    }
    best5 = float(net.sort_values(ascending=False).iloc[5:].sum()) if len(net) > 5 else np.nan
    k = max(1, int(np.ceil(0.01 * n))) if n else 0
    without_top = (
        float(table["net_bp"].sort_values(ascending=False).iloc[k:].sum()) if n else np.nan
    )
    total = float(net.sum())
    return {
        "trades": n,
        "sessions": len(daily),
        "active_sessions": int((daily["cost_bp"].ne(0) | daily["gross_bp"].ne(0)).sum()),
        "net_daily_bp": info.mean_bp,
        "net_daily_t_floored": info.t,
        "net_iid_se_bp": info.iid_se_bp,
        "net_nw10_se_bp": info.nw10_se_bp,
        "net_nw21_se_bp": info.nw21_se_bp,
        "gross_daily_t_floored": gross_info.t,
        "sharpe_annual": float(net.mean() / sd * sqrt(252)) if sd > 0 else np.nan,
        "usd_per_day": info.mean_bp * UNIT_USD,
        "net_total_bp": total,
        "net_bp_per_trade": float(table["net_bp"].mean()) if n else np.nan,
        "gross_bp_per_trade": gross,
        "round_trip_bp_per_trade": rt,
        "gross_over_round_trip": gross / rt if n and rt > 0 else np.nan,
        "net_by_year_bp": by_year,
        "net_ex_march_april_2020_bp": float(net[~spring].sum()),
        "shifted_gross_bp_per_trade": shifted_mean,
        "shifted_trades": shifted[1],
        "session1_gross_bp_per_trade": session1,
        "session1_share": share,
        "stress_net_daily_bp": stressed,
        "corr_eom1": corr,
        "best_day_share_of_net": float(net.max() / total) if total > 0 else np.nan,
        "net_without_best_5_days_bp": best5,
        "net_without_best_1pct_trades_bp": without_top,
        "underpowered": n < MIN_TRADES,
        "gates": gates,
        "passes_l0": all(gates.values()) and n >= MIN_TRADES,
        "book_track_flag": bool(
            not gates["net_and_t"]
            and info.mean_bp > 0
            and info.t >= 1.0
            and all(v for g, v in gates.items() if g != "net_and_t")
            and abs(corr) < 0.3
        ),
    }


def side_split(table: pd.DataFrame) -> dict[str, dict[str, float | int]]:
    """Long-fly-yield (side +1) against short-fly-yield (side -1) trade statistics."""
    out: dict[str, dict[str, float | int]] = {}
    for label, side in (("long_fly", 1), ("short_fly", -1)):
        part = table.loc[table["side"].eq(side)]
        out[label] = {
            "trades": len(part),
            "gross_bp_per_trade": float(part["gross_bp"].mean()) if len(part) else 0.0,
            "net_bp_per_trade": float(part["net_bp"].mean()) if len(part) else 0.0,
            "net_total_bp": float(part["net_bp"].sum()),
        }
    return out


def exposure(daily_gross: pd.Series, level_bp: pd.Series, slope_bp: pd.Series) -> dict[str, float]:
    """OLS betas of daily gross on level (ZN yield change) and slope (ZT minus ZN), active days."""
    frame = pd.concat([daily_gross, level_bp, slope_bp], axis=1, keys=["y", "lvl", "slp"]).dropna()
    frame = frame.loc[frame["y"].ne(0)]
    if len(frame) < 10:
        return {"level_beta": np.nan, "slope_beta": np.nan, "r2": np.nan, "days": len(frame)}
    x = np.column_stack([np.ones(len(frame)), frame["lvl"], frame["slp"]])
    beta, *_ = np.linalg.lstsq(x, frame["y"].to_numpy(), rcond=None)
    resid = frame["y"].to_numpy() - x @ beta
    r2 = 1 - float(resid @ resid) / float(((frame["y"] - frame["y"].mean()) ** 2).sum())
    return {
        "level_beta": float(beta[1]),
        "slope_beta": float(beta[2]),
        "r2": r2,
        "days": len(frame),
    }


# ------------------------------------------------------------------------------ inputs


def bond_calendar(start: date, end: date) -> frozenset[date]:
    """Bond-market full closes for later windows by the development rule (R2)."""
    if start.year <= 2020:
        dev: frozenset[date] = windows.development_holidays()
        return dev
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    bond_holidays = run_path(str(script))["bond_holidays"]
    base: set[date] = {d for y in range(start.year, end.year + 2) for d in bond_holidays(y)}
    observed = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(start, date(end.year + 1, 1, 10))
        if d.month in (10, 11)
    }
    return frozenset(base | observed)


def read_basis_dv01(lo: date, hi: date) -> pd.DataFrame:
    """Basis v1 CTD futures DV01 rows of sessions lo..hi (never after 2024-12-31)."""
    if hi > LAST_READABLE:
        msg = "basis rows after 2024 are sealed"
        raise ValueError(msg)
    cols = ["root", "session_date", "symbol", "snapshot", "available_at", "futures_dv01_usd"]
    frames = [
        pd.read_parquet(
            basis.BASIS_PATH / f"year={year}" / "part.parquet",
            columns=cols,
            filters=[
                ("session_date", ">=", pd.Timestamp(lo)),
                ("session_date", "<=", pd.Timestamp(hi)),
            ],
        )
        for year in range(lo.year, hi.year + 1)
    ]
    table = pd.concat(frames, ignore_index=True).drop_duplicates(
        ["root", "session_date", "symbol", "snapshot"]
    )
    if table["session_date"].max() > pd.Timestamp(hi):
        msg = "a basis row after the window was read"
        raise AssertionError(msg)
    return table


def eom1_daily(lo: date, hi: date) -> pd.Series:
    """EOM-1 daily net bp from the book ledger, rows dated lo..hi only (R14)."""
    if hi > LAST_READABLE:
        msg = "EOM-1 rows after 2024 are sealed for this screen"
        raise ValueError(msg)
    frame = pd.read_parquet(
        DATA_DIR / "book" / "v1" / "admission_streams.parquet",
        columns=["session_date", "net_bp", "sleeve"],
        filters=[("sleeve", "==", "EOM-1"), ("session_date", ">=", lo), ("session_date", "<=", hi)],
    )
    days = pd.DatetimeIndex(pd.to_datetime(frame["session_date"])).date
    return pd.Series(frame["net_bp"].to_numpy(dtype=float), index=days).groupby(level=0).sum()


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """One window's survey sessions, full sessions, fitted flies and futures marks."""

    sample: str
    sessions: tuple[date, ...]
    full: dict[str, tuple[date, ...]]
    flies: pd.DataFrame
    par: pd.DataFrame
    futures: dict[str, pd.DataFrame]
    dv01_missing: dict[str, int]
    holiday_check: dict[str, Any]
    last_read: dict[str, str]


def load_inputs(sample: str) -> Inputs:
    """Read one window and build fits, flies and causal-DV01 futures marks (no returns)."""
    lo, hi = windows.resolve_range(sample)
    prices = windows.read_cash_prices(sample=sample)
    auctions = windows.read_auction_state(sample=sample)
    holidays = bond_calendar(lo, hi)
    sessions = curve.survey_calendar(prices, sample=sample)
    weekdays = set(pd.bdate_range(sessions[0], sessions[-1]).date)
    missing = sorted(weekdays - set(sessions))
    unexplained = [str(d) for d in missing if d not in holidays]
    morning = marks.read_futures_marks(sample=sample, morning=True)
    moves = marks.morning_moves(morning, sessions)
    survey = curve.survey_universe(prices, auctions, moves, holidays, sample=sample)
    fits = curve.fit_surveys(survey, sessions, sample=sample)
    par = par_curve(fits.fits, sessions)
    flies = pd.concat([fly_bp(par, fly) for fly in FLIES], axis=1)
    futures_raw = marks.read_futures_marks(sample=sample)
    table = read_basis_dv01(lo, hi)
    futures: dict[str, pd.DataFrame] = {}
    dv01_missing: dict[str, int] = {}
    for root in ("ZT", "ZF", "ZN", "UB"):
        frame = futures_raw[root]
        dv01 = causal_ctd_dv01(frame, table, root)
        futures[root] = frame.assign(dv01_bp=dv01)
        dv01_missing[root] = int(dv01.isna().sum())
    session_set = set(sessions)
    full: dict[str, tuple[date, ...]] = {}
    for fly in FLIES:
        ok = set(sessions) - set(windows.EARLY_CLOSES)
        for root in fly.roots:
            f = futures[root]
            good = f.index[np.isfinite(f["mark_px"]) & np.isfinite(f["dv01_bp"])]
            ok &= set(good)
        full[fly.name] = tuple(sorted(ok & session_set))
    return Inputs(
        sample=sample,
        sessions=sessions,
        full=full,
        flies=flies,
        par=par,
        futures=futures,
        dv01_missing=dv01_missing,
        holiday_check={
            "missing_weekdays": len(missing),
            "unexplained_by_calendar": unexplained,
            "calendar_closures_with_survey": sorted(str(d) for d in holidays if d in session_set),
        },
        last_read={
            "fedinvest_prices": str(max(sessions)),
            "futures_15_30_marks": str(max(max(f.index) for f in futures_raw.values())),
            "basis_v1": str(pd.Timestamp(table["session_date"].max()).date()),
            "auctions": str(pd.DatetimeIndex(auctions["auction_date"]).max().date()),
        },
    )


# ------------------------------------------------------------------------------ window run


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowResult:
    """All books and statistics of one window."""

    books: dict[str, Book]
    tables: dict[str, pd.DataFrame]
    summary: dict[str, Any]


def round_trips(costs: Mapping[str, desk_cost.DeskCost]) -> dict[str, float]:
    """Round trip per fly in bp per unit, before any return (R11)."""
    return {fly.name: float(2 * order_cost_units(fly, costs).sum()) for fly in FLIES}


def run_window(inputs: Inputs, costs: Mapping[str, desk_cost.DeskCost]) -> WindowResult:
    """Run both flies and the pooled H1 book on one window."""
    lo, hi = windows.resolve_range(inputs.sample)
    eom = eom1_daily(lo, hi)
    books: dict[str, Book] = {}
    tables: dict[str, pd.DataFrame] = {}
    summary: dict[str, Any] = {}
    shifted_total, shifted_n = 0.0, 0
    for fly in FLIES:
        legc = order_cost_units(fly, costs)
        z = rolling_z(inputs.flies[fly.name])
        full = inputs.full[fly.name]
        book = run_fly(
            fly, z, sessions=inputs.sessions, full=full, futures=inputs.futures, leg_costs=legc
        )
        shifted = shifted_gross(
            fly, book, sessions=inputs.sessions, full=full, futures=inputs.futures, leg_costs=legc
        )
        shifted_total += shifted[0]
        shifted_n += shifted[1]
        table = trade_table(book.trades)
        books[fly.name], tables[fly.name] = book, table
        stats = summarize(book.daily, table, shifted, eom)
        stats["by_side"] = side_split(table)
        stats["exit_reasons"] = {str(k): int(v) for k, v in table["reason"].value_counts().items()}
        stats["skipped_entries"] = book.skipped
        stats["mean_hold_sessions"] = float(table["sessions"].mean()) if len(table) else 0.0
        summary[fly.name] = stats
    pooled_daily = books[FLIES[0].name].daily + books[FLIES[1].name].daily
    pooled_table = pd.concat(list(tables.values()), ignore_index=True)
    pooled = summarize(pooled_daily, pooled_table, (shifted_total, shifted_n), eom)
    pooled["by_side"] = side_split(pooled_table)
    pooled["corr_between_flies"] = float(
        np.corrcoef(books[FLIES[0].name].daily["net_bp"], books[FLIES[1].name].daily["net_bp"])[
            0, 1
        ]
    )
    summary["pooled"] = pooled
    zn = inputs.futures["ZN"]
    zt = inputs.futures["ZT"]
    level = (-daily_leg_bp(zn)).reindex(list(inputs.sessions))
    slope = (-daily_leg_bp(zt) + daily_leg_bp(zn)).reindex(list(inputs.sessions))
    summary["pooled"]["exposure"] = exposure(pooled_daily["gross_bp"], level, slope)
    for fly in FLIES:
        fut_fly = futures_fly_change(fly, inputs.futures, inputs.sessions)
        cash_change = inputs.flies[fly.name].diff()
        both = pd.concat([cash_change, fut_fly], axis=1).dropna()
        summary[fly.name]["corr_cash_vs_futures_fly_change"] = float(
            both.iloc[:, 0].corr(both.iloc[:, 1])
        )
        summary[fly.name]["exposure"] = exposure(books[fly.name].daily["gross_bp"], level, slope)
    return WindowResult(books=books, tables=tables, summary=summary)


def event_paths(inputs: Inputs, tables: Mapping[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Mean cumulative cash fly and futures fly change in trade direction, sessions -10..+15."""
    sessions = list(inputs.sessions)
    out: dict[str, pd.DataFrame] = {}
    for fly in FLIES:
        fut_level = futures_fly_change(fly, inputs.futures, sessions).fillna(0).cumsum()
        cash = inputs.flies[fly.name]
        rows = []
        table = tables[fly.name]
        for entry, side in zip(table["entry"], table["side"], strict=True):
            i = sessions.index(entry)
            if i - 10 < 0 or i + 15 >= len(sessions):
                continue
            span = range(i - 10, i + 16)
            # trade direction: P&L sign = side x fly change; centre at the entry session
            rows.append(
                {
                    "cash": [side * (cash.iloc[k] - cash.iloc[i]) for k in span],
                    "futures": [side * (fut_level.iloc[k] - fut_level.iloc[i]) for k in span],
                }
            )
        offsets = list(range(-10, 16))
        out[fly.name] = pd.DataFrame(
            {
                "offset": offsets,
                "cash_bp": np.nanmean([r["cash"] for r in rows], axis=0) if rows else np.nan,
                "futures_bp": np.nanmean([r["futures"] for r in rows], axis=0) if rows else np.nan,
                "n": len(rows),
            }
        )
    return out


# ------------------------------------------------------------------------------ output


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if isfinite(float(value)) else None
    return value


def trial_rows(sample: str, summary: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl records (no nulls: non-finite metrics are skipped)."""
    rows: list[dict[str, Any]] = []
    metrics = (
        ("net_bp_per_trade", "bp", "trades"),
        ("gross_bp_per_trade", "bp", "trades"),
        ("round_trip_bp_per_trade", "bp", "trades"),
        ("net_daily_bp", "bp", "sessions"),
        ("net_daily_t_floored", "t", "sessions"),
        ("gross_daily_t_floored", "t", "sessions"),
        ("gross_over_round_trip", "ratio", "trades"),
        ("sharpe_annual", "ratio", "sessions"),
        ("usd_per_day", "usd", "sessions"),
        ("stress_net_daily_bp", "bp", "sessions"),
        ("corr_eom1", "corr", "sessions"),
    )
    for key, stats in summary.items():
        cid = H1_ID if key == "pooled" else f"FLYCASH-1/D/{key}"
        note = "H1 pooled two-fly book" if key == "pooled" else f"diagnostic: fly {key} alone"
        verdict = "passes L0" if stats["passes_l0"] else "fails L0"
        failed = [g for g, ok in stats["gates"].items() if not ok]
        for metric, unit, nkey in metrics:
            value = stats[metric]
            if value is None or not isfinite(float(value)):
                continue
            name = metric.replace("net_daily_t_floored", "net_t_floored").replace(
                "gross_daily_t_floored", "gross_t_floored"
            )
            if metric.startswith("gross"):
                name = f"gross_{name.removeprefix('gross_')}"
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": name,
                    "value": float(value),
                    "unit": unit,
                    "n_obs": int(stats[nkey]),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": f"{note}; {verdict}; failed gates: {', '.join(failed) or 'none'}",
                }
            )
    return rows


def figures(results: Mapping[str, WindowResult], paths: Mapping[str, pd.DataFrame]) -> list[str]:
    """Fig 1: cumulative pooled and per-fly net by window. Fig 2: development event paths."""
    fig = Figure(figsize=(10, 4.5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(1, 1, 1)
    offset = 0.0
    for sample, res in results.items():
        pooled = res.books[FLIES[0].name].daily["net_bp"] + res.books[FLIES[1].name].daily["net_bp"]
        idx = pd.DatetimeIndex(list(pooled.index))
        ax.plot(idx, offset + pooled.cumsum(), label=f"pooled H1 ({sample})", lw=1.6)
        for fly in FLIES:
            series = res.books[fly.name].daily["net_bp"].cumsum() + offset
            ax.plot(idx, series, lw=0.8, alpha=0.7, label=f"{fly.name} ({sample})")
        offset += float(pooled.sum())
    ax.axhline(0, color="grey", lw=0.5)
    ax.set_ylabel("cumulative net, fly bp per unit (USD 3k/bp)")
    ax.set_title("FLYCASH-1 H1: cumulative net after desk-v1")
    ax.legend(fontsize=7, ncol=2)
    names = ["fig1_cumulative_net.png"]
    fig.savefig(OUT / names[0], dpi=120, bbox_inches="tight")
    fig2 = Figure(figsize=(10, 4))
    FigureCanvasAgg(fig2)
    for k, fly in enumerate(FLIES, start=1):
        ax2 = fig2.add_subplot(1, 2, k)
        path = paths[fly.name]
        ax2.plot(path["offset"], path["cash_bp"], label="cash fitted fly")
        ax2.plot(path["offset"], path["futures_bp"], label="futures fly (15:30)")
        ax2.axvline(0, color="grey", lw=0.5)
        ax2.axhline(0, color="grey", lw=0.5)
        n = int(path["n"].iloc[0])
        ax2.set_title(f"{fly.name}: change in trade direction (n={n})")
        ax2.set_xlabel("survey sessions from entry")
        ax2.set_ylabel("bp (positive = trade earns)")
        ax2.legend(fontsize=7)
    names.append("fig2_event_paths_development.png")
    fig2.savefig(OUT / names[1], dpi=120, bbox_inches="tight")
    return names


def main() -> int:
    """Run development; read validation and recent only after a development L0 pass."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    costs = desk_cost.load()
    rts = round_trips(costs)
    results_path = OUT / "results.json"
    record: dict[str, Any] = {
        "card": "K2 FLYCASH-1",
        "candidate_id": H1_ID,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
        "round_trip_bp_per_unit_before_returns": rts,
    }
    results_path.write_text(json.dumps(_clean(record), indent=2) + "\n")
    dev_inputs = load_inputs("development")
    dev = run_window(dev_inputs, costs)
    results: dict[str, WindowResult] = {"development": dev}
    record["inputs"] = {
        "development": {
            "sessions": len(dev_inputs.sessions),
            "full_sessions": {k: len(v) for k, v in dev_inputs.full.items()},
            "dv01_missing_sessions": dev_inputs.dv01_missing,
            "holiday_check": dev_inputs.holiday_check,
            "last_read": dev_inputs.last_read,
            "par_yield_mean_pct": dev_inputs.par.mean().to_dict(),
            "fly_mean_sd_bp": {
                c: [float(dev_inputs.flies[c].mean()), float(dev_inputs.flies[c].std())]
                for c in dev_inputs.flies
            },
        }
    }
    record["development"] = dev.summary
    passed = bool(dev.summary["pooled"]["passes_l0"])
    record["development_passes_l0"] = passed
    trials = trial_rows("development", dev.summary, code)
    if passed:
        for sample in ("validation", "recent"):
            inputs = load_inputs(sample)
            res = run_window(inputs, costs)
            results[sample] = res
            record[sample] = res.summary
            record["inputs"][sample] = {
                "sessions": len(inputs.sessions),
                "dv01_missing_sessions": inputs.dv01_missing,
                "holiday_check": inputs.holiday_check,
                "last_read": inputs.last_read,
            }
            trials += trial_rows(sample, res.summary, code)
    else:
        record["validation"] = "not read: development fails L0"
        record["recent"] = "not read: development fails L0"
    paths = event_paths(dev_inputs, dev.tables)
    record["development_event_paths"] = {
        k: v.round(4).to_dict(orient="list") for k, v in paths.items()
    }
    trades_all = pd.concat(
        [t.assign(sample=s) for s, r in results.items() for t in r.tables.values()],
        ignore_index=True,
    )
    by_year = trades_all.assign(year=pd.DatetimeIndex(trades_all["entry"]).year).groupby(
        ["fly", "year"]
    )
    record["trades_by_entry_year"] = {
        f"{fly} {year}": {
            "trades": len(g),
            "net_bp_per_trade": float(g["net_bp"].mean()),
            "gross_bp_per_trade": float(g["gross_bp"].mean()),
        }
        for (fly, year), g in by_year
    }
    record["figures"] = figures(results, paths)
    results_path.write_text(json.dumps(_clean(record), indent=2) + "\n")
    with (OUT / "trials.jsonl").open("w", encoding="utf-8") as sink:
        for row in trials:
            sink.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
