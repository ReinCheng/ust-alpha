"""L0 batch 20 screen (Claude agent R): futures cards E9 COUPON15-1 and E10 SLOPEPOOL-1.

Cards: ``research/signals/L0/batch_2026-12-08_b20_flows.md`` (binding, "Futures cards E9-E10"):
harness ``ustalpha.screen`` (development 2010-06-07..2018-12-31, validation 2019-2022, 2023+
sealed), ``desk-v1`` at USD 3k DV01 per leg, L0 gates and book admission as batch 16
(``research/signals/L0/batch_2026-12-07_b16_sleeves.md``, "The sleeve track"). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b20r/screen_b20r.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter). Each variant reads development and validation once
through ``run_card``; nothing dated 2023-01-01 or later is read (the harness refuses it).

Rulings (written 2026-12-08 before any return of these cards was computed)
----------------------------------------------------------------------------
Common
- R1 Hold clock. "From the 15:00 mark of session X to the 15:00 mark of session Y" = the
  position is held after the marks of X .. Y-1 (it earns the returns into X+1 .. Y) and is flat
  after Y's mark. Targets of calendar rules use date labels: the position held after session s's
  mark is the decision labelled with the previous marked session (known by 24:00 New York of that
  day, executed at s's mark by the harness).
- R2 Sessions are the harness's marked sessions (``marks.session_calendar``, a 14:00-14:59 New
  York bar of the front contract). ZT, ZF, ZN and ZB have identical marked calendars 2010-2022
  (checked on dates only, before any return).
- R3 Events whose entry and exit do not both fall inside the window's marked sessions are
  dropped (no result depends on an unexecuted half).
- R4 Trades, round trips, NW t, L0 gates, book admission and the EOM-1 correlation are the
  harness's. H1 alone decides a card; secondaries get Holm inside the card over {H1, S1(, S2)}
  (two-sided normal p of the daily net NW t, per window) and are never admitted on their own.
- R5 Candidate ids ``COUPON15-1/H1/zn``, ``COUPON15-1/S1/allmonths``, ``COUPON15-1/S2/zb``,
  ``SLOPEPOOL-1/H1/lb63``, ``SLOPEPOOL-1/S1/lb126``; run id ``claude-r0-20261208``.

E9 COUPON15-1
- R6 Payment session P of month m = the first marked session dated on or after the 15th of m
  (the card: "if the 15th is not a session, the next session"). Entry = the 3rd marked session
  dated strictly before the 15th; since no marked session lies between the 15th and P, this is
  also the 3rd session before P. Held after the marks of entry, entry+1, entry+2 (three returns),
  flat after P's mark. Weekend 15ths move to Monday; the four federal-holiday 15ths of 2010-2022
  (2010-02-15, 2016-02-15, 2021-02-15 Presidents Day; 2018-01-15 Martin Luther King Day) have no
  mark and move to the next session. The run compares P with the first bond-market business day
  (weekday, not a US federal holiday) on or after the 15th, the actual payment date.
- R6a (amendment, 2026-12-08, written after the date check above failed and before any return was
  viewed): one 15th is a Fedwire business day without a CME session, 2022-04-15 (Good Friday,
  S1 only). The card's text decides: P = the next session (2022-04-18). Mismatches are recorded in
  ``results.json`` (``payment_rule``), not raised.
- R7 H1: +1 ZN, refunding months (February, May, August, November). S1: +1 ZN, every month. S2:
  +1 ZB, refunding months. Front contract rolled by the harness (mid-month holds are never in the
  roll week).
- R8 Diagnostic (not a variant): the event-time path, mean cumulative long return of ZN and ZB
  from 10 sessions before P to 5 sessions after it, refunding versus other months, per window.

E10 SLOPEPOOL-1
- R9 Curves (short, long): ZT/ZF, ZF/ZN, ZN/ZB, ZT/ZN. Daily spread change of a curve on
  session s = dy_long(s) - dy_short(s), with dy the harness's futures yield change from 15:00
  mark to 15:00 mark (``dy_bp``: same contract, GSW-CTD DV01 dated before the session; positive =
  yields up). No yield level is needed and no roll jump enters.
- R10 The 63-session change in the curve's yield spread at session s = the sum of the curve's
  daily spread changes over the 63 marked sessions ending at s (s included), each leg's missing
  change (first row, roll gap) counted as zero. Signal = sign of that change: steepened (> 0) ->
  steepener = long the short-tenor future, short the long-tenor future (+u, -u); flattened (< 0)
  -> flattener (-u, +u); exactly zero -> flat. A leg's P&L per unit is then the realised spread
  change in the signal's direction.
- R11 Ex-ante risk of a curve at s = the sample standard deviation (ddof 1) of its daily spread
  changes over the 60 marked sessions ending at s, sessions where either leg's change is missing
  excluded, at least 50 valid. Equal risk: curve units u_i = (1/sigma_i) / mean_j(1/sigma_j), so
  every curve carries the same ex-ante daily risk and the four curves average 1 unit (USD 3k DV01)
  per leg; the book's size does not drift with the level of volatility (no volatility target is in
  the card). If any curve's change or sigma is undefined at a decision, the whole book is flat.
- R12 Weekly rebalance on Fridays: the rebalance session is the last marked session of each
  calendar (ISO) week, the Friday unless Friday has no mark (Good Friday, the day after
  Thanksgiving, a vendor gap), then the last marked session before it in that week. The decision
  uses marks through the marked session before the rebalance session (date label) and trades at
  the rebalance session's 15:00 mark; units are held constant until the next rebalance (signs and
  sizes both reset weekly). Decisions dated before a window start collapse onto its first mark
  (harness).
- R13 H1 = the equal-risk sum of the four curves with lookback 63; S1 the same with 126. The
  vol window is 60 in both. Each curve's legs are separate harness legs (eight legs, no netting
  of ZT, ZF or ZN across curves): every curve pays its own orders, which is the conservative
  cost. Harness trades are runs of a constant sign vector over all eight legs; per-curve runs,
  steepener versus flattener and the level beta (daily gross on ZN's daily long return) are
  reported beside them as diagnostics of the same positions.
"""

