"""L0 batch 21 screen (Claude), card G1 IDXDUR-1: size the month-end trade by the index extension.

Card: ``research/signals/L0/batch_2026-12-08_b21_queue.md`` (binding), section G1. Harness
``ustalpha.screen`` (development 2010-06-07..2018-12-31, validation 2019-2022 for book admission,
2023+ sealed), ``desk-v1`` at USD 3k DV01 per unit, L0 gates and book admission as batch 16
(``research/signals/L0/batch_2026-12-07_b16_sleeves.md``, "The sleeve track"). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b21g1/screen_b21g1.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter).

Rulings (written 2026-12-08 before any return of this card was computed; before them only the
marked-session calendar (dates) and the projected-extension series itself (auction records, no
prices) had been computed)
------------------------------------------------------------------------------------------------
- R1 Projected extension X_m. Universe = nominal fixed-coupon notes and bonds (auction
  ``security_type`` note or bond; TIPS and FRNs out). Par of a CUSIP as of day T = the sum of the
  offering amounts of its tranches (original auction and reopenings) with issue date <= T; buybacks,
  SOMA add-ons and non-competitive extras ignored. Eligible on T: maturity >= T + one calendar year.
  A callable bond counts as called on its first call date (affects only months before 2010; the last
  call date in the data is 2009-11-15). Duration = modified duration at a flat yield equal to the
  coupon, semiannual street convention, compound discounting, settlement = T. Par-weighted mean.
  X_m = D(projected universe as of L_m, valued at L_m) - D(universe as of L_{m-1}, valued at L_m):
  both universes are valued on the same day. Reason: the card's quantity is the jump in index
  duration at the month-end rebalance, which is what index-tracking funds must buy; the month's
  ageing happens to their holdings and to the index alike and needs no trade, and the published
  figures the card asks us to compare with (0.06-0.09 year on average, January 2020 0.07) are this
  same-day number. The literal cross-date difference (ageing included, mean near zero) is reported
  as a diagnostic only.
- R2 L_m = last US federal business day of month m (weekday, not a ``USFederalHolidayCalendar``
  holiday); Treasury issues settle on such days, so every tranche settling in m is in by L_m.
- R3 Decision time = 13:00 New York on the entry session. Entry session = E-3 of the harness
  calendar (``marks.session_calendar`` of the traded root, ``n_to_month_end == 3``). The target row
  is time-stamped 13:00 New York of E-3 (executes at E-3's 15:00 mark) and the exit row 13:00 of E
  (executes at E's mark, flat). Months before the harness calendar starts (2010-06-08), used only
  inside trailing medians, take E-3 on the federal business-day calendar.
- R4 Causality. A tranche enters the projected universe only if its auction result was public at
  or before the decision time: ``results_at_utc`` (competitive close + 2 minutes); a missing close
  time counts as 23:59 New York of the auction day. An auction on the entry session itself (results
  13:02) is therefore out. The universe as of L_{m-1} uses the same cut-off (a no-op: those
  tranches settled before it). Auction records dated 2023 or later are never loaded.
- R5 Trailing median of month m = median of X_{m-36}..X_{m-1}, each as projected at its own month's
  decision time; at least 24 values or it is undefined. The series starts 2006-01, so every traded
  month has 36. H1 size = clip(X_m / median, 0, 2), held for the whole trade; undefined or
  non-positive median -> size 1 (never happens in these windows).
- R6 S1 size = 1 if X_m > median (strictly), 0 otherwise (undefined median -> 1).
- R7 Trade. The harness EOM proxy (``reference.eom_last3``, used by ``eom1_mtm`` and the admission
  check): +1 unit (USD 3k DV01) of the ZN front contract (harness roll at 15:00 the session before
  the switch), held after the 15:00 marks of E-3, E-2 and E-1 and flat at E's mark, E = the last
  marked session of the month. The card's text says ZF; the harness proxy, the registered EOM-1 H1
  and the book's admitted sleeve (ledger v1.1) are ZN. ZN decides. The three rules on ZF are a
  sensitivity (ids ``...zf``), never deciding. B0 = the unsized proxy on the same calendar; the
  run checks that B0's daily net equals ``eom1_mtm`` exactly.
- R8 Costs. Decision: the harness's desk-v1, one order of u units costing u times the per-unit
  cost of a USD 3k order. Stress (reported only): the size-aware desk-v1 cost, u times the per-unit
  cost of a 3u k order (at most 6k DV01, inside the fitted range). Parameters are never written.
- R9 Verdicts. L0 gates (development) and book admission as computed by the harness, for H1, S1
  and B0. The EOM-1 correlation check cannot pass for a resizing of EOM-1 itself; following the
  card's book note, H1 is judged as a replacement sizing: it is a replacement candidate only if it
  passes L0 AND its development Sharpe and NW t both exceed B0's AND its validation Sharpe is not
  below B0's. S1 is reported with Holm over {H1, S1} per window and never decides.
- R10 Diagnostics (descriptive): X by year and month type (refunding = Feb, May, Aug, Nov; quarter
  end = Mar, Jun, Sep, Dec; other); B0 month net and gross against X (Pearson, Spearman, OLS slope
  with HC1 t); B0 per trade in months above and at-or-below the trailing median (the card's
  bottom-half P&L) and by month type; a same-risk paired difference (H1 daily net rescaled to B0's
  daily sd in the window, minus B0, NW t; in-sample scaling); the realised extension (every auction
  settling by L_m) against the projected one; tranches cut off by R4.
- R11 Statistics are the harness's (NW lag 10, Sharpe on 252 sessions, USD/day = mean daily net x
  3000 at the rule's own sizes). Run id ``claude-r0-20261208``.
"""

