# ruff: noqa: E501
"""L0 batch 29 CRES-2: cash residual reversion on a stable curve, independent development screen.

Binding card: ``research/signals/L0/batch_2026-12-08_b29_cres2.md`` (with batches 18b and 18c).
Development 2018-01-02..2020-12-31 only. Run id ``claude-r0-20261208``, cost ``desk-v1``.
Independent implementation: own universe, NSS fit, tau-pair choice, signal, selection, cash-pair
hedge, exits and daily P&L. Library use is limited to readers (``ustalpha.data.cash``,
``cashrv.windows``), the calendar and T+1 settlement (``cashrv.windows``), 11:30 futures marks for
the stale filter (``cashrv.marks``), GC/SOFR and SOMA fee accounting (``cashrv.financing``) and the
desk-v1 cost arithmetic (``ustalpha.eval.desk_cost``; no parameter is printed or written).

Rulings, written 2026-12-08 12:40 New York before any number below was computed
-------------------------------------------------------------------------------
1. Tau grid (stated first). The batch 18b grid: tau1 in {0.5, 1, 2, 3, 5} years, tau2 in
   {5, 8, 12, 20} years, only pairs with tau2 >= 2 x tau1: 17 pairs. For every development survey
   session and every pair, the NSS (Svensson) dirty-price fit is run; the fixed pair is the pair
   with the smallest sum over all development sessions of the fit's own loss (the weighted sum of
   squared dirty-price errors, weights below). A pair that fails to converge on any session is not
   eligible. The choice uses survey prices only and is made before any return is computed; it is
   frozen in ``results.json`` (``tau.fixed_pair``). The "free" fit is the per-session best pair,
   as in 18b, and is used only to report the fit-error cost of the fixed pair.
2. Universe (own code, 18b rules). Day d: FedInvest MARKET BASED NOTE or BOND, no call date,
   finite coupon >= 0, a BUY price released by 13:00 New York on d, remaining maturity (actual
   days / 365.25) in [1.5, 30] years. Excluded: for each original tenor 2, 3, 5, 7, 10, 20 (new
   issues auctioned from 2020-05-01), 30, the two most recently auctioned new issues (reopenings
   and CMBs ignored) whose announcement and auction dates are on or before d, i.e. the on-the-run
   by auction date (which is the when-issued bond between auction and issue) and the first
   off-the-run. Stale: BUY equal to the bond's previous-session BUY while the bond's hedge-sector
   future moved >= 2 yield bp between the two 11:30 marks (``marks.morning_moves``); stale
   bond-days are not eligible. Hedge sector by remaining years: ZT < 3.5 <= ZF < 6.5 <= ZN < 8.5
   <= TN < 12 <= ZB < 22 <= UB. Cash cost bucket: nearest of 2, 3, 5, 7, 10, 20, 30 years (ties
   shorter), on each order's own day. Settlement T+1 on the development bond-market calendar.
3. Fit. Dirty price = BUY clean + accrued (act/act) at T+1. Cash flows from maturity back every six
   months (month-end rule), times in actual days / 365.25. Continuously compounded NSS zero rate;
   model price = sum of discounted flows. Weighted least squares on price errors, weight
   (1 / modified duration^2) renormalised so each hedge sector sums to one (equal bucket weights);
   Levenberg-Marquardt from a weighted linear yield fit. Residual r = (model - observed dirty) /
   DV01 per 100, in yield bp, positive = cheap. Daily fit error = weighted RMS of r (bp).
4. Signal. s = (r_t - mean) / sd over the bond's previous 60 survey sessions (t excluded), at least
   40 eligible observations, per CUSIP, from the fixed-pair fit.
5. Selection, at 13:00 on each survey session that is not an early close and whose 10th session
   ahead lies in the window: in each hedge sector, sorted by s descending (ties by CUSIP), the
   first bond with s >= 2.0 not already held long by an open trade; none if the sector already has
   six open longs. A trade is open at day d if it was entered before d and exits on or after d.
   If the chosen bond fails its 15:30 entry check there is no trade (no fall-through to the next
   rank: the decision is made at 13:00).
6. Hedge (18c). Fair = eligible on d, |s| < 1.0, not the bought bond, not held long by an open
   trade. Bracket = nearest fair bond shorter (within 3 years) and nearest longer (within 3
   years) by remaining maturity, both chosen at 13:00. At 15:30, with entry EOD durations D_L <
   D_B < D_H, DV01 shares w_H = (D_B - D_L) / (D_H - D_L), w_L = 1 - w_H (total DV01 and DV01-
   weighted duration matched). Fallback (logged with its reason): one side missing, duration not
   bracketed, a leg's 15:30 entry check fails, or a leg's order (share x 3k) below the desk-v1
   fitted size of its bucket; then the single nearest fair bond by maturity distance whose entry
   check passes, at full DV01. No such bond: no trade.
7. Execution. Entry at d's ``eod_px`` (15:30) if it exists, BUY is released by 15:30 and
   |EOD yield - BUY yield| <= 10 bp (the spike check; no BUY means the check fails). DV01 per 100
   and duration from the EOD yield (central 1 bp bump). Exit due 10 survey sessions after entry;
   an early-close due day moves to the next full session. Exit = the first full session from due on
   which every leg has an EOD price, if all legs pass the spike check; else the first of the next
   three full sessions that passes; else the third (forced; the next one with prices if missing).
   A trade whose exit cannot be resolved in the window is dropped and counted.
8. P&L. Daily mark-to-market of every leg at each survey session's EOD (a failed spike check carries
   the last accepted clean price; the exit day uses the exit price). Value = clean + accrued at
   that session's settlement + coupons paid since entry settlement (coupon date in (entry settle,
   settle]). Financing on the entry dirty price, act/360 over calendar nights between settlements,
   SOFR (EFFR before 2018-04-02) via ``financing.financing_fractions``. Short legs earn GC minus
   the SOMA lending fee above 5 bp (``financing.soma_charges``, published by 13:00 on the operation
   date). All P&L in yield bp per unit of the bought bond's DV01 (USD = 3,000 x bp).
9. Costs. desk-v1 per order at its own size (share x 3k) and own bucket on its own day, six cash
   orders for a bracket, four for a single hedge. An exit order whose new bucket refuses the size
   uses the entry bucket (counted). Card stress: every desk-v1 order doubled and long funding +10
   bp on every financed night. Information: (a) the survey half-spread book: each order charged
   share x max(0, SELL yield - BUY yield) on its day (missing SELL: desk-v1, counted) instead of
   desk-v1; (b) the 18b stress: each order the larger of desk-v1 (doubled in March-April 2020) and
   the half-spread.
10. Statistics. Daily book series on all development sessions (zero when flat). Floored SE = max
   (iid, Newey-West lag 10, lag 21). 18b gates and the card's test gates are reported on
   development as information only. Delay: the same decisions entered one full session later
   (hedge weights re-set at the new entry). Session-one share = mean gross of the first session
   after entry / mean trade gross.
11. Controls (the run stops only if one fails): conservation (daily book sums equal trade sums to
   1e-9; a constant-yield synthetic bond across a coupon date and a holiday weekend shows no jump:
   value change per night within 0.01 points of its median); causality (for three test days t,
   multiplying every price dated after t, day t's EOD and every futures mark after t by random
   noise leaves t's universe, residuals, s, held set and decisions bit-for-bit unchanged); random-
   bond placebo (seed 20261208: one random eligible bond with a defined s per sector per day,
   same caps, hedge and costs): mean gross per trade <= 0.05 bp. Ten more seeds as information.
12. Diagnostics: residual impulse path h = -20..+20 sessions of the bought bond, of the DV01-weighted
   hedge and of the spread; cumulative gross by holding session; by year and bucket; fallback-hedge
   share; SOMA fee share (hedge shorts charged at least one night); EOM-1 correlation with
   ``ustalpha.screen.reference.eom1_mtm`` (2018, the futures development window) and the same
   reference rule on ZN marks read only to 2020-12-31 (2019-2020), full sample and on joint active
   days; level beta to the 15:30 ZN yield change.
13. Aggregates only: no prices, no per-CUSIP levels, no cost parameters. Two figures at most.

Changes after the first run (post-hoc, reporting only; no rule, tau pair or trade changed)
-----------------------------------------------------------------------------------------
(a) The daily fit error in ruling 3 was a duration-weighted RMS, which weights short bonds far more
    than the fit's own loss does, so the free fit could look worse than the fixed one. It is now the
    equal-sector RMS residual (each sector's mean squared residual, averaged over sectors), with the
    loss ratio fixed / free and median |r| beside it.
(b) In March 2020 most bonds fail the 10 bp spike check on some days (300 of 312 on 2020-03-18), so
    the registered daily marks carry stale prices on some legs and not others, and the daily book
    swings by up to about 300 bp and back. Trade totals are unchanged. Added as information: the
    same book with intermediate sessions marked at any EOD price (``net_rawmarks``).
(c) Per-trade iid t of gross and net added as information.
"""

import hashlib
import json
import math
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy.optimize import least_squares

from ustalpha.cashrv import financing, marks, windows
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.screen import engine
from ustalpha.screen import marks as screen_marks
from ustalpha.screen.reference import eom1_mtm, eom1_on_marks

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
CANDIDATE: Final = "CRES-2/H1/stable"
TAU_GRID: Final = tuple(
    (a, b) for a in (0.5, 1.0, 2.0, 3.0, 5.0) for b in (5.0, 8.0, 12.0, 20.0) if b >= 2 * a
)
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
CUTS: Final = (3.5, 6.5, 8.5, 12.0, 22.0)
BUCKETS: Final = (2, 3, 5, 7, 10, 20, 30)
TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
NOMINAL: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
HOLD: Final = 10
S_ENTRY: Final = 2.0
S_FAIR: Final = 1.0
MAX_OPEN: Final = 6
BRACKET_YEARS: Final = 3.0
SPIKE_BP: Final = 10.0
K: Final = desk_cost.DECISION_K
USD_PER_BP: Final = 1000 * K
SEED: Final = 20261208
SPRING: Final = (date(2020, 3, 1), date(2020, 4, 30))
PATH_H: Final = tuple(range(-20, 21))
EARLY: Final = windows.EARLY_CLOSES