import bisect
import json
import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.screen import (
    CardResult,
    LegSpec,
    Window,
    dumps_rows,
    marks,
    run_card,
    treasury,
)
from ustalpha.screen.verdict import newey_west_t

LOG = logging.getLogger(__name__)
HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
REFUNDING_MONTHS: Final = (2, 5, 8, 11)
ALL_MONTHS: Final = tuple(range(1, 13))
COUPON_DAY: Final = 15
ENTRY_LAG: Final = 3
CURVES: Final[tuple[tuple[str, str], ...]] = (
    ("ZT", "ZF"),
    ("ZF", "ZN"),
    ("ZN", "ZB"),
    ("ZT", "ZN"),
)
CURVE_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
VOL_WINDOW: Final = 60
VOL_MIN_OBS: Final = 50
PATH_BEFORE: Final = 10
PATH_AFTER: Final = 5
COLORS: Final = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")

type Interval = tuple[date, date]  # (entry session, exit session): held after entry..exit-1
type SignalFn = Callable[[Window], pd.DataFrame]


# ------------------------------------------------------------------ calendar helpers (pure)


def nth_before(cal: Sequence[date], day: date, k: int) -> date | None:
    """The k-th session of ``cal`` dated strictly before ``day`` (k = 1: the last), or None."""
    i = bisect.bisect_left(cal, day) - k
    return cal[i] if 0 <= i < len(cal) else None


def on_or_after(cal: Sequence[date], day: date, k: int = 0) -> date | None:
    """The session of ``cal`` on or after ``day``, then ``k`` sessions later, or None."""
    i = bisect.bisect_left(cal, day) + k
    return cal[i] if 0 <= i < len(cal) else None