import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.data import cash

LOG = logging.getLogger(__name__)
HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r0-20261208"
DECISION_TIME: Final = time(13, 0)  # New York, on the entry session (R3)
ENTRY_N_TO_END: Final = 3  # entry at the mark of E-3 (harness EOM proxy)
MEDIAN_MONTHS: Final = 36
MEDIAN_MIN: Final = 24
SIZE_CAP: Final = 2.0
HISTORY_START: Final = (2006, 1)  # first month of the extension series (R7)
SEAL: Final = date(2023, 1, 1)
NOMINAL_TYPES: Final = ("note", "bond")

type FloatArray = npt.NDArray[np.float64]
type Month = tuple[int, int]


# ------------------------------------------------------------------ calendar (pure)


@cache
def federal_holidays() -> frozenset[date]:
    """US federal holidays 2000-2030 (pandas ``USFederalHolidayCalendar``)."""
    days = USFederalHolidayCalendar().holidays(
        pd.Timestamp("2000-01-01"), pd.Timestamp("2030-12-31")
    )
    return frozenset(d.date() for d in days)


def business_days(year: int, month: int) -> list[date]:
    """Weekdays of the month that are not US federal holidays (R2)."""
    first = date(year, month, 1)
    last = (pd.Timestamp(first) + pd.offsets.MonthEnd(0)).date()
    hol = federal_holidays()
    return [d.date() for d in pd.bdate_range(first, last) if d.date() not in hol]


def last_business_day(year: int, month: int) -> date:
    """Last federal business day of the month: the as-of date of the month's universe (R2)."""
    return business_days(year, month)[-1]


def prev_month(m: Month) -> Month:
    """The calendar month before ``m``."""
    y, mo = m
    return (y - 1, 12) if mo == 1 else (y, mo - 1)


def months_between(first: Month, last: Month) -> list[Month]:
    """Consecutive calendar months ``first..last`` inclusive."""
    out: list[Month] = []
    y, mo = first
    while (y, mo) <= last:
        out.append((y, mo))
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return out


def decision_at(day: date) -> pd.Timestamp:
    """13:00 New York on ``day`` as a tz-aware UTC timestamp (R3)."""
    return pd.Timestamp(datetime.combine(day, DECISION_TIME, tzinfo=NY)).tz_convert("UTC")


def fallback_entry_day(year: int, month: int) -> date:
    """E-3 on the federal business-day calendar (months without a harness calendar, R3)."""
    days = business_days(year, month)
    return days[-1 - ENTRY_N_TO_END]


# ------------------------------------------------------------------ universe and duration (pure)


def tranches(auctions: pd.DataFrame) -> pd.DataFrame:
    """Nominal fixed-coupon note and bond auctions (each original issue or reopening), R1.

    Returns:
        ``cusip``, ``issue_date`` (settlement of this tranche, date), ``maturity`` (date),
        ``coupon_pct``, ``par_usd`` (offering amount), ``call_date`` (date or None),
        ``results_at`` (tz-aware UTC: when the auction result was public; a missing close time
        counts as 23:59 New York of the auction day, R4).
    """
    a = auctions.loc[auctions["security_type"].isin(NOMINAL_TYPES)]
    missing = a[["issue_date", "maturity", "coupon_pct", "offering_amt_usd"]].isna().any(axis=1)
    if missing.any():
        msg = f"{int(missing.sum())} nominal auctions lack issue date, maturity, coupon or amount"
        raise ValueError(msg)
    late = (
        (a["auction_date"] + pd.Timedelta(hours=23, minutes=59))
        .dt.tz_localize(NY)
        .dt.tz_convert("UTC")
    )
    results = a["results_at_utc"].where(a["results_at_utc"].notna(), late)
    out = pd.DataFrame(
        {
            "cusip": a["cusip"].astype(str).to_numpy(),
            "issue_date": [d.date() for d in a["issue_date"]],
            "maturity": [d.date() for d in a["maturity"]],
            "coupon_pct": a["coupon_pct"].to_numpy(dtype=float),
            "par_usd": a["offering_amt_usd"].to_numpy(dtype=float),
            "call_date": [None if pd.isna(d) else d.date() for d in a["call_date"]],
            "results_at": pd.DatetimeIndex(results).tz_convert("UTC"),
        }
    )
    return out.sort_values(["issue_date", "cusip"], ignore_index=True)


def universe(tr: pd.DataFrame, as_of: date, known_by: pd.Timestamp | None = None) -> pd.DataFrame:
    """Index-eligible universe as of ``as_of`` from the tranches public by ``known_by`` (R1).

    A tranche counts when it has settled (``issue_date <= as_of``) and, if ``known_by`` is given,
    its auction result was public at or before ``known_by``. Par = sum of the counted tranches'
    offering amounts. Eligible: at least one year to maturity (``maturity >= as_of + 1 year``);
    a callable bond whose first call date is on or before ``as_of`` is treated as called.

    Returns:
        One row per CUSIP: ``cusip``, ``par_usd``, ``coupon_pct``, ``maturity``.
    """
    keep = np.array([d <= as_of for d in tr["issue_date"]], dtype=bool)
    if known_by is not None:
        keep &= (tr["results_at"] <= known_by).to_numpy()
    t = tr.loc[keep]
    if t.empty:
        return pd.DataFrame(columns=["cusip", "par_usd", "coupon_pct", "maturity"])
    g = t.groupby("cusip", sort=True)
    u = pd.DataFrame(
        {
            "par_usd": g["par_usd"].sum(),
            "coupon_pct": g["coupon_pct"].first(),
            "maturity": g["maturity"].first(),
            "call_date": g["call_date"].first(),
        }
    ).reset_index()
    horizon = (pd.Timestamp(as_of) + pd.DateOffset(years=1)).date()
    long_enough = np.array([m >= horizon for m in u["maturity"]], dtype=bool)
    not_called = np.array([c is None or c > as_of for c in u["call_date"]], dtype=bool)
    return u.loc[long_enough & not_called, ["cusip", "par_usd", "coupon_pct", "maturity"]]