# ----------------------------------------------------------------------------- small helpers


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, np.integer | np.bool_):
        return value.item()
    if isinstance(value, float | np.floating):
        return float(value) if math.isfinite(float(value)) else None
    return value


def nw_se(x: np.ndarray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(x)
    e = x - x.mean()
    var = float(e @ e) / n
    for k in range(1, lag + 1):
        var += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(var, 0.0) / n)


def floored(x: np.ndarray) -> dict[str, float]:
    """Mean, floored SE (max of iid, NW10, NW21) and t of a daily series."""
    x = np.asarray(x, dtype=float)
    iid = float(x.std(ddof=1) / math.sqrt(len(x)))
    se = max(iid, nw_se(x, 10), nw_se(x, 21))
    mean = float(x.mean())
    return {
        "n": len(x),
        "mean": mean,
        "se_floored": se,
        "t_floored": mean / se if se > 0 else math.nan,
        "nw21_t": mean / nw_se(x, 21) if nw_se(x, 21) > 0 else math.nan,
        "sd": float(x.std(ddof=1)),
        "sharpe_annual": mean / float(x.std(ddof=1)) * math.sqrt(252) if x.std() > 0 else math.nan,
    }


def hedge_root(years: np.ndarray) -> np.ndarray:
    """Hedge sector of each remaining maturity in years."""
    return np.asarray(ROOTS)[np.searchsorted(CUTS, years, side="right")]


def cost_bucket(years: np.ndarray) -> np.ndarray:
    """Desk cash bucket nearest each remaining maturity (ties go shorter)."""
    b = np.asarray(BUCKETS)
    return b[np.searchsorted((b[1:] + b[:-1]) / 2, years, side="left")]


def years_between(later: Any, earlier: Any) -> np.ndarray:
    """Actual days between two date arrays divided by 365.25."""
    a = np.asarray(later, dtype="datetime64[D]")
    b = np.asarray(earlier, dtype="datetime64[D]")
    return (a - b).astype(float) / 365.25


# ----------------------------------------------------------------------------- universe


def excluded_keys(auctions: pd.DataFrame, sessions: tuple[date, ...]) -> set[tuple[date, str]]:
    """(day, CUSIP) of the two latest auctioned new issues per tenor (OTR/WI and first off-the-run)."""
    a = auctions.loc[
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["reopening"].fillna(False).astype(bool)
        & ~auctions["cash_management_bill"].fillna(False).astype(bool)
    ]
    a = a.sort_values(["auction_date", "cusip"]).drop_duplicates("cusip", keep="first")
    out: set[tuple[date, str]] = set()
    for tenor in TENORS:
        iss = a.loc[a["term_years"].round().eq(tenor)]
        if tenor == 20:
            iss = iss.loc[iss["auction_date"].ge(pd.Timestamp("2020-05-01"))]
        auc = pd.DatetimeIndex(iss["auction_date"]).date
        ann = pd.DatetimeIndex(iss["announcement_date"]).date
        cus = iss["cusip"].to_numpy(dtype=str)
        for day in sessions:
            known = (auc <= day) & (ann <= day)
            out.update((day, str(c)) for c in cus[known][-2:])
    return out