def business_day_on_or_after(day: date, holidays: frozenset[date]) -> date:
    """First weekday on or after ``day`` that is not a US federal holiday (payment-date rule)."""
    d = day
    while d.weekday() >= 5 or d in holidays:
        d += timedelta(days=1)
    return d


def federal_holidays(start: date, end: date) -> frozenset[date]:
    """US federal holidays (pandas ``USFederalHolidayCalendar``) between two dates."""
    days = USFederalHolidayCalendar().holidays(pd.Timestamp(start), pd.Timestamp(end))
    return frozenset(d.date() for d in days)


@dataclass(frozen=True, slots=True, kw_only=True)
class CouponEvent:
    """One mid-month payment date on the marked calendar (ruling R6)."""

    month: date  # the 15th
    entry: date  # 3rd marked session strictly before the 15th
    payment: date  # first marked session on or after the 15th (exit mark)


def coupon_events(
    cal: Sequence[date], months: Iterable[int], *, lag: int = ENTRY_LAG
) -> list[CouponEvent]:
    """Mid-month events of ``months`` whose entry and payment sessions both lie in ``cal`` (pure).

    Args:
        cal: marked sessions, ascending.
        months: calendar months (1-12) to trade.
        lag: entry = the ``lag``-th session strictly before the 15th.

    Returns:
        Events in date order (R3: events straddling either end of ``cal`` are dropped).
    """
    if not cal:
        return []
    keep = set(months)
    out: list[CouponEvent] = []
    for year in range(cal[0].year, cal[-1].year + 1):
        for m in sorted(keep):
            fifteenth = date(year, m, COUPON_DAY)
            pay = on_or_after(cal, fifteenth)
            entry = nth_before(cal, fifteenth, lag)
            if pay is None or entry is None or entry < cal[0]:
                continue
            out.append(CouponEvent(month=fifteenth, entry=entry, payment=pay))
    return out


def held_from_intervals(cal: Sequence[date], intervals: Iterable[Interval]) -> pd.Series:
    """1.0 on sessions held after their mark (entry <= s < exit for some interval), else 0.0."""
    days = pd.Index(cal)
    held = np.zeros(len(days), dtype=float)
    pos = {d: i for i, d in enumerate(days)}
    for entry, exit_ in intervals:
        if entry in pos and exit_ in pos and pos[exit_] > pos[entry]:
            held[pos[entry] : pos[exit_]] = 1.0
    return pd.Series(held, index=days)


def to_labels(held: pd.DataFrame) -> pd.DataFrame:
    """Date-labelled target: the position held after session s's mark is labelled s-1 (R1)."""
    days = list(held.index)
    labels = [days[0] - timedelta(days=1), *days[:-1]]
    return pd.DataFrame(held.to_numpy(dtype=float), index=pd.Index(labels), columns=held.columns)


def calendar(w: Window, root: str) -> list[date]:
    """Marked sessions of ``root`` inside the window."""
    return list(marks.session_calendar(w.sample, root=root).index)


# ------------------------------------------------------------------ E9 COUPON15-1


def coupon_target(cal: Sequence[date], months: Iterable[int], root: str) -> pd.DataFrame:
    """Long ``root`` from the mark 3 sessions before the 15th to the payment mark (pure, R6)."""
    events = coupon_events(cal, months)
    held = held_from_intervals(cal, [(e.entry, e.payment) for e in events])
    return to_labels(held.to_frame(root))


def coupon_signal(root: str, months: Sequence[int]) -> SignalFn:
    """E9 signal of one variant."""

    def signal(w: Window) -> pd.DataFrame:
        return coupon_target(calendar(w, root), months, root)

    signal.__name__ = f"coupon15_{root}_{len(months)}"
    return signal