def modified_duration(
    coupon_pct: FloatArray | Sequence[float], maturity: Sequence[date], settle: date
) -> FloatArray:
    """Modified duration in years at a flat yield equal to the coupon (R1).

    Street convention: semiannual coupons running back from maturity (``cash.coupon_period``),
    cash flow k at ``(w + k)`` half-years with ``w`` the fraction of the current coupon period
    left; compound discounting in every period. Modified = Macaulay / (1 + y/2).
    """
    c = np.asarray(coupon_pct, dtype=float)
    if len(c) == 0:
        return np.zeros(0)
    mat = np.array([np.datetime64(m, "D") for m in maturity])
    stl = np.full(len(c), np.datetime64(settle, "D"))
    if (stl >= mat).any():
        msg = "every security must mature after the settle date"
        raise ValueError(msg)
    prev, nxt, n = cash.coupon_period(stl, mat)
    w = (nxt - stl).astype(float) / (nxt - prev).astype(float)
    y = c / 100.0
    v = 1.0 / (1.0 + y / 2.0)
    k = np.arange(int(n.max()))[None, :]
    alive = k < n[:, None]
    t = w[:, None] + k  # half-years
    cf = np.where(alive, c[:, None] / 2.0, 0.0) + np.where(k == n[:, None] - 1, 100.0, 0.0)
    disc = v[:, None] ** t
    price = (cf * disc).sum(axis=1)
    mac_years = (t * cf * disc).sum(axis=1) / price / 2.0
    return np.asarray(mac_years / (1.0 + y / 2.0), dtype=float)


def par_weighted_duration(u: pd.DataFrame, at: date) -> float:
    """Par-weighted modified duration (years) of universe ``u`` evaluated at ``at``."""
    if u.empty:
        msg = "empty universe"
        raise ValueError(msg)
    md = modified_duration(u["coupon_pct"].to_numpy(dtype=float), list(u["maturity"]), at)
    par = u["par_usd"].to_numpy(dtype=float)
    return float((par * md).sum() / par.sum())


@dataclass(frozen=True, slots=True, kw_only=True)
class Extension:
    """Projected extension of one month (years of modified duration)."""

    month: Month
    prev_end: date
    this_end: date
    decided_at: pd.Timestamp
    d_old_at_prev: float  # returns universe (as of prev_end) at prev_end
    d_old_at_end: float  # same universe aged to this_end
    d_new_at_end: float  # projected universe (as of this_end, known by decided_at) at this_end
    d_full_at_end: float  # universe as of this_end with every auction (diagnostic, not causal)
    n_old: int
    n_new: int
    late_tranches: int  # settle in (prev_end, this_end] but results after decided_at
    late_par_usd: float

    @property
    def projected(self) -> float:
        """R1: composition change at a common date: d_new_at_end - d_old_at_end."""
        return self.d_new_at_end - self.d_old_at_end

    @property
    def literal(self) -> float:
        """Diagnostic: d_new_at_end - d_old_at_prev (includes the month's ageing)."""
        return self.d_new_at_end - self.d_old_at_prev

    @property
    def full(self) -> float:
        """Diagnostic: the realised extension with every auction settling by this_end."""
        return self.d_full_at_end - self.d_old_at_end


def extension(tr: pd.DataFrame, month: Month, decided_at: pd.Timestamp) -> Extension:
    """Projected extension of ``month`` known at ``decided_at`` (R1-R4)."""
    prev_end = last_business_day(*prev_month(month))
    this_end = last_business_day(*month)
    if decided_at.tzinfo is None:
        msg = "decided_at must be tz-aware"
        raise ValueError(msg)
    old = universe(tr, prev_end, known_by=decided_at)
    new = universe(tr, this_end, known_by=decided_at)
    full = universe(tr, this_end)
    settles = np.array([prev_end < d <= this_end for d in tr["issue_date"]], dtype=bool)
    late = settles & (tr["results_at"] > decided_at).to_numpy()
    return Extension(
        month=month,
        prev_end=prev_end,
        this_end=this_end,
        decided_at=decided_at,
        d_old_at_prev=par_weighted_duration(old, prev_end),
        d_old_at_end=par_weighted_duration(old, this_end),
        d_new_at_end=par_weighted_duration(new, this_end),
        d_full_at_end=par_weighted_duration(full, this_end),
        n_old=len(old),
        n_new=len(new),
        late_tranches=int(late.sum()),
        late_par_usd=float(tr.loc[late, "par_usd"].sum()),
    )


def trailing_median(
    x: pd.Series, months: int = MEDIAN_MONTHS, min_obs: int = MEDIAN_MIN
) -> pd.Series:
    """Median of the previous ``months`` values (only earlier months; NaN under ``min_obs``), R5.

    ``x`` must be indexed by consecutive calendar months in order.
    """
    return x.shift(1).rolling(months, min_periods=min_obs).median()