def build_universe(
    prices: pd.DataFrame,
    auctions: pd.DataFrame,
    sessions: tuple[date, ...],
    settle_of: dict[date, date],
    moves: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Eligible 13:00 survey bond-days with BUY-based risk (stale and excluded rows dropped)."""
    nom = prices.loc[prices["type_raw"].isin(NOMINAL) & prices["call_date"].isna()].copy()
    nom["day"] = pd.DatetimeIndex(nom["date"]).date
    decision = windows.ny_clock(nom["day"], 13)
    avail = pd.DatetimeIndex(nom["buy_sell_available_at"])
    quoted = (
        np.isfinite(nom["buy_px"]) & nom["buy_px"].gt(0) & np.asarray(avail <= decision, dtype=bool)
    )
    years = years_between(nom["maturity"], nom["date"])
    valid = (
        quoted
        & (years >= 1.5)
        & (years <= 30)
        & np.isfinite(nom["coupon_pct"])
        & nom["coupon_pct"].ge(0)
    )
    excl = excluded_keys(auctions, sessions)
    is_excl = np.asarray([(d, c) in excl for d, c in zip(nom["day"], nom["cusip"], strict=True)])
    prev_day = dict(zip(sessions[1:], sessions[:-1], strict=True))
    prior = nom.loc[quoted, ["day", "cusip", "buy_px"]].rename(
        columns={"day": "prev", "buy_px": "prior_buy"}
    )
    u = nom.loc[valid & ~is_excl].copy()
    u["years"] = years[np.asarray(valid & ~is_excl)]
    u["root"] = hedge_root(u["years"].to_numpy())
    u["prev"] = u["day"].map(prev_day)
    u = u.merge(prior, on=["prev", "cusip"], how="left")
    mv = moves.rename(columns={"date": "day"})
    u = u.merge(mv[["day", "root", "future_move_bp"]], on=["day", "root"], how="left")
    u["stale"] = u["buy_px"].eq(u["prior_buy"]) & u["future_move_bp"].ge(2)
    counts = {
        "nominal_rows": len(nom),
        "valid_rows": int(valid.sum()),
        "excluded_otr_rows": int((valid & is_excl).sum()),
        "stale_rows": int(u["stale"].sum()),
    }
    u = u.loc[~u["stale"]].reset_index(drop=True)
    u["settle"] = pd.to_datetime(u["day"].map(settle_of))
    mat = u["maturity"].to_numpy(dtype="datetime64[D]")
    stl = u["settle"].to_numpy(dtype="datetime64[D]")
    prv, nxt, left = cash.coupon_period(stl, mat)
    cpn = u["coupon_pct"].to_numpy(dtype=float)
    accrued = cpn / 2 * ((stl - prv).astype(float) / (nxt - prv).astype(float))
    yld = cash.yield_from_price(u["buy_px"].to_numpy(dtype=float), cpn, mat, stl)
    dv01 = (
        cash.price_from_yield(yld - 0.01, cpn, mat, stl)
        - cash.price_from_yield(yld + 0.01, cpn, mat, stl)
    ) / 2
    dirty = u["buy_px"].to_numpy(dtype=float) + accrued
    u = u.assign(
        yld=yld,
        dirty=dirty,
        dv01=dv01,
        mod_dur=1e4 * dv01 / dirty,
        n_left=left,
        cbucket=cost_bucket(u["years"].to_numpy()),
    )
    bad = ~np.isfinite(u[["yld", "dirty", "dv01", "mod_dur"]].to_numpy()).all(axis=1)
    counts["bad_risk_rows"] = int(bad.sum())
    u = u.loc[~bad].sort_values(["day", "cusip"], ignore_index=True)
    counts["eligible_rows"] = len(u)
    return u[
        [
            "day",
            "cusip",
            "maturity",
            "coupon_pct",
            "settle",
            "years",
            "root",
            "cbucket",
            "yld",
            "dirty",
            "dv01",
            "mod_dur",
            "n_left",
        ]
    ], counts


# ----------------------------------------------------------------------------- NSS fit


def nss_loadings(t: np.ndarray, tau1: float, tau2: float) -> np.ndarray:
    """NSS (Svensson) zero-rate loadings at times t (years)."""
    a, b = t / tau1, t / tau2
    f1 = -np.expm1(-a) / a
    return np.stack([np.ones_like(a), f1, f1 - np.exp(-a), -np.expm1(-b) / b - np.exp(-b)], axis=-1)


@dataclass(frozen=True, slots=True)
class Cross:
    """One session's fit inputs."""

    times: np.ndarray
    flows: np.ndarray
    dirty: np.ndarray
    dv01: np.ndarray
    sw: np.ndarray
    wn: np.ndarray
    years: np.ndarray
    yld: np.ndarray
    roots: np.ndarray


def make_cross(day: pd.DataFrame) -> Cross:
    """Cash flows, dirty prices, DV01 and equal-sector weights of one session."""
    mat = day["maturity"].to_numpy(dtype="datetime64[D]")
    stl = day["settle"].to_numpy(dtype="datetime64[D]")
    left = day["n_left"].to_numpy(dtype=int)
    cpn = day["coupon_pct"].to_numpy(dtype=float)
    mm = mat.astype("datetime64[M]")
    eom = mat == ((mm + np.timedelta64(1, "M")).astype("datetime64[D]") - np.timedelta64(1, "D"))
    offset = mat - mm.astype("datetime64[D]")
    kmax = int(left.max())
    ks = np.arange(kmax)
    months = mm[:, None] - (6 * ks)[None, :]
    first = months.astype("datetime64[D]")
    last = (months + np.timedelta64(1, "M")).astype("datetime64[D]") - np.timedelta64(1, "D")
    dates = np.where(eom[:, None], last, np.minimum(first + offset[:, None], last))
    times = np.maximum((dates - stl[:, None]).astype(float) / 365.25, 1e-3)
    flows = np.where(ks[None, :] < left[:, None], cpn[:, None] / 2, 0.0)
    flows[:, 0] += 100.0
    inv = 1 / day["mod_dur"].to_numpy(dtype=float) ** 2
    norm = inv / pd.Series(inv).groupby(day["root"].to_numpy()).transform("sum").to_numpy()
    return Cross(
        times=times,
        flows=flows,
        dirty=day["dirty"].to_numpy(dtype=float),
        dv01=day["dv01"].to_numpy(dtype=float),
        sw=np.sqrt(norm),
        wn=norm,
        years=day["years"].to_numpy(dtype=float),
        yld=day["yld"].to_numpy(dtype=float),
        roots=day["root"].to_numpy(dtype=str),
    )


def fit_cross(x: Cross, tau: tuple[float, float]) -> tuple[float, np.ndarray]:
    """Weighted price-error loss and residuals (bp, positive = cheap) for one tau pair."""
    tau1, tau2 = tau
    design = nss_loadings(x.years, tau1, tau2) * x.sw[:, None]
    beta0 = np.linalg.lstsq(design, x.yld * x.sw, rcond=None)[0]
    slopes = nss_loadings(x.times, tau1, tau2) * (x.times / 100)[..., None]

    def f(beta: np.ndarray) -> np.ndarray:
        return ((x.flows * np.exp(-(slopes @ beta))).sum(axis=1) - x.dirty) * x.sw

    def jac(beta: np.ndarray) -> np.ndarray:
        disc = x.flows * np.exp(-(slopes @ beta))
        return -(disc[..., None] * slopes).sum(axis=1) * x.sw[:, None]

    res = least_squares(f, beta0, jac=jac, method="lm")
    err = f(res.x)
    if not res.success or not np.isfinite(err).all():
        return math.inf, np.full(len(x.dirty), np.nan)
    return float(err @ err), err / x.sw / x.dv01


def rms_bp(x: Cross, resid: np.ndarray) -> float:
    """Equal-sector RMS residual in yield bp: sqrt of the mean over sectors of the mean squared residual."""
    sq = pd.Series(resid**2).groupby(x.roots).mean()
    return float(math.sqrt(sq.mean()))


@dataclass
class GridFit:
    """Losses and residuals of every tau pair on every session."""

    days: list[date]
    loss: np.ndarray  # sessions x pairs
    rms: np.ndarray  # sessions x pairs
    resid: dict[int, list[np.ndarray]] = field(default_factory=dict)
    index: dict[date, np.ndarray] = field(default_factory=dict)


def grid_fit(universe: pd.DataFrame) -> GridFit:
    """Fit every tau pair of the grid on every development session."""
    days = sorted(universe["day"].unique())
    loss = np.full((len(days), len(TAU_GRID)), np.inf)
    rms = np.full_like(loss, np.nan)
    g = GridFit(days=days, loss=loss, rms=rms, resid={p: [] for p in range(len(TAU_GRID))})
    groups = universe.groupby("day").indices
    for i, day in enumerate(days):
        rows = groups[day]
        g.index[day] = rows
        x = make_cross(universe.iloc[rows])
        for p, tau in enumerate(TAU_GRID):
            lo, r = fit_cross(x, tau)
            loss[i, p] = lo
            rms[i, p] = rms_bp(x, r) if math.isfinite(lo) else np.nan
            g.resid[p].append(r)
    return g


def fixed_fit(
    universe: pd.DataFrame, tau: tuple[float, float], last_day: date | None = None
) -> np.ndarray:
    """Residuals of the fixed pair for every universe row (rows after ``last_day`` stay NaN)."""
    out = np.full(len(universe), np.nan)
    for day, rows in universe.groupby("day").indices.items():
        if last_day is not None and day > last_day:
            continue
        _, r = fit_cross(make_cross(universe.iloc[rows]), tau)
        out[rows] = r
    return out


def surprise(
    universe: pd.DataFrame, resid: np.ndarray, sessions: tuple[date, ...]
) -> tuple[np.ndarray, pd.DataFrame]:
    """S per row from the previous 60 sessions (>= 40 observations); also the wide residual table."""
    frame = pd.DataFrame({"day": universe["day"], "cusip": universe["cusip"], "r": resid})
    wide = frame.pivot_table(
        index="day", columns="cusip", values="r", aggfunc="first", dropna=False
    ).reindex(pd.Index(sessions, name="day"))
    hist = wide.shift(1).rolling(60, min_periods=40)
    mean, sd = hist.mean(), hist.std(ddof=1)
    s_wide = (wide - mean) / sd.where(sd > 0)
    long = s_wide.reset_index().melt(id_vars="day", var_name="cusip", value_name="s")
    keys = pd.MultiIndex.from_arrays([universe["day"], universe["cusip"]])
    return long.set_index(["day", "cusip"])["s"].reindex(keys).to_numpy(dtype=float), wide


# ----------------------------------------------------------------------------- execution marks


@dataclass
class Book:
    """Session x CUSIP execution arrays and per-session financing."""

    sessions: tuple[date, ...]
    sidx: dict[date, int]
    cidx: dict[str, int]
    cusips: list[str]
    coupon: np.ndarray
    maturity: np.ndarray
    settle: np.ndarray
    eod: np.ndarray
    checked: np.ndarray
    accrued: np.ndarray
    n_left: np.ndarray
    dv01: np.ndarray
    dirty: np.ndarray
    mod_dur: np.ndarray
    half: np.ndarray
    bucket: np.ndarray
    gc: np.ndarray
    nights: np.ndarray
    fee: np.ndarray
    full: np.ndarray  # bool per session: not an early close


def build_book(  # noqa: PLR0915
    prices: pd.DataFrame,
    sessions: tuple[date, ...],
    settles: pd.DatetimeIndex,
    rates: pd.DataFrame,
    lending: pd.DataFrame,
) -> Book:
    """Session x CUSIP EOD marks, spike checks, accrual, DV01, half-spreads, GC and SOMA fees."""
    nom = prices.loc[prices["type_raw"].isin(NOMINAL) & np.isfinite(prices["coupon_pct"])].copy()
    nom["day"] = pd.DatetimeIndex(nom["date"]).date
    terms = nom.groupby("cusip").agg(maturity=("maturity", "first"), coupon=("coupon_pct", "first"))
    cusips = list(terms.index)
    cidx = {c: j for j, c in enumerate(cusips)}
    sidx = {d: i for i, d in enumerate(sessions)}
    n_s, n_c = len(sessions), len(cusips)
    si = nom["day"].map(sidx).to_numpy(dtype=int)
    ci = nom["cusip"].map(cidx).to_numpy(dtype=int)

    def grid(values: np.ndarray, fill: float = math.nan) -> np.ndarray:
        arr = np.full((n_s, n_c), fill, dtype=float)
        arr[si, ci] = values
        return arr

    eod = grid(nom["eod_px"].to_numpy(dtype=float))
    buy = grid(nom["buy_px"].to_numpy(dtype=float))
    sell = grid(nom["sell_px"].to_numpy(dtype=float))
    late = windows.ny_clock(nom["day"], 15, 30)
    ok_avail = (
        grid(np.asarray(pd.DatetimeIndex(nom["buy_sell_available_at"]) <= late, dtype=float), 0.0)
        > 0
    )
    mat = terms["maturity"].to_numpy(dtype="datetime64[D]")
    cpn = terms["coupon"].to_numpy(dtype=float)
    stl = settles.to_numpy(dtype="datetime64[D]")
    s2 = np.repeat(stl[:, None], n_c, axis=1)
    m2 = np.repeat(mat[None, :], n_s, axis=0)
    c2 = np.repeat(cpn[None, :], n_s, axis=0)
    live = s2 < m2
    accrued = np.full((n_s, n_c), np.nan)
    n_left = np.zeros((n_s, n_c), dtype=float)
    prv, nxt, left = cash.coupon_period(s2[live], m2[live])
    accrued[live] = c2[live] / 2 * ((s2[live] - prv).astype(float) / (nxt - prv).astype(float))
    n_left[live] = left

    def yld(px: np.ndarray) -> np.ndarray:
        out = np.full((n_s, n_c), np.nan)
        ok = np.isfinite(px) & (px > 0) & live
        out[ok] = cash.yield_from_price(px[ok], c2[ok], m2[ok], s2[ok])
        return out

    y_eod, y_buy, y_sell = yld(eod), yld(buy), yld(np.where(ok_avail, sell, np.nan))
    y_buy = np.where(ok_avail, y_buy, np.nan)
    dv01 = np.full((n_s, n_c), np.nan)
    ok = np.isfinite(y_eod)
    dv01[ok] = (
        cash.price_from_yield(y_eod[ok] - 0.01, c2[ok], m2[ok], s2[ok])
        - cash.price_from_yield(y_eod[ok] + 0.01, c2[ok], m2[ok], s2[ok])
    ) / 2
    dirty = eod + accrued
    checked = (
        ok & np.isfinite(y_buy) & (np.abs(100 * (y_eod - y_buy)) <= SPIKE_BP + 1e-9) & (dv01 > 0)
    )
    half = np.where(
        np.isfinite(y_sell) & np.isfinite(y_buy), np.maximum(0.0, 100 * (y_sell - y_buy)), np.nan
    )
    yrs = years_between(
        m2, np.repeat(np.asarray(sessions, dtype="datetime64[D]")[:, None], n_c, axis=1)
    )
    bucket = cost_bucket(yrs)
    fin = financing.financing_fractions(rates, sessions, list(settles.date))
    gc = fin.fractions["gc_fraction"].reindex(list(sessions)).to_numpy(dtype=float)
    nights = np.r_[0, np.diff(stl).astype(int)].astype(float)
    soma = financing.soma_charges(lending, fin.nights, cutoff_hour=13)[5]
    fee = np.zeros((n_s, n_c))
    soma = soma.reindex(index=list(sessions)).fillna(0.0)
    for c in soma.columns:
        if c in cidx:
            fee[:, cidx[c]] = soma[c].to_numpy(dtype=float)
    return Book(
        sessions=sessions,
        sidx=sidx,
        cidx=cidx,
        cusips=cusips,
        coupon=cpn,
        maturity=mat,
        settle=stl,
        eod=eod,
        checked=checked,
        accrued=accrued,
        n_left=n_left,
        dv01=dv01,
        dirty=dirty,
        mod_dur=1e4 * dv01 / dirty,
        half=half,
        bucket=bucket,
        gc=gc,
        nights=nights,
        fee=fee,
        full=np.asarray([d not in EARLY for d in sessions]),
    )


# ----------------------------------------------------------------------------- decisions, trades


@dataclass(frozen=True, slots=True)
class Decision:
    """A 13:00 decision: the bought bond and the fair hedge candidates."""

    i: int
    cusip: str
    root: str
    s: float
    low: str
    high: str
    nearest: tuple[str, ...]


@dataclass
class Trade:
    """A priced trade: entry and exit sessions and legs with DV01 shares."""

    decision: Decision
    i0: int
    i1: int
    legs: list[tuple[int, int, float]]  # (cusip column, side, DV01 share)
    kind: str
    reason: str
    forced: bool


def decide(day: pd.DataFrame, b_row: pd.Series, held: set[str], i: int) -> Decision:
    """The 13:00 decision for one bought bond: fair bracket and fallback order."""
    yb = float(b_row["years"])
    fair = day.loc[
        day["s"].abs().lt(S_FAIR) & day["cusip"].ne(b_row["cusip"]) & ~day["cusip"].isin(held)
    ]
    lower = fair.loc[(fair["years"] < yb) & (fair["years"] >= yb - BRACKET_YEARS)]
    upper = fair.loc[(fair["years"] > yb) & (fair["years"] <= yb + BRACKET_YEARS)]
    low = str(lower.sort_values(["years", "cusip"]).iloc[-1]["cusip"]) if len(lower) else ""
    high = str(upper.sort_values(["years", "cusip"]).iloc[0]["cusip"]) if len(upper) else ""
    order = fair.assign(dist=(fair["years"] - yb).abs()).sort_values(["dist", "cusip"])
    return Decision(
        i=i,
        cusip=str(b_row["cusip"]),
        root=str(b_row["root"]),
        s=float(b_row["s"]),
        low=low,
        high=high,
        nearest=tuple(order["cusip"].astype(str)),
    )


def resolve_exit(bk: Book, cols: list[int], due: int) -> tuple[int, bool] | None:
    """Joint exit session of all legs under the 18b exit rule; None if unresolved."""
    n_s = len(bk.sessions)
    while due < n_s and not bk.full[due]:
        due += 1
    cand = [j for j in range(due, n_s) if bk.full[j]]
    complete = [bool(np.all(np.isfinite(bk.eod[j, cols]) & (bk.eod[j, cols] > 0))) for j in cand]
    sound = [bool(np.all(bk.checked[j, cols])) for j in cand]
    first = next((p for p, ok in enumerate(complete) if ok), None)
    if first is None:
        return None
    for p in range(first, min(first + 4, len(cand))):
        if sound[p] and complete[p]:
            return cand[p], False
    for p in range(first + 3, len(cand)):
        if complete[p]:
            return cand[p], True
    return None


def bracket_legs(
    bk: Book, dec: Decision, b: int, i0: int, models: dict[str, desk_cost.DeskCost]
) -> tuple[list[tuple[int, int, float]], str]:
    """The two-bond cash bracket at session i0's EOD, or no legs and the fallback reason."""
    if not dec.low or not dec.high:
        return [], "no fair bond within 3y on one side"
    lo, hi = bk.cidx[dec.low], bk.cidx[dec.high]
    if not (bk.checked[i0, lo] and bk.checked[i0, hi]):
        return [], "bracket leg entry check failed"
    d_b, d_l, d_h = bk.mod_dur[i0, b], bk.mod_dur[i0, lo], bk.mod_dur[i0, hi]
    if not (d_l < d_b < d_h):
        return [], "duration not bracketed"
    w_h = (d_b - d_l) / (d_h - d_l)
    shares = ((lo, 1 - w_h), (hi, w_h))
    if any(sh * K < models[f"UST{int(bk.bucket[i0, c])}YR"].dv01_min_k for c, sh in shares):
        return [], "hedge order below fitted size"
    return [(c, -1, float(sh)) for c, sh in shares], ""


def execute(
    bk: Book, dec: Decision, i0: int, models: dict[str, desk_cost.DeskCost], log: Counter
) -> Trade | None:
    """Price a decision at session ``i0``'s 15:30 EOD; None if no trade."""
    n_s = len(bk.sessions)
    if i0 + HOLD >= n_s:
        log["no_exit_in_window"] += 1
        return None
    b = bk.cidx[dec.cusip]
    if not bk.checked[i0, b]:
        log["entry_check_failed"] += 1
        return None
    legs, reason = bracket_legs(bk, dec, b, i0, models)
    kind = "bracket"
    if not legs:
        kind = "single"
        pick = next((bk.cidx[c] for c in dec.nearest if bk.checked[i0, bk.cidx[c]]), None)
        if pick is None:
            log["no_priced_fair_bond"] += 1
            return None
        legs = [(pick, -1, 1.0)]
    legs = [(b, 1, 1.0), *legs]
    ex = resolve_exit(bk, [c for c, _, _ in legs], i0 + HOLD)
    if ex is None:
        log["exit_unresolved"] += 1
        return None
    return Trade(decision=dec, i0=i0, i1=ex[0], legs=legs, kind=kind, reason=reason, forced=ex[1])


def run_book(
    bk: Book,
    panel: dict[date, pd.DataFrame],
    models: dict[str, desk_cost.DeskCost],
    *,
    rng: np.random.Generator | None = None,
    stop: int | None = None,
) -> tuple[list[Trade], list[Decision], Counter, dict[int, frozenset[str]]]:
    """Sequential 13:00 selection (top s, or a random bond when ``rng`` is given)."""
    trades: list[Trade] = []
    decisions: list[Decision] = []
    log: Counter = Counter()
    held_log: dict[int, frozenset[str]] = {}
    last = len(bk.sessions) - 1 if stop is None else stop
    for i in range(last + 1):
        d = bk.sessions[i]
        if not bk.full[i] or i + HOLD >= len(bk.sessions) or d not in panel:
            continue
        live = [t for t in trades if t.i0 < i <= t.i1]
        held = {t.decision.cusip for t in live}
        n_open = Counter(t.decision.root for t in live)
        held_log[i] = frozenset(held)
        day = panel[d]
        for root in ROOTS:
            if n_open[root] >= MAX_OPEN:
                log["sector_full"] += 1
                continue
            pool = day.loc[day["root"].eq(root) & ~day["cusip"].isin(held)]
            if rng is None:
                pool = pool.loc[pool["s"].ge(S_ENTRY)].sort_values(
                    ["s", "cusip"], ascending=[False, True]
                )
                if pool.empty:
                    continue
                b_row = pool.iloc[0]
            else:
                pool = pool.loc[np.isfinite(pool["s"])].sort_values("cusip")
                if pool.empty:
                    continue
                b_row = pool.iloc[int(rng.integers(len(pool)))]
            dec = decide(day, b_row, held, i)
            decisions.append(dec)
            log["decisions"] += 1
            tr = execute(bk, dec, i, models, log)
            if tr is not None:
                trades.append(tr)
                held.add(dec.cusip)
                n_open[root] += 1
    return trades, decisions, log, held_log


# ----------------------------------------------------------------------------- P&L


def leg_value(
    bk: Book, c: int, i0: int, i1: int, clean: np.ndarray | None = None, *, raw: bool = False
) -> np.ndarray:
    """Clean + accrued + coupons since entry settlement, per 100, sessions i0..i1.

    ``raw``: intermediate sessions use any EOD price (information variant; endpoints unchanged).
    """
    if clean is None:
        eod = bk.eod[i0 : i1 + 1, c]
        keep = (np.isfinite(eod) & (eod > 0)) if raw else bk.checked[i0 : i1 + 1, c]
        px = np.where(keep, eod, np.nan)
        px[-1] = bk.eod[i1, c]
        clean = pd.Series(px).ffill().to_numpy()
    acc = bk.accrued[i0 : i1 + 1, c]
    nl = bk.n_left[i0 : i1 + 1, c]
    return clean + acc + bk.coupon[c] / 2 * (nl[0] - nl)


def leg_path(
    bk: Book,
    c: int,
    *,
    side: int,
    share: float,
    span: tuple[int, int],
    add_long_bp: float = 0.0,
    raw: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Daily P&L (bp of the bought bond's DV01) and the SOMA fee part, sessions i0..i1."""
    i0, i1 = span
    value = leg_value(bk, c, i0, i1, raw=raw)
    dirty0, dv01 = bk.dirty[i0, c], bk.dv01[i0, c]
    gc = bk.gc[i0 : i1 + 1].copy()
    if side > 0 and add_long_bp:
        gc = gc + add_long_bp * bk.nights[i0 : i1 + 1] / 3_600_000
    gc[0] = 0.0
    fee = bk.fee[i0 : i1 + 1, c].copy() if side < 0 else np.zeros(i1 - i0 + 1)
    fee[0] = 0.0
    dv = np.r_[0.0, np.diff(value)]
    pnl = side * (dv - dirty0 * gc) - dirty0 * fee
    return share * pnl / dv01, share * dirty0 * fee / dv01


def leg_total(bk: Book, c: int, *, side: int, share: float, span: tuple[int, int]) -> float:
    """The same leg's P&L from its endpoints (conservation check)."""
    i0, i1 = span
    value = leg_value(bk, c, i0, i1)
    dirty0, dv01 = bk.dirty[i0, c], bk.dv01[i0, c]
    gc = bk.gc[i0 + 1 : i1 + 1].sum()
    fee = bk.fee[i0 + 1 : i1 + 1, c].sum() if side < 0 else 0.0
    return share * (side * (value[-1] - value[0] - dirty0 * gc) - dirty0 * fee) / dv01


@dataclass
class Priced:
    """A priced book: trades, per-trade totals, the daily series and gross paths."""

    trades: list[Trade]
    frame: pd.DataFrame  # one row per trade
    daily: pd.DataFrame  # one row per session
    paths: list[np.ndarray]  # gross path per trade
    counts: dict[str, int]


def price_book(bk: Book, trades: list[Trade], models: dict[str, desk_cost.DeskCost]) -> Priced:  # noqa: PLR0915
    """Price every trade, book daily P&L and every cost variant."""
    n_s = len(bk.sessions)
    cols = [
        "cash",
        "hedge",
        "gross",
        "desk",
        "net",
        "stress",
        "stress_fund",
        "half",
        "half_net",
        "s18b",
        "s18b_net",
        "soma",
        "net_rawmarks",
    ]
    daily = {k: np.zeros(n_s) for k in cols}
    rows, paths = [], []
    counts = Counter()
    for t in trades:
        n = t.i1 - t.i0 + 1
        cash_bp = np.zeros(n)
        hedge_bp = np.zeros(n)
        fund_extra = np.zeros(n)
        soma = np.zeros(n)
        desk = np.zeros(n)
        half = np.zeros(n)
        s18 = np.zeros(n)
        total_check = 0.0
        charged = 0
        raw_bp = np.zeros(n)
        for c, side, share in t.legs:
            span = (t.i0, t.i1)
            p, f = leg_path(bk, c, side=side, share=share, span=span)
            raw_bp += leg_path(bk, c, side=side, share=share, span=span, raw=True)[0]
            total_check += leg_total(bk, c, side=side, share=share, span=span)
            if side > 0:
                cash_bp += p
                p10, _ = leg_path(bk, c, side=side, share=share, span=span, add_long_bp=10.0)
                fund_extra += p10 - p
            else:
                hedge_bp += p
                soma += f
                charged += int((f > 0).any())
            for pos, i in ((0, t.i0), (-1, t.i1)):
                model = models[f"UST{int(bk.bucket[i, c])}YR"]
                if share * K < model.dv01_min_k:
                    model = models[f"UST{int(bk.bucket[t.i0, c])}YR"]
                    counts["exit_bucket_size_refused"] += 1
                cost = share * model.order_cost_bp(share * K)
                desk[pos] += cost
                hs = bk.half[i, c]
                if np.isfinite(hs):
                    hcost = share * hs
                else:
                    hcost = cost
                    counts["half_spread_missing_orders"] += 1
                half[pos] += hcost
                mult = 2 if SPRING[0] <= bk.sessions[i] <= SPRING[1] else 1
                s18[pos] += max(mult * cost, hcost)
                counts["orders"] += 1
        gross = cash_bp + hedge_bp
        net = gross - desk
        stress = gross + fund_extra - 2 * desk
        seg = slice(t.i0, t.i1 + 1)
        for k, v in (
            ("cash", cash_bp),
            ("hedge", hedge_bp),
            ("gross", gross),
            ("desk", desk),
            ("net", net),
            ("stress", stress),
            ("stress_fund", fund_extra),
            ("half", half),
            ("half_net", gross - half),
            ("s18b", s18),
            ("s18b_net", gross - s18),
            ("soma", soma),
            ("net_rawmarks", raw_bp - desk),
        ):
            daily[k][seg] += v
        paths.append(gross)
        counts["hedge_shorts"] += len(t.legs) - 1
        counts["hedge_shorts_soma_charged"] += charged
        rows.append(
            {
                "i0": t.i0,
                "i1": t.i1,
                "entry": bk.sessions[t.i0],
                "year": bk.sessions[t.i0].year,
                "root": t.decision.root,
                "s": t.decision.s,
                "kind": t.kind,
                "reason": t.reason,
                "forced": t.forced,
                "cash": cash_bp.sum(),
                "hedge": hedge_bp.sum(),
                "gross": gross.sum(),
                "desk": desk.sum(),
                "net": net.sum(),
                "stress": stress.sum(),
                "half": half.sum(),
                "half_net": (gross - half).sum(),
                "s18b_net": (gross - s18).sum(),
                "soma": soma.sum(),
                "day1": gross[1] if n > 1 else 0.0,
                "total_check": total_check,
            }
        )
    frame = pd.DataFrame(rows)
    return Priced(
        trades=trades,
        frame=frame,
        daily=pd.DataFrame(daily, index=pd.Index(bk.sessions, name="day")),
        paths=paths,
        counts=dict(counts),
    )


# ----------------------------------------------------------------------------- reports


def book_summary(p: Priced) -> dict[str, Any]:
    """Per-trade and daily statistics of a priced book."""
    f, d = p.frame, p.daily
    if f.empty:
        return {"n_trades": 0}
    out: dict[str, Any] = {
        "n_trades": len(f),
        "per_trade_bp": {
            k: float(f[k].mean())
            for k in (
                "cash",
                "hedge",
                "gross",
                "desk",
                "net",
                "stress",
                "half",
                "half_net",
                "s18b_net",
                "soma",
            )
        },
        "per_trade_sd_bp": {k: float(f[k].std(ddof=1)) for k in ("gross", "net")},
        "daily": {
            k: floored(d[k].to_numpy())
            for k in ("gross", "net", "stress", "half_net", "s18b_net", "net_rawmarks")
        },
        "per_trade_gross_t_iid": float(
            f["gross"].mean() / (f["gross"].std(ddof=1) / math.sqrt(len(f)))
        ),
        "per_trade_net_t_iid": float(f["net"].mean() / (f["net"].std(ddof=1) / math.sqrt(len(f)))),
        "net_usd_per_day": float(d["net"].mean() * USD_PER_BP),
        "bracket_share": float(f["kind"].eq("bracket").mean()),
        "fallback_share": float(f["kind"].eq("single").mean()),
        "fallback_reasons": f.loc[f["kind"].eq("single"), "reason"].value_counts().to_dict(),
        "forced_exits": int(f["forced"].sum()),
        "trades_per_day": len(f) / len(d),
    }
    return out


def gates(p: Priced, delay: Priced) -> dict[str, Any]:
    """The 18b gates and the card's test gates, evaluated on development as information."""
    f, d = p.frame, p.daily
    net = d["net"].to_numpy()
    st = floored(net)
    days = pd.DatetimeIndex(d.index)
    spring = (days >= pd.Timestamp(SPRING[0])) & (days <= pd.Timestamp(SPRING[1]))
    rt = float(f["desk"].mean())
    best5 = np.sort(net)[-5:].sum()
    by_year = {int(y): float(d["net"][days.year == y].sum()) for y in (2018, 2019, 2020)}
    day1_share = float(f["day1"].mean() / f["gross"].mean()) if f["gross"].mean() != 0 else math.nan
    g18 = {
        "1_net_mean_pos_t_ge_2": {
            "value_t": st["t_floored"],
            "mean_bp_day": st["mean"],
            "pass": bool(st["mean"] > 0 and st["t_floored"] >= 2.0),
        },
        "2a_net_2018_2019_pos": {
            "value_bp": by_year[2018] + by_year[2019],
            "pass": bool(by_year[2018] + by_year[2019] > 0),
        },
        "2b_net_2020_pos": {"value_bp": by_year[2020], "pass": bool(by_year[2020] > 0)},
        "2c_net_ex_mar_apr_2020_pos": {
            "value_bp": float(d["net"][~spring].sum()),
            "pass": bool(d["net"][~spring].sum() > 0),
        },
        "3_gross_ge_3x_rt": {
            "gross_bp_trade": float(f["gross"].mean()),
            "rt_bp_trade": rt,
            "ratio": float(f["gross"].mean() / rt),
            "pass": bool(f["gross"].mean() >= 3 * rt),
        },
        "4a_delay_gross_pos": {
            "value_bp_trade": float(delay.frame["gross"].mean()) if len(delay.frame) else math.nan,
            "n": len(delay.frame),
            "pass": bool(len(delay.frame) and delay.frame["gross"].mean() > 0),
        },
        "4b_session1_share_le_50pct": {"value": day1_share, "pass": bool(day1_share <= 0.5)},
        "5_18b_cost_stress_pos": {
            "value_bp_day": float(d["s18b_net"].mean()),
            "pass": bool(d["s18b_net"].mean() > 0),
        },
    }
    test = {
        "net_pos_t_ge_1": {
            "t": st["t_floored"],
            "pass": bool(st["mean"] > 0 and st["t_floored"] >= 1.0),
        },
        "every_year_pos": {
            "by_year_bp": by_year,
            "pass": bool(all(v > 0 for v in by_year.values())),
        },
        "net_ex_best5_pos": {
            "value_bp": float(net.sum() - best5),
            "pass": bool(net.sum() - best5 > 0),
        },
        "gross_ge_3x_rt": {"pass": g18["3_gross_ge_3x_rt"]["pass"]},
        "card_stress_net_pos": {
            "value_bp_day": float(d["stress"].mean()),
            "pass": bool(d["stress"].mean() > 0),
        },
    }
    return {
        "gates_18b": g18,
        "test_gates_on_development": test,
        "spring_2020_share_of_net": float(d["net"][spring].sum() / net.sum())
        if net.sum() != 0
        else math.nan,
    }


def by_groups(p: Priced) -> dict[str, Any]:
    """Results by calendar year and by hedge sector."""
    f, d = p.frame, p.daily
    days = pd.DatetimeIndex(d.index)
    years = {}
    for y in (2018, 2019, 2020):
        x = d.loc[days.year == y]
        ft = f.loc[f["year"].eq(y)]
        years[str(y)] = {
            "daily_net": floored(x["net"].to_numpy()),
            "net_bp_sum": float(x["net"].sum()),
            "trades": len(ft),
            "gross_bp_trade": float(ft["gross"].mean()) if len(ft) else math.nan,
            "net_bp_trade": float(ft["net"].mean()) if len(ft) else math.nan,
            "half_net_bp_trade": float(ft["half_net"].mean()) if len(ft) else math.nan,
        }
    buckets = {}
    for root in ROOTS:
        ft = f.loc[f["root"].eq(root)]
        if ft.empty:
            buckets[root] = {"trades": 0}
            continue
        buckets[root] = {
            "trades": len(ft),
            "gross_bp_trade": float(ft["gross"].mean()),
            "gross_se": float(ft["gross"].std(ddof=1) / math.sqrt(len(ft)))
            if len(ft) > 1
            else math.nan,
            "net_bp_trade": float(ft["net"].mean()),
            "rt_bp_trade": float(ft["desk"].mean()),
            "half_rt_bp_trade": float(ft["half"].mean()),
            "fallback_share": float(ft["kind"].eq("single").mean()),
        }
    return {"by_year": years, "by_bucket": buckets}


def impulse(p: Priced, wide: pd.DataFrame, bk: Book) -> dict[str, Any]:
    """Residual path of the bought bond, the DV01-weighted hedge and the spread, h = -20..+20."""
    r = wide.reindex(columns=bk.cusips).to_numpy(dtype=float)
    out: dict[str, Any] = {"h": list(PATH_H)}
    rows = {"bond": [], "hedge": [], "spread": []}
    for t in p.trades:
        b = [r[t.i0 + h, t.legs[0][0]] if 0 <= t.i0 + h < len(r) else np.nan for h in PATH_H]
        hd = []
        for h in PATH_H:
            j = t.i0 + h
            if not 0 <= j < len(r):
                hd.append(np.nan)
                continue
            vals = [share * r[j, c] for c, _, share in t.legs[1:]]
            hd.append(float(np.sum(vals)) if np.all(np.isfinite(vals)) else np.nan)
        rows["bond"].append(b)
        rows["hedge"].append(hd)
        rows["spread"].append(list(np.asarray(b) - np.asarray(hd)))
    for k, v in rows.items():
        a = np.asarray(v, dtype=float)
        n = np.isfinite(a).sum(axis=0)
        out[k] = {
            "mean": list(np.nanmean(a, axis=0)),
            "se": list(np.nanstd(a, axis=0, ddof=1) / np.sqrt(np.maximum(n, 1))),
            "n": [int(x) for x in n],
        }
    cum = np.zeros((len(p.paths), HOLD + 1))
    for k, g in enumerate(p.paths):
        c = np.cumsum(g)
        cum[k] = [c[min(h, len(c) - 1)] for h in range(HOLD + 1)]
    out["cum_gross_by_session"] = {
        "mean": list(cum.mean(axis=0)),
        "se": list(cum.std(axis=0, ddof=1) / math.sqrt(len(cum))),
    }
    return out


def eom_corr(daily: pd.Series) -> dict[str, Any]:
    """Correlation with the EOM-1 proxy: 2018 from eom1_mtm, 2019-2020 from ZN marks read to 2020-12-31."""
    dev = eom1_mtm("development")
    dev.index = pd.Index([pd.Timestamp(str(x)).date() for x in dev.index])
    m = screen_marks.treasury_marks(
        ["ZN"], date(2019, 1, 1), date(2020, 12, 31), sample="validation"
    )
    lm = engine.LegMarks(
        session_date=tuple(m["session_date"]),
        mark_ns=np.asarray(pd.DatetimeIndex(m["available_at"]).as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=m["long_ret_bp"].to_numpy(dtype=float),
        roll_fraction=m["roll_out"].to_numpy(dtype=float),
        order_cost_bp=np.full(len(m), desk_cost.load()["ZN"].order_cost_bp(K)),
    )
    late = eom1_on_marks(lm, sample="validation").daily["net_bp"]
    late.index = pd.Index([pd.Timestamp(str(x)).date() for x in late.index])
    eom = pd.concat(
        [dev.loc[[date(2018, 1, 2) <= x <= date(2018, 12, 31) for x in dev.index]], late]
    )
    eom = eom[~eom.index.duplicated()]
    joined = pd.DataFrame({"cres": daily, "eom": eom}).dropna()
    active = joined.loc[joined["cres"].ne(0) & joined["eom"].ne(0)]
    return {
        "n_days": len(joined),
        "corr_full": float(joined["cres"].corr(joined["eom"])),
        "n_joint_active": len(active),
        "corr_joint_active": float(active["cres"].corr(active["eom"]))
        if len(active) > 5
        else math.nan,
        "last_eom_day": str(max(eom.index)),
    }


def level_beta(daily: pd.Series) -> dict[str, Any]:
    """Beta of daily gross to the 15:30 ZN yield change (days with a position)."""
    zn = marks.read_futures_marks(sample=SAMPLE, roots=("ZN",))["ZN"]
    dy = -100 * (zn["mark_px"] - zn["prev_px"]) / zn["dv01_bp"].shift(1)
    dy.index = pd.Index(list(zn.index))
    j = pd.DataFrame({"g": daily, "dy": dy}).dropna()
    j = j.loc[j["g"].ne(0)]
    beta = float(np.polyfit(j["dy"], j["g"], 1)[0])
    return {"n_days": len(j), "beta_bp_per_bp": beta, "corr": float(j["g"].corr(j["dy"]))}


# ----------------------------------------------------------------------------- controls


def synthetic_coupon_test(bk: Book) -> dict[str, Any]:
    """Constant-yield bond across a coupon date and a holiday weekend: value change per night is smooth."""
    nights = bk.nights
    for c in range(len(bk.cusips)):
        yrs = years_between(bk.maturity[c], bk.settle[0])
        if not 3 < yrs < 10 or bk.coupon[c] < 1:
            continue
        coupon_days = np.flatnonzero(np.diff(bk.n_left[:, c]) < 0) + 1
        for i in coupon_days:
            lo, hi = i - 6, i + 6
            if lo < 0 or hi >= len(bk.sessions) or nights[lo + 1 : hi + 1].max() < 3:
                continue
            if not (nights[lo + 1 : hi + 1] >= 4).any():
                continue
            mat = np.full(hi - lo + 1, bk.maturity[c])
            cpn = np.full(hi - lo + 1, bk.coupon[c])
            clean = cash.price_from_yield(
                np.full(hi - lo + 1, 3.0), cpn, mat, bk.settle[lo : hi + 1]
            )
            value = leg_value(bk, c, lo, hi, clean=clean)
            per_night = np.diff(value) / nights[lo + 1 : hi + 1]
            dev = float(np.max(np.abs(per_night - np.median(per_night))))
            return {
                "sessions": hi - lo + 1,
                "max_night_gap": int(nights[lo + 1 : hi + 1].max()),
                "max_dev_points_per_night": dev,
                "coupon_points": float(bk.coupon[c] / 2),
                "pass": dev < 0.01,
            }
    return {"pass": False, "note": "no test case found"}


def perturb(
    prices: pd.DataFrame, morning: dict[str, pd.DataFrame], t: date, seed: int
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Multiply every input dated after 13:00 on day t by random noise."""
    rng = np.random.default_rng(seed)
    p = prices.copy()
    day = pd.DatetimeIndex(p["date"]).date
    after = day > t
    for col in ("buy_px", "sell_px", "eod_px"):
        p.loc[after, col] = p.loc[after, col] * (1 + rng.normal(0, 1e-3, int(after.sum())))
    on = day == t
    p.loc[on, "eod_px"] = p.loc[on, "eod_px"] * (1 + rng.normal(0, 1e-3, int(on.sum())))
    m2 = {}
    for root, frame in morning.items():
        f = frame.copy()
        late = np.asarray([d > t for d in f.index])
        for col in ("mark_px", "prev_px"):
            f.loc[late, col] = f.loc[late, col] * (1 + rng.normal(0, 1e-3, int(late.sum())))
        m2[root] = f
    return p, m2


# ----------------------------------------------------------------------------- figures


def figures(imp: dict[str, Any], p: Priced) -> None:
    """Write the two aggregate figures."""
    fig = Figure(figsize=(9, 4.2))
    FigureCanvasAgg(fig)
    ax1, ax2 = fig.subplots(1, 2)
    h = np.asarray(imp["h"])
    for key, color, label in (
        ("bond", "#257de0", "bought bond"),
        ("hedge", "#f47230", "cash hedge (DV01-weighted)"),
        ("spread", "#00b894", "spread"),
    ):
        m = np.asarray(imp[key]["mean"])
        se = np.asarray(imp[key]["se"])
        ax1.plot(h, m, color=color, label=label)
        ax1.fill_between(h, m - 2 * se, m + 2 * se, color=color, alpha=0.15, linewidth=0)
    ax1.axvline(0, color="#666666", lw=0.8)
    ax1.axvline(HOLD, color="#666666", lw=0.8, ls=":")
    ax1.axhline(0, color="#191919", lw=0.6)
    ax1.set_xlabel("survey sessions from entry")
    ax1.set_ylabel("fixed-pair residual, yield bp (+ = cheap)")
    ax1.set_title("Residual impulse path (mean, 2 SE)", fontsize=10)
    ax1.legend(fontsize=8, frameon=False)
    c = imp["cum_gross_by_session"]
    m, se = np.asarray(c["mean"]), np.asarray(c["se"])
    hh = np.arange(len(m))
    ax2.plot(hh, m, color="#257de0", marker="o", ms=3, label="gross")
    ax2.fill_between(hh, m - 2 * se, m + 2 * se, color="#257de0", alpha=0.15, linewidth=0)
    ax2.axhline(
        float(p.frame["desk"].mean()), color="#f47230", ls="--", lw=1, label="desk-v1 round trip"
    )
    ax2.axhline(
        float(p.frame["half"].mean()),
        color="#666666",
        ls=":",
        lw=1,
        label="survey half-spread round trip",
    )
    ax2.axhline(0, color="#191919", lw=0.6)
    ax2.set_xlabel("sessions held")
    ax2.set_ylabel("cumulative trade P&L, bp")
    ax2.set_title("Trade gross by holding session", fontsize=10)
    ax2.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "fig1_impulse_path.png", dpi=130)

    fig = Figure(figsize=(10, 4))
    FigureCanvasAgg(fig)
    ax, bx = fig.subplots(1, 2, gridspec_kw={"width_ratios": [2, 1]})
    d = p.daily
    x = pd.DatetimeIndex(d.index)
    for key, color, label in (
        ("gross", "#257de0", "gross"),
        ("net", "#00b894", "net desk-v1"),
        ("stress", "#f47230", "card stress"),
        ("net_rawmarks", "#666666", "net, raw intermediate marks (info)"),
    ):
        ax.plot(x, d[key].cumsum(), color=color, label=label, lw=1.1)
    ax.axhline(0, color="#191919", lw=0.6)
    ax.set_ylabel("cumulative bp per USD 3k DV01 unit")
    ax.set_title("CRES-2 development book, 2018-2020", fontsize=10)
    ax.legend(fontsize=8, frameon=False)
    bx.plot(x, d["half_net"].cumsum(), color="#666666", lw=1.1)
    bx.axhline(0, color="#191919", lw=0.6)
    bx.set_title("Net at survey half-spread (info)", fontsize=10)
    for axis in (ax, bx):
        axis.tick_params(axis="x", labelrotation=45)
    fig.tight_layout()
    fig.savefig(OUT / "fig2_cumulative_pnl.png", dpi=130)


# ----------------------------------------------------------------------------- main


def residual_noise(wide: pd.DataFrame) -> dict[str, float]:
    """Pooled sd and lag-1 autocorrelation of daily residual changes."""
    dr = wide.diff()
    x, y = dr.to_numpy().ravel(), dr.shift(1).to_numpy().ravel()
    ok = np.isfinite(x) & np.isfinite(y)
    return {
        "n": int(ok.sum()),
        "sd_change_bp": float(np.std(x[ok], ddof=1)),
        "rho1": float(np.corrcoef(x[ok], y[ok])[0, 1]),
    }


def pipeline_panel(
    universe: pd.DataFrame, resid: np.ndarray, sessions: tuple[date, ...]
) -> tuple[dict[date, pd.DataFrame], pd.DataFrame, np.ndarray]:
    """Attach s to the universe and split it by session."""
    s, wide = surprise(universe, resid, sessions)
    u = universe.assign(r=resid, s=s)
    panel = {d: g.reset_index(drop=True) for d, g in u.groupby("day")}
    return panel, wide, s


def main() -> int:  # noqa: PLR0915 (one linear pipeline)
    """Run the screen and write results.json, trials.jsonl and the figures."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "sample": SAMPLE,
        "candidate_id": CANDIDATE,
        "code_sha256": code,
    }
    results["tau"] = {
        "grid": [list(p) for p in TAU_GRID],
        "rule": "tau2 >= 2 x tau1; fixed pair = min summed weighted squared dirty-price error over development",
    }

    prices = windows.read_cash_prices(sample=SAMPLE)
    auctions = windows.read_auction_state(sample=SAMPLE)
    holidays = windows.development_holidays()
    sessions = tuple(sorted(pd.DatetimeIndex(prices["date"]).unique().date))
    windows.check_dates(sessions, SAMPLE)
    settles = windows.settle_days(sessions, holidays)
    settle_of = dict(zip(sessions, settles.date, strict=True))
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    moves = marks.morning_moves(morning, sessions)
    universe, ucounts = build_universe(prices, auctions, sessions, settle_of, moves)
    results["universe"] = ucounts | {"sessions": len(sessions)}

    # 1. tau pair from prices only, before any return
    grid = grid_fit(universe)
    finite = np.isfinite(grid.loss).all(axis=0)
    total = np.where(finite, grid.loss.sum(axis=0), np.inf)
    p_fix = int(np.argmin(total))
    tau_fixed = TAU_GRID[p_fix]
    best = np.argmin(grid.loss, axis=1)
    free_loss = grid.loss[np.arange(len(best)), best]
    free_rms = grid.rms[np.arange(len(best)), best]
    switches = np.r_[False, best[1:] != best[:-1]]
    results["tau"] |= {
        "fixed_pair": list(tau_fixed),
        "summed_loss_by_pair": {
            f"{a}-{b}": float(v) for (a, b), v in zip(TAU_GRID, total, strict=True)
        },
        "pairs_failing_any_session": [
            f"{a}-{b}" for (a, b), ok in zip(TAU_GRID, finite, strict=True) if not ok
        ],
        "free_pair_counts": {
            f"{TAU_GRID[k][0]}-{TAU_GRID[k][1]}": int(v) for k, v in Counter(best.tolist()).items()
        },
        "free_switch_share_of_sessions": float(switches.mean()),
        "free_equals_fixed_share": float((best == p_fix).mean()),
    }
    resid_fixed = np.full(len(universe), np.nan)
    resid_free = np.full(len(universe), np.nan)
    for i, day in enumerate(grid.days):
        rows = grid.index[day]
        resid_fixed[rows] = grid.resid[p_fix][i]
        resid_free[rows] = grid.resid[int(best[i])][i]
    _, wide_free = surprise(universe, resid_free, sessions)
    rms_fixed = grid.rms[:, p_fix]
    results["fit_error"] = {
        "rms_definition": "equal-sector RMS residual (yield bp) per session, averaged over sessions",
        "rms_bp_fixed_mean": float(np.nanmean(rms_fixed)),
        "rms_bp_free_mean": float(np.nanmean(free_rms)),
        "rms_ratio_mean": float(np.nanmean(rms_fixed / free_rms)),
        "rms_ratio_p95": float(np.nanpercentile(rms_fixed / free_rms, 95)),
        "summed_loss_ratio_fixed_over_free": float(grid.loss[:, p_fix].sum() / free_loss.sum()),
        "daily_loss_ratio_median": float(np.median(grid.loss[:, p_fix] / free_loss)),
        "daily_loss_ratio_p95": float(np.percentile(grid.loss[:, p_fix] / free_loss, 95)),
        "median_abs_resid_bp_fixed": float(
            np.nanmedian(np.abs(resid_fixed_all := np.concatenate(grid.resid[p_fix])))
        ),
        "median_abs_resid_bp_free": float(
            np.nanmedian(
                np.abs(np.concatenate([grid.resid[int(best[i])][i] for i in range(len(best))]))
            )
        ),
        "n_resid": int(np.isfinite(resid_fixed_all).sum()),
        "by_year": {
            str(y): {
                "rms_fixed": float(np.nanmean(rms_fixed[[d.year == y for d in grid.days]])),
                "rms_free": float(np.nanmean(free_rms[[d.year == y for d in grid.days]])),
            }
            for y in (2018, 2019, 2020)
        },
    }

    # 2. signal, selection, hedge, P&L
    panel, wide, s_all = pipeline_panel(universe, resid_fixed, sessions)
    results["fit_error"]["residual_change_fixed"] = residual_noise(wide)
    results["fit_error"]["residual_change_free"] = residual_noise(wide_free)
    results["signal"] = {
        "bond_days_with_s": int(np.isfinite(s_all).sum()),
        "bond_days_s_ge_2": int((s_all >= 2).sum()),
        "mean_bonds_s_ge_2_per_session": float((s_all >= 2).sum() / len(sessions)),
    }
    rates = financing.read_rates(sample=SAMPLE)
    lending = financing.read_seclending(sample=SAMPLE, scratch=Path(tempfile.gettempdir()))
    bk = build_book(prices, sessions, settles, rates, lending)
    models = desk_cost.load()
    trades, decisions, log, held_log = run_book(bk, panel, models)
    main_p = price_book(bk, trades, models)
    results["selection_log"] = dict(log)
    results["book"] = book_summary(main_p) | {"pricing_counts": main_p.counts}
    results["book"]["soma_charged_share_of_hedge_shorts"] = main_p.counts.get(
        "hedge_shorts_soma_charged", 0
    ) / max(main_p.counts.get("hedge_shorts", 1), 1)
    results["book"]["soma_share_of_gross"] = float(
        main_p.frame["soma"].sum() / main_p.frame["gross"].sum()
    )
    free_switch_days = {grid.days[i] for i in np.flatnonzero(switches)}
    results["book"]["entries_on_free_fit_switch_days_share"] = float(
        np.mean([bk.sessions[t.i0] in free_switch_days for t in trades])
    )

    # delay
    delayed = []
    dlog: Counter = Counter()
    for t in trades:
        j = t.i0 + 1
        while j < len(bk.sessions) and not bk.full[j]:
            j += 1
        if j < len(bk.sessions):
            tr = execute(bk, t.decision, j, models, dlog)
            if tr is not None:
                delayed.append(tr)
    delay_p = price_book(bk, delayed, models)
    results["delay"] = {
        "n_trades": len(delayed),
        "gross_bp_trade": float(delay_p.frame["gross"].mean()),
        "net_bp_trade": float(delay_p.frame["net"].mean()),
        "log": dict(dlog),
    }
    results["gates"] = gates(main_p, delay_p)
    results["groups"] = by_groups(main_p)
    imp = impulse(main_p, wide, bk)
    results["impulse"] = imp

    # controls
    daily_sum = float(main_p.daily["net"].sum())
    trade_sum = float(main_p.frame["net"].sum())
    check_gap = float(
        np.max(np.abs(main_p.frame["cash"] + main_p.frame["hedge"] - main_p.frame["total_check"]))
    )
    conservation = {
        "daily_minus_trade_net_bp": daily_sum - trade_sum,
        "path_vs_endpoint_max_bp": check_gap,
        "synthetic": synthetic_coupon_test(bk),
    }
    conservation["pass"] = bool(
        abs(daily_sum - trade_sum) < 1e-9 and check_gap < 1e-9 and conservation["synthetic"]["pass"]
    )
    placebo_runs = []
    for k, seed in enumerate((SEED, *range(SEED + 1, SEED + 11))):
        ptr, _, _, _ = run_book(bk, panel, models, rng=np.random.default_rng(seed))
        pp = price_book(bk, ptr, models)
        placebo_runs.append(
            {
                "seed": seed,
                "registered": k == 0,
                "n_trades": len(ptr),
                "gross_bp_trade": float(pp.frame["gross"].mean()),
                "gross_se_trade": float(pp.frame["gross"].std(ddof=1) / math.sqrt(len(ptr))),
                "daily_gross": floored(pp.daily["gross"].to_numpy()),
                "net_bp_trade": float(pp.frame["net"].mean()),
                "cost_identity_gap": float(
                    (pp.frame["gross"] - pp.frame["net"] - pp.frame["desk"]).abs().max()
                ),
                "fallback_share": float(pp.frame["kind"].eq("single").mean()),
            }
        )
    reg = placebo_runs[0]
    placebo = {
        "runs": placebo_runs,
        "pass": bool(reg["gross_bp_trade"] <= 0.05 and reg["cost_identity_gap"] < 1e-12),
        "mean_gross_all_seeds": float(np.mean([r["gross_bp_trade"] for r in placebo_runs])),
    }

    causality = []
    dec_by_day: dict[int, list[Decision]] = {}
    for dcs in decisions:
        dec_by_day.setdefault(dcs.i, []).append(dcs)
    test_days = [i for i in (200, 450, 560) if i in held_log]
    for k, ti in enumerate(test_days):
        t = bk.sessions[ti]
        p2, m2 = perturb(prices, morning, t, SEED + 100 + k)
        u2, _ = build_universe(p2, auctions, sessions, settle_of, marks.morning_moves(m2, sessions))
        last_fit = bk.sessions[min(ti + 15, len(bk.sessions) - 1)]
        r2 = fixed_fit(u2, tau_fixed, last_day=last_fit)
        panel2, _, _ = pipeline_panel(u2, r2, sessions)
        bk2 = build_book(p2, sessions, settles, rates, lending)
        _, dec2, _, held2 = run_book(bk2, panel2, models, stop=ti)
        a = panel[t].drop(columns=["settle"]).reset_index(drop=True)
        b = panel2[t].drop(columns=["settle"]).reset_index(drop=True)
        same_panel = bool(a.equals(b))
        same_dec = [d for d in decisions if d.i == ti] == [d for d in dec2 if d.i == ti]
        causality.append(
            {
                "day_index": ti,
                "universe_resid_s_equal": same_panel,
                "decisions_equal": bool(same_dec),
                "held_equal": bool(held_log.get(ti) == held2.get(ti)),
                "n_decisions": len(dec_by_day.get(ti, [])),
            }
        )
    caus_pass = bool(
        causality
        and all(
            c["universe_resid_s_equal"] and c["decisions_equal"] and c["held_equal"]
            for c in causality
        )
    )
    results["controls"] = {
        "conservation": conservation,
        "causality": {"tests": causality, "pass": caus_pass},
        "placebo": placebo,
    }
    results["controls"]["all_pass"] = bool(conservation["pass"] and caus_pass and placebo["pass"])

    results["eom1"] = eom_corr(main_p.daily["net"])
    results["level_exposure"] = level_beta(main_p.daily["gross"])
    figures(imp, main_p)
    results["figures"] = ["fig1_impulse_path.png", "fig2_cumulative_pnl.png"]

    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=2, allow_nan=False) + "\n")
    write_trials(results, code)
    return 0


def write_trials(r: dict[str, Any], code: str) -> None:
    """Write trials.jsonl (non-null values only)."""
    rows: list[dict[str, Any]] = []
    n_tr = int(r["book"]["n_trades"])
    n_days = int(r["universe"]["sessions"])

    def add(metric: str, value: Any, unit: str, n_obs: int, note: str) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "cost_id": COST_ID,
                "code": code,
                "note": note,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "status": "ok",
            }
        )

    b = r["book"]
    for k in ("gross", "net", "desk", "stress", "half_net", "s18b_net", "soma"):
        add(
            f"{k}_bp_per_trade",
            b["per_trade_bp"][k],
            "bp",
            n_tr,
            "per trade, bp per USD 3k DV01 of the bought bond",
        )
    for k in ("gross", "net", "stress", "half_net", "s18b_net"):
        d = b["daily"][k]
        add(f"{k}_bp_per_day", d["mean"], "bp", d["n"], "daily book mean, all development sessions")
        add(f"{k}_t_floored", d["t_floored"], "t", d["n"], "SE = max(iid, NW10, NW21)")
    add(
        "net_sharpe_annual",
        b["daily"]["net"]["sharpe_annual"],
        "ratio",
        b["daily"]["net"]["n"],
        "daily net x sqrt(252)",
    )
    add("n_trades", n_tr, "count", n_tr, "executed trades")
    add("fallback_hedge_share", b["fallback_share"], "share", n_tr, "single-bond hedge share")
    add(
        "soma_charged_share",
        b["soma_charged_share_of_hedge_shorts"],
        "share",
        n_tr,
        "hedge shorts with a SOMA fee > 5 bp night",
    )
    add("tau1_fixed", r["tau"]["fixed_pair"][0], "years", n_days, "frozen tau pair")
    add("tau2_fixed", r["tau"]["fixed_pair"][1], "years", n_days, "frozen tau pair")
    fe = r["fit_error"]
    add(
        "fit_rms_fixed",
        fe["rms_bp_fixed_mean"],
        "bp",
        n_days,
        "equal-sector RMS residual, fixed pair",
    )
    add(
        "fit_rms_free",
        fe["rms_bp_free_mean"],
        "bp",
        n_days,
        "equal-sector RMS residual, per-session best pair",
    )
    add(
        "resid_change_rho1_fixed",
        fe["residual_change_fixed"]["rho1"],
        "corr",
        fe["residual_change_fixed"]["n"],
        "pooled lag-1 autocorrelation of daily residual changes",
    )
    add(
        "resid_change_rho1_free",
        fe["residual_change_free"]["rho1"],
        "corr",
        fe["residual_change_free"]["n"],
        "pooled lag-1 autocorrelation of daily residual changes",
    )
    g = r["gates"]["gates_18b"]
    add("gross_over_rt", g["3_gross_ge_3x_rt"]["ratio"], "ratio", n_tr, "18b gate 3 (information)")
    add(
        "delay_gross_bp_per_trade",
        g["4a_delay_gross_pos"]["value_bp_trade"],
        "bp",
        int(g["4a_delay_gross_pos"]["n"]),
        "entry one session later",
    )
    add(
        "session1_share",
        g["4b_session1_share_le_50pct"]["value"],
        "share",
        n_tr,
        "mean first-session gross / mean trade gross",
    )
    add(
        "spring2020_share_of_net",
        r["gates"]["spring_2020_share_of_net"],
        "share",
        n_days,
        "March-April 2020",
    )
    for y, v in r["groups"]["by_year"].items():
        add(f"net_bp_per_trade_{y}", v["net_bp_trade"], "bp", v["trades"], f"entries in {y}")
        add(
            f"net_bp_sum_{y}",
            v["net_bp_sum"],
            "bp",
            v["daily_net"]["n"],
            f"daily net summed over {y}",
        )
    for root, v in r["groups"]["by_bucket"].items():
        if v.get("trades"):
            add(
                f"net_bp_per_trade_{root}",
                v["net_bp_trade"],
                "bp",
                v["trades"],
                f"hedge sector {root}",
            )
            add(
                f"gross_bp_per_trade_{root}",
                v["gross_bp_trade"],
                "bp",
                v["trades"],
                f"hedge sector {root}",
            )
    pl = r["controls"]["placebo"]["runs"][0]
    add(
        "placebo_gross_bp_per_trade",
        pl["gross_bp_trade"],
        "bp",
        pl["n_trades"],
        "random bond, seed 20261208",
    )
    add(
        "placebo_daily_gross_t",
        pl["daily_gross"]["t_floored"],
        "t",
        pl["daily_gross"]["n"],
        "random bond, seed 20261208",
    )
    add(
        "eom1_corr_full",
        r["eom1"]["corr_full"],
        "corr",
        r["eom1"]["n_days"],
        "daily net vs EOM-1 proxy",
    )
    add(
        "eom1_corr_joint_active",
        r["eom1"]["corr_joint_active"],
        "corr",
        r["eom1"]["n_joint_active"],
        "days both active",
    )
    add(
        "level_beta_zn",
        r["level_exposure"]["beta_bp_per_bp"],
        "bp/bp",
        r["level_exposure"]["n_days"],
        "daily gross on 15:30 ZN yield change",
    )
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in rows)
    )


if __name__ == "__main__":
    raise SystemExit(main())