def check_payment_rule(w: Window, months: Sequence[int]) -> dict[str, Any]:
    """R6 and R6a: compare each payment session with the business-day payment date (dates only)."""
    cal = calendar(w, "ZN")
    hol = federal_holidays(date(cal[0].year, 1, 1), date(cal[-1].year, 12, 31))
    events = coupon_events(cal, months)
    shifted: list[str] = []
    mismatch: list[dict[str, str]] = []
    for e in events:
        bday = business_day_on_or_after(e.month, hol)
        if bday != e.payment:
            mismatch.append(
                {"fifteenth": e.month.isoformat(), "session": e.payment.isoformat(),
                 "business_day": bday.isoformat()}
            )  # fmt: skip
        if e.payment != e.month:
            shifted.append(e.month.isoformat())
    return {"events": len(events), "shifted_15ths": shifted, "session_vs_business_day": mismatch}


# ------------------------------------------------------------------ E10 SLOPEPOOL-1


def leg_name(curve: tuple[str, str], root: str) -> str:
    """Harness leg name of one curve's leg, e.g. ``ZTZF_ZT``."""
    return f"{curve[0]}{curve[1]}_{root}"


def curve_legs() -> dict[str, LegSpec]:
    """Eight separate legs, each curve short tenor first (R13)."""
    return {leg_name(c, r): treasury(r) for c in CURVES for r in c}


def spread_frames(dy: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Daily spread changes per curve (pure, R9-R11).

    Args:
        dy: index sessions (ascending), columns the roots, yield change bp from the previous
            mark (NaN = missing).

    Returns:
        ``(filled, strict)``: ``filled`` counts a leg's missing change as zero (for the lookback
        sum); ``strict`` is NaN when either leg is missing (for the volatility).
    """
    filled = pd.DataFrame(
        {f"{s}{lg}": dy[lg].fillna(0.0) - dy[s].fillna(0.0) for s, lg in CURVES}, index=dy.index
    )
    strict = pd.DataFrame({f"{s}{lg}": dy[lg] - dy[s] for s, lg in CURVES}, index=dy.index)
    return filled, strict


def curve_state(dy: pd.DataFrame, lookback: int) -> pd.DataFrame:
    """Signal sign and ex-ante sigma of every curve at every session (pure; value at s uses <= s).

    Returns:
        Columns ``sign_<curve>`` (+1 steepened, -1 flattened, 0 unchanged, NaN undefined) and
        ``sigma_<curve>`` (bp per session, NaN until ``VOL_MIN_OBS`` valid changes).
    """
    filled, strict = spread_frames(dy)
    change = filled.rolling(lookback, min_periods=lookback).sum()
    sigma = strict.rolling(VOL_WINDOW, min_periods=VOL_MIN_OBS).std(ddof=1)
    out = {f"sign_{c}": np.sign(change[c]) for c in change.columns}
    out |= {f"sigma_{c}": sigma[c] for c in sigma.columns}
    return pd.DataFrame(out, index=dy.index)


def curve_units(state: pd.DataFrame) -> pd.DataFrame:
    """Signed equal-risk units per curve (pure, R10-R11); all zero where any curve is undefined."""
    names = [f"{s}{lg}" for s, lg in CURVES]
    sign = state[[f"sign_{c}" for c in names]].to_numpy(dtype=float)
    sigma = state[[f"sigma_{c}" for c in names]].to_numpy(dtype=float)
    ok = np.isfinite(sign).all(axis=1) & np.isfinite(sigma).all(axis=1) & (sigma > 0).all(axis=1)
    inv = np.where(ok[:, None], 1.0 / np.where(ok[:, None], sigma, 1.0), 1.0)
    scale = inv / inv.mean(axis=1, keepdims=True)
    units = np.where(ok[:, None], sign * scale, 0.0)
    return pd.DataFrame(units, index=state.index, columns=names)


def rebalance_labels(sessions: Sequence[date]) -> list[tuple[date, date]]:
    """(label, rebalance) pairs: rebalance = last session of each ISO week, label = session before.

    The first week of ``sessions`` is skipped when its rebalance session is the first session
    (no label before it).
    """
    by_week: dict[tuple[int, int], date] = {}
    for d in sessions:
        iso = d.isocalendar()
        by_week[(iso.year, iso.week)] = d  # ascending: the last session of the week wins
    pos = {d: i for i, d in enumerate(sessions)}
    return [(sessions[pos[r] - 1], r) for r in sorted(by_week.values()) if pos[r] > 0]


def pooled_target(dy: pd.DataFrame, lookback: int) -> pd.DataFrame:
    """E10 weekly target (pure): leg units labelled with the session before each rebalance."""
    units = curve_units(curve_state(dy, lookback))
    pairs = rebalance_labels(list(dy.index))
    labels = [lab for lab, _ in pairs]
    u = units.loc[labels]
    cols: dict[str, np.ndarray] = {}
    for s, lg in CURVES:
        c = f"{s}{lg}"
        cols[leg_name((s, lg), s)] = u[c].to_numpy(dtype=float)
        cols[leg_name((s, lg), lg)] = -u[c].to_numpy(dtype=float)
    return pd.DataFrame(cols, index=pd.Index(labels))


def read_dy(w: Window) -> pd.DataFrame:
    """Futures yield changes (bp, 15:00 to 15:00) of the four roots up to the window's end."""
    m = marks.treasury_marks(list(CURVE_ROOTS), sample=w.sample)
    dy = m.pivot_table(index="session_date", columns="root", values="dy_bp", aggfunc="first")
    dy = dy.reindex(columns=list(CURVE_ROOTS)).sort_index()
    out: pd.DataFrame = dy.loc[[d <= w.end for d in dy.index]]
    return out