def h1_size(x: pd.Series, med: pd.Series) -> pd.Series:
    """R5: x / trailing median clipped to [0, 2]; 1 where the median is undefined or <= 0."""
    ok = med.notna() & (med > 0)
    raw = (x / med.where(ok)).clip(lower=0.0, upper=SIZE_CAP)
    return raw.where(ok, 1.0)


def s1_size(x: pd.Series, med: pd.Series) -> pd.Series:
    """R6: 1 when x is strictly above the trailing median, else 0; 1 if the median is undefined."""
    return (x > med).astype(float).where(med.notna(), 1.0)


# ------------------------------------------------------------------ targets (pure)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Entry (E-3) and exit (E) sessions of one traded month."""

    month: Month
    entry: date
    exit: date


def month_clocks(cal: pd.DataFrame) -> list[Clock]:
    """Entry and exit sessions per month from a harness session calendar (R3, R7).

    ``cal`` has index ``session_date`` and column ``n_to_month_end``; a month without both an
    E-3 and an E session is skipped.
    """
    entries: dict[Month, date] = {}
    exits: dict[Month, date] = {}
    for d, n in cal["n_to_month_end"].items():
        day = pd.Timestamp(d).date()
        if n == ENTRY_N_TO_END:
            entries[(day.year, day.month)] = day
        elif n == 0:
            exits[(day.year, day.month)] = day
    return [Clock(month=m, entry=entries[m], exit=exits[m]) for m in sorted(entries) if m in exits]


def sized_target(clocks: Sequence[Clock], sizes: Mapping[Month, float], root: str) -> pd.DataFrame:
    """Timestamped target: ``sizes[m]`` from 13:00 of E-3, 0 from 13:00 of E (R3, R7)."""
    idx: list[pd.Timestamp] = []
    vals: list[float] = []
    for c in clocks:
        idx += [decision_at(c.entry), decision_at(c.exit)]
        vals += [float(sizes[c.month]), 0.0]
    index = pd.DatetimeIndex(idx, tz="UTC") if idx else pd.DatetimeIndex([], tz="UTC")
    return pd.DataFrame({root: vals}, index=index).sort_index()


# ------------------------------------------------------------------ data-bound pieces


@cache
def all_tranches(last_day: date) -> pd.DataFrame:
    """Tranches of auctions held on or before ``last_day`` (never 2023+, R4)."""
    if last_day >= SEAL:
        msg = f"auction records are read only before {SEAL}"
        raise ValueError(msg)
    a = cash.auctions()
    return tranches(a.loc[a["auction_date"] <= pd.Timestamp(last_day)])


@cache
def harness_calendar(sample: str, root: str) -> pd.DataFrame:
    """Marked sessions of ``root`` from the first available mark to the sample's end."""
    from ustalpha.screen import marks  # noqa: PLC0415 - data-bound import

    return marks.session_calendar(sample, root=root, start=date(2010, 1, 1))


@cache
def extension_series(sample: str, root: str) -> tuple[Extension, ...]:
    """X_m for every month from ``HISTORY_START`` to the sample's end (R1-R5)."""
    from ustalpha.screen.windows import window  # noqa: PLC0415

    w = window(sample)
    entries = {c.month: c.entry for c in month_clocks(harness_calendar(sample, root))}
    tr = all_tranches(w.end)
    out = []
    for m in months_between(HISTORY_START, (w.end.year, w.end.month)):
        day = entries.get(m, fallback_entry_day(*m))
        out.append(extension(tr, m, decision_at(day)))
    return tuple(out)


def extension_frame(sample: str, root: str) -> pd.DataFrame:
    """Month-indexed frame: projected, literal and full X, trailing median, H1 and S1 sizes."""
    ext = extension_series(sample, root)
    idx = pd.Index([f"{e.month[0]}-{e.month[1]:02d}" for e in ext], name="month")
    f = pd.DataFrame(
        {
            "year": [e.month[0] for e in ext],
            "mon": [e.month[1] for e in ext],
            "projected_yr": [e.projected for e in ext],
            "literal_yr": [e.literal for e in ext],
            "full_yr": [e.full for e in ext],
            "index_duration_yr": [e.d_new_at_end for e in ext],
            "late_tranches": [e.late_tranches for e in ext],
            "late_par_usd": [e.late_par_usd for e in ext],
        },
        index=idx,
    )
    med = trailing_median(f["projected_yr"])
    return f.assign(
        median_yr=med,
        h1_size=h1_size(f["projected_yr"], med),
        s1_size=s1_size(f["projected_yr"], med),
    )


type SignalFn = Callable[[Any], pd.DataFrame]


def make_signal(root: str, rule: str) -> SignalFn:
    """Signal of one rule (``unsized``, ``h1`` or ``s1``) on ``root`` for ``run_card``."""
    if rule not in {"unsized", "h1", "s1"}:
        msg = f"unknown rule {rule!r}"
        raise ValueError(msg)

    def signal(w: Any) -> pd.DataFrame:
        cal = harness_calendar(w.sample, root)
        clocks = [c for c in month_clocks(cal) if w.contains(c.entry)]
        if rule == "unsized":
            sizes = {c.month: 1.0 for c in clocks}
        else:
            f = extension_frame(w.sample, root)
            col = f"{rule}_size"
            by_month = f[col].astype(float).to_dict()
            sizes = {c.month: by_month[f"{c.month[0]}-{c.month[1]:02d}"] for c in clocks}
        return sized_target(clocks, sizes, root)

    signal.__name__ = f"idxdur_{rule}_{root.lower()}"
    return signal