def slopepool_signal(lookback: int) -> SignalFn:
    """E10 signal of one variant."""

    def signal(w: Window) -> pd.DataFrame:
        return pooled_target(read_dy(w), lookback)

    signal.__name__ = f"slopepool_lb{lookback}"
    return signal


# ------------------------------------------------------------------ variants and statistics


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated variant of a card."""

    card: str
    role: str
    card_id: str
    signal: SignalFn
    legs: Mapping[str, LegSpec]
    text: str


def variants() -> list[Variant]:
    """Every variant of E9 and E10 (H1 first in each card)."""
    t = treasury
    return [
        Variant(card="E9 COUPON15-1", role="H1", card_id="COUPON15-1/H1/zn",
                signal=coupon_signal("ZN", REFUNDING_MONTHS), legs={"ZN": t("ZN")},
                text="+ZN, mark 3 sessions before the 15th to the payment mark, Feb/May/Aug/Nov"),
        Variant(card="E9 COUPON15-1", role="S1", card_id="COUPON15-1/S1/allmonths",
                signal=coupon_signal("ZN", ALL_MONTHS), legs={"ZN": t("ZN")},
                text="+ZN, mark 3 sessions before the 15th to the payment mark, every month"),
        Variant(card="E9 COUPON15-1", role="S2", card_id="COUPON15-1/S2/zb",
                signal=coupon_signal("ZB", REFUNDING_MONTHS), legs={"ZB": t("ZB")},
                text="+ZB, mark 3 sessions before the 15th to the payment mark, Feb/May/Aug/Nov"),
        Variant(card="E10 SLOPEPOOL-1", role="H1", card_id="SLOPEPOOL-1/H1/lb63",
                signal=slopepool_signal(63), legs=curve_legs(),
                text="equal-risk sum of ZT/ZF, ZF/ZN, ZN/ZB, ZT/ZN, 63-session slope sign, weekly"),
        Variant(card="E10 SLOPEPOOL-1", role="S1", card_id="SLOPEPOOL-1/S1/lb126",
                signal=slopepool_signal(126), legs=curve_legs(),
                text="equal-risk sum of the four curves, 126-session slope momentum, weekly"),
    ]  # fmt: skip


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN p stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def curve_runs(daily: pd.DataFrame, curve: tuple[str, str]) -> dict[str, Any]:
    """Per-curve diagnostics from the harness daily frame (same positions; no prices).

    A run is a maximal stretch of sessions with the same nonzero sign of the curve's short leg.
    Costs at a mark are split between the closing and opening side in proportion to units.
    """
    s_leg, l_leg = leg_name(curve, curve[0]), leg_name(curve, curve[1])
    u = daily[f"units_{s_leg}"].to_numpy(dtype=float)
    prev = np.r_[0.0, u[:-1]]
    gross = (daily[f"gross_bp_{s_leg}"] + daily[f"gross_bp_{l_leg}"]).to_numpy(dtype=float)
    cost = (daily[f"cost_bp_{s_leg}"] + daily[f"cost_bp_{l_leg}"]).to_numpy(dtype=float)
    net = gross - cost
    sign, prev_sign = np.sign(u), np.sign(prev)
    denom = np.abs(prev) + np.abs(u)
    close = np.divide(np.abs(prev), denom, out=np.zeros(len(u)), where=denom > 0)
    close = np.where(prev_sign == sign, 0.0, close)  # same side: the whole cost is the new side's
    side_net: dict[str, float] = {}
    side_gross: dict[str, float] = {}
    for k, name in ((1.0, "steepener"), (-1.0, "flattener")):
        g = float(gross[prev_sign == k].sum())
        c = float((cost * (1.0 - close))[sign == k].sum() + (cost * close)[prev_sign == k].sum())
        side_gross[name] = g
        side_net[name] = g - c
    starts = (sign != 0) & (sign != np.r_[0.0, sign[:-1]])
    days_held = {
        k: int((np.sign(prev) == v).sum()) for k, v in (("steepener", 1), ("flattener", -1))
    }
    return {
        "runs": int(starts.sum()),
        "runs_steepener": int((starts & (sign > 0)).sum()),
        "runs_flattener": int((starts & (sign < 0)).sum()),
        "sessions_held": days_held,
        "gross_sum_bp": float(gross.sum()),
        "cost_sum_bp": float(cost.sum()),
        "net_sum_bp": float(net.sum()),
        "net_per_run_bp": float(net.sum() / starts.sum()) if starts.sum() else None,
        "gross_per_run_bp": float(gross.sum() / starts.sum()) if starts.sum() else None,
        "net_nw_t": newey_west_t(net),
        "mean_abs_units": float(np.abs(u[u != 0]).mean()) if (u != 0).any() else None,
        "max_abs_units": float(np.abs(u).max()),
        "gross_by_side_bp": side_gross,
        "net_by_side_bp": side_net,
    }


def level_beta(daily: pd.DataFrame, zn_ret: pd.Series) -> dict[str, float]:
    """OLS beta and correlation of the daily gross on ZN's daily long return (yield bp)."""
    j = pd.concat([daily["gross_bp"].rename("g"), zn_ret.rename("z")], axis=1, join="inner")
    j = j.dropna()
    var = float(j["z"].var())
    beta = float(j["g"].cov(j["z"]) / var) if var > 0 else math.nan
    return {"beta": beta, "corr": float(j["g"].corr(j["z"])), "n": len(j)}


def side_split(daily: pd.DataFrame) -> dict[str, Any]:
    """Pooled steepener vs flattener: sum of the four curves' side sums (bp per window)."""
    out: dict[str, dict[str, float]] = {"gross": {}, "net": {}}
    for c in CURVES:
        r = curve_runs(daily, c)
        for side in ("steepener", "flattener"):
            out["gross"][side] = out["gross"].get(side, 0.0) + r["gross_by_side_bp"][side]
            out["net"][side] = out["net"].get(side, 0.0) + r["net_by_side_bp"][side]
    return out


def zn_long_ret(sample: str) -> pd.Series:
    """ZN's daily long return (yield bp per unit) in the sample, by session (diagnostics)."""
    m = marks.treasury_marks(["ZN"], sample=sample)
    return pd.Series(m["long_ret_bp"].to_numpy(dtype=float), index=pd.Index(m["session_date"]))


def event_path(sample: str, root: str, months: Sequence[int]) -> dict[str, Any]:
    """R8: mean cumulative long return of ``root`` from P-10 to P+5 (bp per unit)."""
    from ustalpha.screen.windows import window  # noqa: PLC0415 - local to keep imports flat

    w = window(sample)
    m = marks.treasury_marks([root], sample=sample)
    ret = pd.Series(m["long_ret_bp"].fillna(0.0).to_numpy(dtype=float), index=m["session_date"])
    cal = [d for d in ret.index if w.contains(d)]
    pos = {d: i for i, d in enumerate(ret.index)}
    rows = []
    for e in coupon_events(cal, months):
        i = pos[e.payment]
        if i - PATH_BEFORE < 1 or i + PATH_AFTER >= len(ret):
            continue
        seg = ret.to_numpy()[i - PATH_BEFORE + 1 : i + PATH_AFTER + 1]
        rows.append(np.r_[0.0, np.cumsum(seg)])
    arr = np.array(rows)
    mean = arr.mean(axis=0)
    se = arr.std(axis=0, ddof=1) / math.sqrt(len(arr))
    return {
        "offsets": list(range(-PATH_BEFORE, PATH_AFTER + 1)),
        "mean_cum_bp": mean.tolist(),
        "se_bp": se.tolist(),
        "events": len(arr),
    }