# ------------------------------------------------------------------ statistics helpers


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (len(finite) - i) * p))
        out[k] = running
    return out


def ols_hc1(y: FloatArray, x: FloatArray) -> dict[str, float]:
    """Slope, HC1 t, Pearson and Spearman correlation of ``y`` on ``x`` (with intercept)."""
    n = len(y)
    if n < 5 or float(np.var(x)) == 0:
        return {
            "n": n,
            "slope": math.nan,
            "t_hc1": math.nan,
            "pearson": math.nan,
            "spearman": math.nan,
        }
    xm = np.column_stack([np.ones(n), x])
    beta, *_ = np.linalg.lstsq(xm, y, rcond=None)
    e = y - xm @ beta
    inv = np.linalg.inv(xm.T @ xm)
    cov = inv @ (xm.T @ (xm * (e**2)[:, None])) @ inv * n / (n - 2)
    return {
        "n": n,
        "slope": float(beta[1]),
        "t_hc1": float(beta[1] / math.sqrt(cov[1, 1])),
        "pearson": float(np.corrcoef(x, y)[0, 1]),
        "spearman": float(pd.Series(x).rank().corr(pd.Series(y).rank())),
    }


def per_trade(net: pd.Series) -> dict[str, float]:
    """Count, mean, simple t (sd ddof 1) and hit rate of per-trade net."""
    n = len(net)
    if n == 0:
        return {"n": 0}
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    return {
        "n": n,
        "mean_bp": float(net.mean()),
        "t": float(net.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else math.nan,
        "hit": float((net > 0).mean()),
        "sum_bp": float(net.sum()),
    }


def sharpe(x: pd.Series) -> float:
    """Annualised Sharpe of a daily series (252 sessions)."""
    sd = float(x.std(ddof=1))
    return float(x.mean()) / sd * math.sqrt(252) if sd > 0 else math.nan


# ------------------------------------------------------------------ the run

SAMPLES: Final = ("development", "validation")
COLORS: Final = ("#7a7a7a", "#257de0", "#f47230", "#00b894")
REFUNDING: Final = (2, 5, 8, 11)
QUARTER_END: Final = (3, 6, 9, 12)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule."""

    role: str
    card_id: str
    root: str
    rule: str
    text: str
    deciding: bool


def variants() -> list[Variant]:
    """B0, H1, S1 on ZN (deciding contract) and on ZF (sensitivity), R7."""
    out = []
    for root, suffix, deciding in (("ZN", "", True), ("ZF", "zf", False)):
        out += [
            Variant(role="B0", card_id=f"IDXDUR-1/B0/unsized{suffix}", root=root, rule="unsized",
                    text=f"+1 {root} E-3 mark to E mark (harness EOM proxy)", deciding=deciding),
            Variant(role="H1", card_id=f"IDXDUR-1/H1/scaled{suffix}", root=root, rule="h1",
                    text=f"+clip(X/median36, 0, 2) {root} E-3 to E", deciding=deciding),
            Variant(role="S1", card_id=f"IDXDUR-1/S1/top{suffix}", root=root, rule="s1",
                    text=f"+1 {root} E-3 to E if X > median36, else flat", deciding=deciding),
        ]  # fmt: skip
    return out


def month_key(d: date) -> str:
    """``YYYY-MM`` of a date."""
    return f"{d.year}-{d.month:02d}"


def month_type(mon: int) -> str:
    """Refunding, quarter-end or other (R10)."""
    if mon in REFUNDING:
        return "refunding"
    return "quarter_end" if mon in QUARTER_END else "other"


def size_aware_net(daily: pd.DataFrame, root: str) -> pd.Series:
    """R8 stress: daily net with every order costed at its own size (desk-v1)."""
    from ustalpha.eval import desk_cost  # noqa: PLC0415 - private table, never written

    dc = desk_cost.load()[root]
    base = dc.order_cost_bp(desk_cost.DECISION_K)
    units = daily[f"units_{root}"].abs().to_numpy(dtype=float)
    prev = np.r_[0.0, units[:-1]]
    u = np.maximum(units, prev)
    ratio = np.array(
        [dc.order_cost_bp(desk_cost.DECISION_K * x) / base if x > 0 else 0.0 for x in u]
    )
    cost = daily["cost_bp"].to_numpy(dtype=float) * ratio
    return pd.Series(daily["gross_bp"].to_numpy(dtype=float) - cost, index=daily.index)


def year_table(r: Any) -> dict[str, Any]:
    """Harness by-year rows plus Sharpe per year."""
    from ustalpha.screen.verdict import newey_west_t  # noqa: PLC0415

    daily = r.simulation.daily
    out: dict[str, Any] = {}
    for p in r.verdict.by_year:
        d = daily.loc[[p.start <= x <= p.end for x in daily.index], "net_bp"]
        out[p.name] = {
            "trades": p.trades,
            "net_bp_per_trade": p.net_per_trade_bp,
            "net_sum_bp": p.net_bp,
            "mean_daily_net_bp": p.mean_daily_net_bp,
            "sharpe": sharpe(d),
            "nw_t": newey_west_t(d),
        }
    return out


def month_diagnostics(base: Any, ext: pd.DataFrame) -> dict[str, Any]:
    """R10 on B0's trades (one per month) of one window."""
    tr = base.simulation.trades
    keys = [month_key(d) for d in tr["entry"]]
    j = pd.DataFrame(
        {
            "net": tr["net_bp"].to_numpy(dtype=float),
            "gross": tr["gross_bp"].to_numpy(dtype=float),
            "x": ext.loc[keys, "projected_yr"].to_numpy(dtype=float),
            "lit": ext.loc[keys, "literal_yr"].to_numpy(dtype=float),
            "med": ext.loc[keys, "median_yr"].to_numpy(dtype=float),
            "mon": ext.loc[keys, "mon"].to_numpy(dtype=int),
        },
        index=pd.Index(keys, name="month"),
    )
    above = j["x"] > j["med"]
    types = j["mon"].map(month_type)
    return {
        "months": len(j),
        "net_vs_projected": ols_hc1(j["net"].to_numpy(), j["x"].to_numpy()),
        "gross_vs_projected": ols_hc1(j["gross"].to_numpy(), j["x"].to_numpy()),
        "net_vs_literal": ols_hc1(j["net"].to_numpy(), j["lit"].to_numpy()),
        "above_median": per_trade(j.loc[above, "net"]),
        "at_or_below_median": per_trade(j.loc[~above, "net"]),
        "by_month_type": {
            k: per_trade(j.loc[types == k, "net"]) for k in ("refunding", "quarter_end", "other")
        },
        "x_by_month_type": {
            k: float(j.loc[types == k, "x"].mean()) for k in ("refunding", "quarter_end", "other")
        },
    }


def paired_same_risk(h: pd.Series, b: pd.Series) -> dict[str, float]:
    """R10: H1 daily net rescaled to B0's daily sd, minus B0; NW t of the difference."""
    from ustalpha.screen.verdict import newey_west_t  # noqa: PLC0415

    scale = float(b.std(ddof=1)) / float(h.std(ddof=1))
    d = h * scale - b
    return {"scale": scale, "mean_diff_bp_per_day": float(d.mean()), "nw_t": newey_west_t(d)}


def size_summary(ext: pd.DataFrame, months: Sequence[str]) -> dict[str, float]:
    """Mean H1 size, share capped / zero, S1 share on, over the traded months."""
    f = ext.loc[list(months)]
    return {
        "months": len(f),
        "h1_mean_size": float(f["h1_size"].mean()),
        "h1_share_at_cap": float((f["h1_size"] >= SIZE_CAP).mean()),
        "h1_share_zero": float((f["h1_size"] <= 0).mean()),
        "h1_min": float(f["h1_size"].min()),
        "h1_max": float(f["h1_size"].max()),
        "s1_share_on": float(f["s1_size"].mean()),
        "median_defined_share": float(f["median_yr"].notna().mean()),
    }


def extension_summary(ext: pd.DataFrame) -> dict[str, Any]:
    """X by year and month type, and the cut-off diagnostics (R10)."""
    f = ext.assign(kind=ext["mon"].map(month_type))
    by_year = {
        str(y): {
            "mean": float(g["projected_yr"].mean()),
            "min": float(g["projected_yr"].min()),
            "max": float(g["projected_yr"].max()),
            "literal_mean": float(g["literal_yr"].mean()),
            "index_duration_end": float(g["index_duration_yr"].iloc[-1]),
            "late_tranches": int(g["late_tranches"].sum()),
        }
        for y, g in f.groupby("year")
    }

    def block(g: pd.DataFrame) -> dict[str, float]:
        return {
            "months": len(g),
            "mean": float(g["projected_yr"].mean()),
            "median": float(g["projected_yr"].median()),
            "sd": float(g["projected_yr"].std(ddof=1)),
            "literal_mean": float(g["literal_yr"].mean()),
            "full_mean": float(g["full_yr"].mean()),
        }

    windows = {
        "history_2006_2010m5": f.loc[
            [(y, m) < (2010, 6) for y, m in zip(f["year"], f["mon"], strict=True)]
        ],
        "development": f.loc[
            [(2010, 6) <= (y, m) <= (2018, 12) for y, m in zip(f["year"], f["mon"], strict=True)]
        ],
        "validation": f.loc[
            [(y, m) >= (2019, 1) for y, m in zip(f["year"], f["mon"], strict=True)]
        ],
    }
    return {
        "by_year": by_year,
        "by_window": {k: block(g) for k, g in windows.items() if len(g)},
        "by_month_type": {
            w: {k: block(g.loc[g["kind"] == k]) for k in ("refunding", "quarter_end", "other")}
            for w, g in windows.items()
            if w != "history_2006_2010m5" and len(g)
        },
        "corr_projected_full": float(f["projected_yr"].corr(f["full_yr"])),
        "corr_projected_literal": float(f["projected_yr"].corr(f["literal_yr"])),
        "months_with_late_tranches": int((f["late_tranches"] > 0).sum()),
        "january_2020": f["projected_yr"].astype(float).to_dict().get("2020-01", math.nan),
    }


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


type RowSpec = tuple[str, float, str, int]  # metric, value, unit, n_obs


def _row(cid: str, sample: str, spec: RowSpec, *, code: str, note: str) -> dict[str, Any]:
    metric, value, unit, n = spec
    return {
        "candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
        "value": float(value), "unit": unit, "n_obs": int(n), "cost_id": "desk-v1",
        "code": code, "status": "ok", "note": note,
    }  # fmt: skip


def traded_months(daily: pd.DataFrame, sample: str, root: str) -> list[str]:
    """``YYYY-MM`` of the months whose E-3 session lies in the simulated window."""
    first, last = daily.index[0], daily.index[-1]
    cal = harness_calendar(sample, root)
    return [month_key(c.entry) for c in month_clocks(cal) if first <= c.entry <= last]


def sample_diagnostics(
    v: Variant, r: Any, b: Any, sample: str
) -> tuple[dict[str, Any], list[RowSpec]]:
    """Per-window diagnostics of one variant against its B0 (R8, R10) and their trial specs."""
    from ustalpha.screen.verdict import newey_west_t  # noqa: PLC0415

    ext = extension_frame(sample, v.root)
    daily, base = r.simulation.daily, b.simulation.daily
    months = traded_months(daily, sample, v.root)
    stress = size_aware_net(daily, v.root)
    sizes = size_summary(ext, months)
    same = paired_same_risk(daily["net_bp"], base["net_bp"])
    out: dict[str, Any] = {
        "by_year": year_table(r),
        "size": sizes,
        "stress_size_aware_cost": {
            "mean_daily_net_bp": float(stress.mean()),
            "nw_t": newey_west_t(stress),
            "sharpe": sharpe(stress),
            "usd_per_day": float(stress.mean()) * 3000.0,
        },
        "vs_b0": {
            "sharpe_diff": r.verdict.sharpe_annual - b.verdict.sharpe_annual,
            "nw_t_diff": r.verdict.nw_t_net - b.verdict.nw_t_net,
            "corr_daily_net": float(daily["net_bp"].corr(base["net_bp"])),
            "same_risk": same,
        },
    }
    if v.role == "B0":
        out["months"] = month_diagnostics(r, ext)
    mean_size = {"h1": sizes["h1_mean_size"], "s1": sizes["s1_share_on"]}.get(v.rule, 1.0)
    n = r.verdict.sessions
    specs: list[RowSpec] = [
        ("stress_size_aware_mean_daily_net", float(stress.mean()), "bp", n),
        ("stress_size_aware_nw_t", newey_west_t(stress), "t", n),
        ("sharpe_minus_b0", out["vs_b0"]["sharpe_diff"], "ratio", n),
        ("nw_t_minus_b0", out["vs_b0"]["nw_t_diff"], "t", n),
        ("same_risk_diff_nw_t", same["nw_t"], "t", n),
        ("mean_size", mean_size, "units", len(months)),
    ]
    return out, [s for s in specs if v.role != "B0" or s[0] == "stress_size_aware_nw_t"]


def replacement_check(res: Any, base: Any) -> dict[str, bool]:
    """R9: H1 as a replacement sizing for EOM-1."""
    dv, bv = res.dev.verdict, base.dev.verdict
    out = {
        "passes_l0": bool(res.l0_passed),
        "dev_sharpe_above_b0": bool(dv.sharpe_annual > bv.sharpe_annual),
        "dev_t_above_b0": bool(dv.nw_t_net > bv.nw_t_net),
        "val_sharpe_not_below_b0": bool(
            res.val.verdict.sharpe_annual >= base.val.verdict.sharpe_annual
        ),
    }
    return {**out, "candidate": all(out.values())}


def holm_block(runs: Mapping[str, Any], ids: Sequence[str]) -> tuple[dict[str, Any], list[Any]]:
    """Holm over ``ids`` per window: summary and trial rows."""
    summary: dict[str, Any] = {}
    rows = []
    for s in SAMPLES:
        ps = {k: two_sided_p(runs[k][1].results[s].verdict.nw_t_net) for k in ids}
        adj = holm(ps)
        summary[s] = {k: {"p": ps[k], "p_holm": adj[k]} for k in ids}
        for k in ids:
            res = runs[k][1]
            if math.isfinite(adj[k]):
                spec = ("holm_p_net", adj[k], "p", res.results[s].verdict.sessions)
                rows.append(_row(k, s, spec, code=res.code, note="Holm over H1 and S1"))
    return summary, rows


def check_b0_is_proxy(res: Any) -> None:
    """R7: B0 on ZN reproduces the harness EOM proxy's daily net exactly."""
    from ustalpha.screen.reference import eom1_mtm  # noqa: PLC0415

    for s in SAMPLES:
        mine = res.results[s].simulation.daily["net_bp"]
        ref = eom1_mtm(s).reindex(mine.index)
        if not np.allclose(mine.to_numpy(), ref.to_numpy(), atol=1e-12):
            msg = f"B0 differs from the harness EOM proxy in {s}"
            raise AssertionError(msg)


def run_all() -> dict[str, Any]:
    """Run every variant on development and validation; write results, trials and figures."""
    from ustalpha.screen import dumps_rows, run_card, treasury  # noqa: PLC0415

    results: dict[str, Any] = {"variants": {}, "holm": {}}
    rows: list[dict[str, Any]] = []
    runs: dict[str, Any] = {}
    for v in variants():
        LOG.info("running %s", v.card_id)
        legs = {v.root: treasury(v.root)}
        res = run_card(make_signal(v.root, v.rule), legs, v.card_id, run_id=RUN_ID)
        runs[v.card_id] = (v, res)
        tag = "" if v.deciding else " (ZF sensitivity)"
        rows += res.trial_rows(note=f"b21 G1 {v.role}{tag}: {v.text}")
    check_b0_is_proxy(runs["IDXDUR-1/B0/unsized"][1])
    for cid, (v, res) in runs.items():
        suffix = "" if v.deciding else "zf"
        base = runs[f"IDXDUR-1/B0/unsized{suffix}"][1]
        per_sample: dict[str, Any] = {}
        for s in SAMPLES:
            per_sample[s], specs = sample_diagnostics(v, res.results[s], base.results[s], s)
            note = f"b21 G1 {v.role} diagnostic (R8, R10)"
            rows += [_row(cid, s, spec, code=res.code, note=note) for spec in specs]
        replacement = replacement_check(res, base) if v.role == "H1" else None
        if replacement is not None:
            n = res.dev.verdict.sessions + res.val.verdict.sessions
            spec = ("replacement_candidate", float(replacement["candidate"]), "pass", n)
            note = "R9 replacement sizing for EOM-1"
            rows.append(_row(cid, "validation", spec, code=res.code, note=note))
        results["variants"][cid] = {
            "role": v.role, "root": v.root, "rule": v.text, "deciding": v.deciding,
            **res.to_json(), "diagnostics": per_sample, "replacement": replacement,
        }  # fmt: skip
    for root, suffix in (("ZN", ""), ("ZF", "zf")):
        ids = [f"IDXDUR-1/H1/scaled{suffix}", f"IDXDUR-1/S1/top{suffix}"]
        results["holm"][root], hrows = holm_block(runs, ids)
        rows += hrows
    ext_val = extension_frame("validation", "ZN")
    results["extension"] = extension_summary(ext_val)
    results["_meta"] = {
        "run_id": RUN_ID,
        "batch": "research/signals/L0/batch_2026-12-08_b21_queue.md (G1)",
        "units": "yield bp per USD 3k DV01 unit; usd_per_day at the rule's own sizes; X in years",
        "windows": {"development": "2010-06-07..2018-12-31", "validation": "2019-2022"},
        "eom_proxy": "reference.eom_last3: +1 ZN front, held after the E-3..E-1 marks, flat at E",
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    if any(r["value"] is None or not math.isfinite(r["value"]) for r in rows):
        msg = "a trial row is not finite"
        raise ValueError(msg)
    (HERE / "trials.jsonl").write_text(dumps_rows(rows))
    figures(runs, ext_val)
    return results


def figures(runs: Mapping[str, Any], ext: pd.DataFrame) -> None:
    """Fig 1: projected extension and its trailing median. Fig 2: cumulative net B0, H1, S1 (ZN)."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.dates as mdates  # noqa: PLC0415
    import matplotlib.pyplot as plt  # noqa: PLC0415

    def num(day: str) -> float:
        return float(mdates.date2num(pd.Timestamp(day)))

    x = pd.to_datetime([f"{i}-15" for i in ext.index])
    fig, ax = plt.subplots(figsize=(10, 4.8))
    colors = ["#f47230" if m in REFUNDING else "#257de0" for m in ext["mon"]]
    ax.bar(x, ext["projected_yr"].to_numpy(), width=20, color=colors, alpha=0.8)
    ax.plot(
        x, ext["median_yr"].to_numpy(), color="#191919", lw=1.2, label="trailing 36-month median"
    )
    ax.axvspan(
        num("2010-06-01"),
        num("2018-12-31"),
        color="#00b894",
        alpha=0.06,
        label="development",
    )
    ax.axvspan(
        num("2019-01-01"),
        num("2022-12-31"),
        color="#7a7a7a",
        alpha=0.08,
        label="validation",
    )
    x0 = float(mdates.date2num(x[0]))
    ax.bar([x0], [0.0], color="#f47230", label="refunding month (Feb, May, Aug, Nov)")
    ax.bar([x0], [0.0], color="#257de0", label="other month")
    ax.set_title("IDXDUR-1: projected month-end extension of the nominal Treasury universe")
    ax.set_xlabel("month")
    ax.set_ylabel("projected extension, years of modified duration")
    ax.grid(alpha=0.2)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(HERE / "fig1_projected_extension.png", dpi=110)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    for k, cid in enumerate(("IDXDUR-1/B0/unsized", "IDXDUR-1/H1/scaled", "IDXDUR-1/S1/top")):
        _, res = runs[cid]
        net = pd.concat([res.results[s].simulation.daily["net_bp"] for s in SAMPLES])
        ax.plot(
            pd.to_datetime(pd.Index(net.index)),
            net.cumsum().to_numpy(),
            lw=1.4,
            color=COLORS[k],
            label=cid,
        )
    ax.axvline(num("2019-01-01"), color="#666666", ls="--", lw=0.8)
    ax.axhline(0, color="#191919", lw=0.5)
    ax.grid(alpha=0.2)
    ax.set_title("IDXDUR-1 on ZN: cumulative net (desk-v1), development | validation from 2019")
    ax.set_xlabel("session date")
    ax.set_ylabel("cumulative net, yield bp (USD 3k DV01 units)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig2_cumulative_net.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the screen and log a one-line summary per variant."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for cid, v in res["variants"].items():
        d, val = v["samples"]["development"], v["samples"]["validation"]
        LOG.info(
            "%s l0=%s book=%s dev t=%.2f sh=%.2f net/tr=%.2f | val t=%.2f sh=%.2f net/tr=%.2f",
            cid, v["l0_passed"], v["book_candidate"], d["nw_t_net"], d["sharpe_annual"],
            d["net_per_trade_bp"], val["nw_t_net"], val["sharpe_annual"],
            val["net_per_trade_bp"],
        )  # fmt: skip


if __name__ == "__main__":
    main()