# ------------------------------------------------------------------ the run


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, np.floating | np.integer | np.bool_):
        return _clean(obj.item())
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def holm_rows(
    card: str, items: Sequence[tuple[Variant, CardResult]]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Holm inside one card per window: summary and trial rows (finite values only)."""
    summary: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for sample in ("development", "validation"):
        ps = {v.card_id: two_sided_p(r.results[sample].verdict.nw_t_net) for v, r in items}
        adj = holm(ps)
        summary[sample] = {k: {"p_two_sided": ps[k], "p_holm": adj[k]} for k in ps}
        for v, r in items:
            if not math.isfinite(adj[v.card_id]):
                continue
            rows.append(
                {
                    "candidate_id": v.card_id,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": "holm_p_net",
                    "value": adj[v.card_id],
                    "unit": "p",
                    "n_obs": r.results[sample].verdict.sessions,
                    "cost_id": r.results[sample].verdict.cost_id,
                    "code": r.code,
                    "status": "ok",
                    "note": f"Holm over {len(items)} variants of {card}",
                }
            )
    return summary, rows


def run_all() -> dict[str, Any]:
    """Run every variant on development and validation; write results, trials and figures."""
    from ustalpha.screen.windows import window  # noqa: PLC0415

    results: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    cards: dict[str, list[tuple[Variant, CardResult]]] = {}
    for v in variants():
        LOG.info("running %s", v.card_id)
        res = run_card(v.signal, v.legs, v.card_id, run_id=RUN_ID)
        cards.setdefault(v.card, []).append((v, res))
        rows += res.trial_rows(note=f"b20r {v.role}: {v.text}")
    zn = {s: zn_long_ret(s) for s in ("development", "validation")}
    for card, items in cards.items():
        summary, hrows = holm_rows(card, items)
        rows += hrows
        entry: dict[str, Any] = {"holm": summary, "variants": {}}
        for v, r in items:
            ve: dict[str, Any] = {"role": v.role, "rule": v.text, **r.to_json()}
            if card.startswith("E10"):
                ve["curves"] = {
                    s: {
                        f"{c[0]}/{c[1]}": curve_runs(r.results[s].simulation.daily, c)
                        for c in CURVES
                    }
                    for s in r.results
                }
                ve["side_split"] = {s: side_split(r.results[s].simulation.daily) for s in r.results}
                ve["level_beta_zn"] = {
                    s: level_beta(r.results[s].simulation.daily, zn[s]) for s in r.results
                }
            entry["variants"][v.card_id] = ve
        results[card] = entry
    results["E9 COUPON15-1"]["payment_rule"] = {
        s: {
            "refunding": check_payment_rule(window(s), REFUNDING_MONTHS),
            "all_months": check_payment_rule(window(s), ALL_MONTHS),
        }
        for s in ("development", "validation")
    }
    paths = {
        f"{root}_{label}_{s}": event_path(s, root, months)
        for root in ("ZN", "ZB")
        for label, months in (
            ("refunding", REFUNDING_MONTHS),
            ("other", tuple(m for m in ALL_MONTHS if m not in REFUNDING_MONTHS)),
        )
        for s in ("development", "validation")
    }
    results["E9 COUPON15-1"]["event_path"] = paths
    results["_meta"] = {
        "run_id": RUN_ID,
        "batch": "research/signals/L0/batch_2026-12-08_b20_flows.md",
        "units": "yield bp per USD 3k DV01 unit; usd_per_day at the target's units",
        "windows": {
            "development": "2010-06-07..2018-12-31",
            "validation": "2019-01-01..2022-12-31",
        },
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text(dumps_rows(rows))
    figures(cards, paths)
    return results


def figures(
    cards: Mapping[str, list[tuple[Variant, CardResult]]], paths: Mapping[str, Mapping[str, Any]]
) -> None:
    """Fig 1: cumulative daily net of every variant. Fig 2: E9 event-time path around the 15th."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    fig, ax = plt.subplots(figsize=(10, 5.5))
    k = 0
    for items in cards.values():
        for v, r in items:
            net = pd.concat([r.dev.simulation.daily["net_bp"], r.val.simulation.daily["net_bp"]])
            lw = 1.4 if v.role == "H1" else 0.9
            x = pd.to_datetime(net.index)
            ax.plot(x, net.cumsum().to_numpy(), lw=lw, color=COLORS[k], label=v.card_id)
            k += 1
    ax.axvline(date(2019, 1, 1), color="#666666", ls="--", lw=0.8)  # type: ignore[arg-type]  # dates are valid x values on a date axis
    ax.axhline(0, color="#191919", lw=0.5)
    ax.grid(alpha=0.2)
    ax.set_title("L0 batch 20 E9-E10: cumulative net (desk-v1), development | validation from 2019")
    ax.set_xlabel("session date")
    ax.set_ylabel("cumulative net, yield bp (USD 3k DV01 units)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=110)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
    for ax, s in zip(axes, ("development", "validation"), strict=True):
        for j, key in enumerate(("ZN_refunding", "ZN_other", "ZB_refunding", "ZB_other")):
            p = paths[f"{key}_{s}"]
            x = np.array(p["offsets"])
            y, se = np.array(p["mean_cum_bp"]), np.array(p["se_bp"])
            ax.plot(
                x, y, color=COLORS[j], lw=1.6, label=f"{key.replace('_', ', ')} ({p['events']})"
            )
            ax.fill_between(x, y - se, y + se, color=COLORS[j], alpha=0.12, lw=0)
        ax.axvspan(-ENTRY_LAG, 0, color="#666666", alpha=0.08)
        ax.axhline(0, color="#191919", lw=0.5)
        ax.grid(alpha=0.2)
        ax.set_title(f"{s}")
        ax.set_xlabel("sessions relative to the payment session P (shaded: H1 hold)")
    axes[0].set_ylabel("mean cumulative long return, yield bp per unit (+/- 1 se)")
    axes[1].legend(fontsize=8)
    fig.suptitle("E9 COUPON15-1: futures around the mid-month payment date (gross, before cost)")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_e9_event_path.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the screen and log a one-line summary per variant."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for card, entry in res.items():
        if card.startswith("_"):
            continue
        for cid, v in entry["variants"].items():
            d, val = v["samples"]["development"], v["samples"]["validation"]
            LOG.info(
                "%s l0=%s book=%s dev t=%s net/day=%s | val t=%s net/day=%s",
                cid, v["l0_passed"], v["book_candidate"], d["nw_t_net"], d["net_per_day_bp"],
                val["nw_t_net"], val["net_per_day_bp"],
            )  # fmt: skip


if __name__ == "__main__":
    main()
